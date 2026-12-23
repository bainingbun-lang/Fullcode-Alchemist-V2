from __future__ import annotations

import difflib
import hashlib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

from fca.analysis.importer import import_project
from fca.build.android import build_android
from fca.engine import astscan, rules
from fca.engine.actions import Action, Gap, Workspace, file_hashes
from fca.engine.model import Model, build_model
from fca.engine.search import Evaluation, Result, search
from fca.engine.toolchain import Compiler, Toolchain, load_toolchain, parse_link

LOCK_VERSION = 1
BASE_DEFINES = ("_WIN32", "WIN32")
_FILE_API = re.compile(r"\b(fopen|fopen_s|_wfopen|CreateFileA|CreateFileW|CreateFile|ifstream|ofstream)\b")
_LITERAL = re.compile(r'"((?:[^"\\\n]|\\.)+)"')
_FORCED_HEADERS = {"fca_msvc_crt.h", "fca_scope_exit.h"}
_SETTINGS = {
    "ldflag": r"-Wl,--no-dependent-libraries",
    "cwd": r"app",
    "define": r"[A-Za-z_]\w*(=[\w ]*)?",
    "alias": r"[\w .\\/-]+=[\w.-]+",
    "compat_include": r"[\w.-]+",
    "archive": r"[\w+.-]+=[0-9a-f]{64}",
    "force": "|".join(re.escape(name) for name in sorted(_FORCED_HEADERS)),
    "asset": r"[^\0]+",
}


def _values(actions, key: str) -> list[str]:
    return list(dict.fromkeys(value for action in actions for value in action.values(key)))


def _inside(parent: Path, child: Path) -> bool:
    child, parent = child.resolve(), parent.resolve()
    return child == parent or parent in child.parents


