from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path

from fca.analysis.detect import analyze_project

SOURCE_SUFFIXES = {".c", ".cc", ".cpp", ".cxx"}
_CMAKE_STATIC = ["-DCMAKE_C_COMPILER_WORKS=1", "-DCMAKE_CXX_COMPILER_WORKS=1", "-DCMAKE_SYSTEM_NAME=Windows"]


@dataclass(frozen=True)
class Model:
    name: str
    sources: tuple[str, ...]
    include_dirs: tuple[str, ...]
    defines: tuple[str, ...]
    libraries: tuple[str, ...]
    origin: str
    notes: tuple[str, ...] = ()

    def to_json(self) -> dict:
        return asdict(self)


def _relative(root: Path, text: str, base: Path) -> str | None:
    path = Path(text)
    path = (path if path.is_absolute() else base / path).resolve()
    try:
        return path.relative_to(root.resolve()).as_posix() or "."
    except ValueError:
        return None


def _cmake_reply(root: Path, build: Path, program: str | None) -> Model:
    reply = build / ".cmake/api/v1/reply"
    index = json.loads(sorted(reply.glob("index-*.json"))[-1].read_text())
    codemodel = next(item for item in index["objects"] if item["kind"] == "codemodel")
    model = json.loads((reply / codemodel["jsonFile"]).read_text())
    targets = {}
    for entry in model["configurations"][0]["targets"]:
        target = json.loads((reply / entry["jsonFile"]).read_text())
        targets[target["id"]] = target
    programs = [t for t in targets.values() if t["type"] == "EXECUTABLE" and (not program or t["name"] == program)]
    if len(programs) != 1:
        raise ValueError("choose one program with --program: " + (", ".join(sorted(t["name"] for t in programs)) or "none"))
    pending, chosen = [programs[0]["id"]], []
    while pending:
        identifier = pending.pop()
        if identifier in targets and targets[identifier] not in chosen:
            chosen.append(targets[identifier])
            pending.extend(item["id"] for item in targets[identifier].get("dependencies", []))
    sources, includes, defines, libraries = [], [], [], []
    for target in chosen:
        for source in target.get("sources", []):
            name = _relative(root, source["path"], root)
            if name and Path(name).suffix.lower() in SOURCE_SUFFIXES and "compileGroupIndex" in source:
                sources.append(name)
        for group in target.get("compileGroups", []):
            includes += [_relative(root, item["path"], root) for item in group.get("includes", []) if not item.get("isSystem")]
            defines += [item["define"] for item in group.get("defines", [])]
        for fragment in target.get("link", {}).get("commandFragments", []):
            if fragment.get("role") == "libraries":
                for word in fragment["fragment"].split():
                    name = Path(word).name.removeprefix("-l").removesuffix(".lib").removesuffix(".a").removeprefix("lib")
                    if not word.startswith("-Wl") and name:
                        libraries.append(name.lower())
    return Model(programs[0]["name"], tuple(dict.fromkeys(sources)),
                 tuple(dict.fromkeys(i for i in includes if i)), tuple(dict.fromkeys(defines)),
                 tuple(dict.fromkeys(libraries)), "cmake-file-api")


def _from_cmake(root: Path, build: Path, program: str | None, notes: list[str]) -> Model | None:
    if not shutil.which("cmake"):
        notes.append("cmake is not installed")
        return None
    mingw = shutil.which("x86_64-w64-mingw32-clang")
    attempts = []
    if mingw:
        prefix = mingw.removesuffix("clang")
        attempts.append(("llvm-mingw", ["-DCMAKE_SYSTEM_NAME=Windows", f"-DCMAKE_C_COMPILER={prefix}clang",
                                        f"-DCMAKE_CXX_COMPILER={prefix}clang++", f"-DCMAKE_RC_COMPILER={prefix}windres"]))
    attempts.append(("host clang", [*_CMAKE_STATIC, "-DCMAKE_C_COMPILER=clang", "-DCMAKE_CXX_COMPILER=clang++",
                                    "-DCMAKE_RC_COMPILER=true"]))
    for label, flags in attempts:
        shutil.rmtree(build, ignore_errors=True)
        query = build / ".cmake/api/v1/query"
        query.mkdir(parents=True)
        (query / "codemodel-v2").touch()
        generator = ["-G", "Ninja"] if shutil.which("ninja") else []
        result = subprocess.run(["cmake", "-S", str(root), "-B", str(build), *generator, *flags],
                                text=True, capture_output=True, timeout=300)
        if not result.returncode:
            return _cmake_reply(root, build, program)
        notes.append(f"cmake with {label} failed: {result.stderr.strip()[-300:]}")
    return None


def build_model(root: Path, work: Path, *, program: str | None = None, trust: bool = False,
                sources: tuple[str, ...] = ()) -> Model:
    root = Path(root)
    notes: list[str] = []
    if sources:
        for name in sources:
            if not _relative(root, name, root) or not (root / name).is_file():
                raise ValueError(f"source must be a file inside the project: {name}")
        return Model(program or Path(sources[0]).stem, tuple(sources), (), (), (), "command line")
    if (root / "CMakeLists.txt").is_file():
        if trust:
            model = _from_cmake(root, Path(work) / "cmake", program, notes)
            if model and model.sources:
                return model
        else:
            notes.append("CMake was not executed; pass --trust to use the real build system")
    report = analyze_project(root)
    targets = [t for t in report["targets"] if t["type"] == "executable" and t["sources"]
               and (not program or t["name"] == program)]
    if len(targets) != 1:
        raise ValueError("cannot determine the program to build; use --program or --source-file. " + "; ".join(notes))
    target = targets[0]
    return Model(target["name"], tuple(target["sources"]), tuple(target.get("include_dirs", [])),
                 tuple(target.get("defines", [])), (), "static analysis", tuple(notes))