class Project:
    def __init__(self, source: Path, output: Path, *, program=None, trust=False, sources=(), toolchain: Toolchain | None = None):
        self.source = Path(source).resolve()
        self.output = Path(output).resolve()
        if _inside(self.source, self.output):
            raise ValueError("the output directory must be outside the source")
        if self.output.exists():
            raise ValueError(f"output already exists: {self.output}")
        self.toolchain = toolchain or load_toolchain()
        self.output.mkdir(parents=True)
        self.pristine = self.output / "original"
        imported = import_project(self.source, self.output / "import", None)
        imported.rename(self.pristine)
        shutil.rmtree(self.output / "import", ignore_errors=True)
        self.workspace = Workspace(self.pristine, self.output / "work")
        self.model: Model = build_model(self.pristine, self.output, program=program, trust=trust, sources=tuple(sources))
        self.cache = Path(os.environ.get("FCA_CACHE", Path.home() / ".cache/fca"))
        self.compiler = Compiler(self.toolchain, self.cache / "diagnostics")
        self.notes = list(self.model.notes)
        self.findings: list[dict] = []
        self.link_log = ""
        self.apk: Path | None = None
        self._scanner = None
        self._findings: dict[tuple, list[dict]] = {}
        try:
            self._scanner = astscan.build_scanner(self.cache)
        except ValueError as error:
            self.notes.append(f"AST transforms unavailable: {error}")
        self._oracle = astscan.windows_arguments()
        if not self._oracle:
            self.notes.append("llvm-mingw unavailable: the AST is read with Android headers and may be partial")

    def check_settings(self, actions) -> None:
        for key, value in (setting for action in actions for setting in action.settings):
            if key not in _SETTINGS or not re.fullmatch(_SETTINGS[key], value):
                raise ValueError(f"setting not allowed: {key}={value}")
            if key == "asset" and not _inside(self.workspace.root, self.workspace.root / value.split("=", 1)[0]):
                raise ValueError(f"asset outside the source: {value}")

    def archives(self, actions) -> list[str]:
        paths = []
        for entry in _values(actions, "archive"):
            name, digest = entry.split("=")
            path = rules.dependency_dir(self.toolchain) / f"lib{name}.a"
            if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
                raise ValueError(f"dependency {name} is missing or differs from the one recorded")
            paths.append(str(path))
        return paths

    def assets(self) -> tuple[list[str], list[str]]:
        found, outside = [], []
        root = self.workspace.root
        for name in self.model.sources:
            text = (root / name).read_text(encoding="utf-8", errors="replace")
            for literal in _LITERAL.findall(text):
                relative = literal.replace("\\\\", "/")
                if len(relative) > 200 or "\\" in relative or relative.startswith("/"):
                    continue
                for base in (root, (root / name).parent):
                    path = base / relative
                    try:
                        if path.is_file() and _inside(root, path) and path.suffix.lower() not in {".c", ".cpp", ".cc", ".h", ".hpp"}:
                            if ".." in Path(relative).parts:
                                outside.append(relative)
                            else:
                                found.append(f"{path.resolve().relative_to(root.resolve()).as_posix()}={relative}")
                            break
                    except OSError:
                        continue
        return sorted(dict.fromkeys(found)), sorted(dict.fromkeys(outside))

    def flags(self, actions) -> tuple[list[str], list[Path], list[str]]:
        self.check_settings(actions)
        generated = self.output / "generated"
        shutil.rmtree(generated, ignore_errors=True)
        generated.mkdir()
        for entry in _values(actions, "alias"):
            written, real = entry.split("=", 1)
            written = written.replace("\\", "/")
            target = (generated / written).resolve()
            if generated.resolve() not in target.parents:
                raise ValueError(f"alias escapes the build directory: {written}")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(f"#include <{real}>\n")
        includes = [generated]
        if _values(actions, "compat_include"):
            includes.append(rules.COMPAT / "include")
        cflags = []
        for header in _values(actions, "force"):
            cflags += ["-include", str(rules.COMPAT / header)]
        defines = [name for name in (*self.model.defines, *_values(actions, "define"))
                   if name.split("=")[0] not in BASE_DEFINES]
        return list(dict.fromkeys(defines)), includes, cflags

    def _scan(self, actions, defines, includes) -> list[dict]:
        if not self._scanner:
            return []
        root = self.workspace.root
        if not self._oracle:
            defines = [*BASE_DEFINES, *defines]
        base = list(self._oracle or [f"--target=aarch64-linux-android24", f"--sysroot={self.toolchain.sysroot}"])
        base += [f"-I{path}" for path in includes]
        base.append(f"-I{self.toolchain.shim / 'include'}" if not self._oracle else "-Wno-everything")
        findings = []
        digest = hashlib.sha256(json.dumps([file_hashes(root), defines, base], sort_keys=True, default=str).encode()).hexdigest()
        for name in self.model.sources:
            key = (digest, name)
            if key not in self._findings:
                try:
                    self._findings[key] = astscan.scan(self._scanner, root, root / name, defines, self.model.include_dirs, base)
                except (ValueError, subprocess.TimeoutExpired) as error:
                    self.notes.append(str(error))
                    self._findings[key] = []
            findings += self._findings[key]
        return list({(f["rule"], f["file"], f["offset"]): f for f in findings}.values())

    def evaluate(self, actions: tuple[Action, ...]) -> Evaluation:
        state = self.workspace.materialize(actions)
        root = self.workspace.root
        defines, includes, cflags = self.flags(actions)
        self.findings = self._scan(actions, defines, includes)
        gaps: dict[tuple, Gap] = {}
        stages: dict[str, int] = {}
        platform = self.toolchain.shim / "include/fca_windows_platform.h"
        include_flags = ["-include", str(platform), *cflags, *(f"-I{path}" for path in includes)]
        for name in self.model.sources:
            stage, found = self.compiler.check(root / name, root, defines, self.model.include_dirs, include_flags)
            stages[name] = stage
            for gap in found:
                if gap.kind == "seh":
                    count = sum(f["rule"] == "seh-finally" and f["file"] == gap.file for f in self.findings)
                    refused = sorted({f["refused"] for f in self.findings if f["rule"].startswith("seh") and f["refused"]})
                    gap = Gap("seh", f"__try x{count}", gap.file, gap.line, "; ".join(refused) or gap.message)
                gaps.setdefault(gap.ident, gap)
        for finding in self.findings:
            if finding["rule"] == "path-literal":
                gap = Gap("path_literal", finding["old"], finding["file"], finding["line"], "Windows path separator")
                gaps.setdefault(gap.ident, gap)
        for name in self.model.libraries:
            clean = rules.library_name(name)
            if clean not in rules.DEFAULT_WINDOWS_LIBRARIES and f"library:{clean}" not in {p for a in actions for p in a.provides}:
                gap = Gap("missing_library", clean, message=f"the project links {clean}")
                gaps.setdefault(gap.ident, gap)
        uses_files = any(_FILE_API.search((root / name).read_text(encoding="utf-8", errors="replace")) for name in self.model.sources)
        if uses_files and not _values(actions, "cwd"):
            gap = Gap("storage", "relative-paths", message="files are opened relative to the program folder")
            gaps.setdefault(gap.ident, gap)
        for name in self.assets()[1] if uses_files else ():
            gap = Gap("asset", name, message=f"{name} is outside the program folder and was not bundled")
            gaps.setdefault(gap.ident, gap)
        stages["link"] = 0
        self.apk = None
        if all(stage == 2 for name, stage in stages.items() if name != "link"):
            link_gaps = self.build(actions)
            stages["link"] = 1 if link_gaps else 2
            for gap in link_gaps:
                gaps.setdefault(gap.ident, gap)
        state = hashlib.sha256(json.dumps([state, sorted(set(i for a in actions for i in a.provides))]).encode()).hexdigest()
        return Evaluation(tuple(gaps.values()), stages, state)

    def build(self, actions) -> list[Gap]:
        build = self.output / "build"
        shutil.rmtree(build, ignore_errors=True)
        defines, includes, cflags = self.flags(actions)
        root = self.workspace.root
        assets_dir = None
        if _values(actions, "cwd"):
            assets_dir = self.output / "assets"
            shutil.rmtree(assets_dir, ignore_errors=True)
            assets_dir.mkdir()
            for entry in _values(actions, "asset"):
                stored, wanted = entry.split("=", 1)
                target = (assets_dir / wanted).resolve()
                if assets_dir.resolve() not in target.parents:
                    raise ValueError(f"asset escapes the data folder: {wanted}")
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(root / stored, target)
        ccache = {"CCACHE_DIR": str(self.cache / "ccache"), "CCACHE_BASEDIR": str(self.output), "CCACHE_NOHASHDIR": "1"}
        previous = {key: os.environ.get(key) for key in ccache}
        os.environ.update(ccache)
        try:
            self.apk = build_android(
                root, output=build, win32_shim=self.toolchain.shim, sources=self.model.sources,
                program=re.sub(r"[^A-Za-z0-9_]", "_", self.model.name), defines=tuple(defines),
                extra_includes=(*includes, *(root / item for item in self.model.include_dirs)),
                extra_cflags=tuple(cflags), extra_ldflags=(*_values(actions, "ldflag"), *self.archives(actions)),
                ignore_unmapped_keys=True, orientation="sensorLandscape",
                assets_dir=assets_dir, assets_env="FCA_DATA" if assets_dir else None,
                assets_cwd="." if assets_dir else None, **self.toolchain.build_inputs)
            return []
        except ValueError:
            log = build / "logs/link.log"
            if log.is_file() and not (build / "logs/strip-rpath.log").is_file():
                self.link_log = log.read_text(errors="replace")
                return parse_link(self.link_log)
            raise
        finally:
            for key, value in previous.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value

    def propose(self, gap: Gap, actions: tuple[Action, ...]) -> list[Action]:
        self.workspace.materialize(actions)
        root = self.workspace.root
        if gap.kind == "missing_header":
            return rules.missing_header(gap, root, self.model.include_dirs, self.toolchain.shim / "include")
        if gap.kind == "undeclared":
            return rules.undeclared(gap)
        if gap.kind in ("seh", "path_literal"):
            defines, includes, _ = self.flags(actions)
            findings = self._scan(actions, defines, includes)
            return rules.seh(gap, root, findings) if gap.kind == "seh" else rules.path_literal(gap, findings)
        if gap.kind == "missing_library":
            return rules.missing_library(gap, rules.dependency_dir(self.toolchain))
        if gap.kind == "storage":
            return rules.storage(gap, self.assets()[0])
        return []


def _patch(original: Path, changed: Path) -> str:
    chunks = []
    for path in sorted(changed.rglob("*")):
        relative = path.relative_to(changed)
        before = original / relative
        if not path.is_file() or not before.is_file() or before.read_bytes() == path.read_bytes():
            continue
        lines = [re.findall(r"[^\n]*\n|[^\n]+$", p.read_bytes().decode("utf-8", "surrogateescape")) for p in (before, path)]
        chunks += difflib.unified_diff(*lines, f"a/{relative.as_posix()}", f"b/{relative.as_posix()}")
    return "".join(line if line.endswith("\n") else line + "\n\\ No newline at end of file\n" for line in chunks)


def coverage(evaluation: Evaluation) -> dict:
    units = {name: stage for name, stage in evaluation.stages.items() if name != "link"}
    return {
        "syntax": f"{sum(stage >= 1 for stage in units.values())}/{len(units)} units parsed with all headers",
        "semantic": f"{sum(stage == 2 for stage in units.values())}/{len(units)} units compiled",
        "link": "linked" if evaluation.stages.get("link") == 2 else "not linked",
        "execution": "not verified",
        "fidelity": "not verified: no reference comparison",
    }


def export(project: Project, actions, evaluation: Evaluation) -> Path:
    target = project.output / "export"
    target.mkdir()
    project.workspace.materialize(actions)
    shutil.copytree(project.workspace.root, target / "source")
    shutil.copytree(project.toolchain.shim, target / "win32-shim")
    shutil.copytree(rules.COMPAT, target / "compat")
    (target / "changes.patch").write_text(_patch(project.pristine, project.workspace.root), encoding="utf-8",
                                          errors="surrogateescape")
    if project.apk:
        android = target / "android"
        android.mkdir()
        for name in ("AndroidManifest.xml", "FcaSDLActivity.java", "FcaLauncherActivity.java"):
            if (project.output / "build/build" / name).is_file():
                shutil.copy2(project.output / "build/build" / name, android / name)
        commands = []
        for log in sorted((project.output / "build/logs").glob("*.log")):
            commands.append(log.read_text(errors="replace").splitlines()[0].removeprefix("$ "))
        (android / "build-commands.txt").write_text("\n".join(commands) + "\n")
    return target


def write_lock(project: Project, result, path: Path) -> dict:
    lock = {
        "schema": LOCK_VERSION,
        "toolchain": {"clang": project.compiler.version, "sysroot": project.toolchain.sysroot.parent.name},
        "source": file_hashes(project.pristine),
        "model": project.model.to_json(),
        "actions": [action.to_json() for action in result.actions],
        "shim": _tree_hash(project.toolchain.shim),
        "compat": _tree_hash(rules.COMPAT),
    }
    path.write_text(json.dumps(lock, indent=2, ensure_ascii=False, sort_keys=True) + "\n")
    return lock


def _tree_hash(root: Path) -> str:
    return hashlib.sha256(json.dumps(file_hashes(root), sort_keys=True).encode()).hexdigest()


def _finish(project: Project, result, verify: bool) -> dict:
    final = project.evaluate(result.actions)
    levels = coverage(final)
    apk = None
    verification = None
    export(project, result.actions, final)
    if project.apk:
        apk = project.output / project.apk.name
        shutil.copy2(project.apk, apk)
    if apk and verify:
        from fca.engine.device import verify_apk
        built = json.loads((project.output / "build/logs/build.json").read_text())
        verification = verify_apk(apk, built["package"], project.output / "evidence", built["keys"])
        levels["execution"] = verification["summary"]
    write_lock(project, result, project.output / "fca.lock")
    build_info = project.output / "build/logs/build.json"
    info = json.loads(build_info.read_text()) if build_info.is_file() else {}
    report = {
        "solved": not final.gaps and apk is not None,
        "reason": result.reason,
        "attempts": result.attempts,
        "apk": str(apk) if apk else None,
        "model": project.model.to_json(),
        "coverage": levels,
        "applied": [{"rule": a.rule, "cost": a.cost, "note": a.note, "fidelity": a.fidelity,
                     "files": sorted({e.path for e in a.edits})} for a in result.actions],
        "unsolved": [{"kind": g.kind, "key": g.key, "file": g.file, "line": g.line, "message": g.message} for g in final.gaps],
        "android": {
            "touch_keys": info.get("keys", []),
            "keys_without_control": info.get("ignored_keys", []),
            "mouse": "SDL turns touches into left button events",
            "storage": "app private storage" if _values(result.actions, "cwd") else "no file access detected",
            "lifecycle": "SDL pause and resume; program state is not saved",
            "resolution": "client area scaled with black bars",
        },
        "verification": verification,
        "notes": list(dict.fromkeys(project.notes)),
        "log": result.log,
    }
    (project.output / "report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    return report


def port(source: Path, output: Path, *, program=None, trust=False, sources=(), verify=False,
         max_attempts=120, toolchain: Toolchain | None = None) -> dict:
    project = Project(source, output, program=program, trust=trust, sources=sources, toolchain=toolchain)
    result = search(project.evaluate, project.propose, max_attempts=max_attempts)
    return _finish(project, result, verify)


def replay(lock_path: Path, source: Path, output: Path, *, verify=False, toolchain: Toolchain | None = None) -> dict:
    lock = json.loads(Path(lock_path).read_text())
    if lock.get("schema") != LOCK_VERSION:
        raise ValueError(f"unsupported lock schema: {lock.get('schema')}")
    project = Project(source, output, program=None, sources=tuple(lock["model"]["sources"]), toolchain=toolchain)
    current = file_hashes(project.pristine)
    changed = sorted(name for name in set(current) | set(lock["source"]) if current.get(name) != lock["source"].get(name))
    if changed:
        raise ValueError("the source differs from the lock: " + ", ".join(changed[:5]))
    saved = lock["model"]
    for item in saved["include_dirs"]:
        if not _inside(project.pristine, project.pristine / item):
            raise ValueError(f"include directory outside the source: {item}")
    current_tools = {"clang": project.compiler.version, "sysroot": project.toolchain.sysroot.parent.name}
    if current_tools != lock["toolchain"]:
        project.notes.append(f"the toolchain differs from the lock: {lock['toolchain']} then, {current_tools} now")
    project.model = Model(saved["name"], tuple(saved["sources"]), tuple(saved["include_dirs"]), tuple(saved["defines"]),
                          tuple(saved["libraries"]), saved["origin"], tuple(saved["notes"]))
    for key, path in (("shim", project.toolchain.shim), ("compat", rules.COMPAT)):
        if _tree_hash(path) != lock[key]:
            project.notes.append(f"the {key} layer changed since the lock was written")
    actions = tuple(Action.from_json(item) for item in lock["actions"])
    return _finish(project, Result(actions, None, 1, "replayed from lock", []), verify)
