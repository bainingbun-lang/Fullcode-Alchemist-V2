from __future__ import annotations

import hashlib
import os
import re
from pathlib import Path

from fca.engine.actions import Action, Edit, Gap

COMPAT = Path(__file__).with_name("compat")
SHIM_LIBRARIES = {"user32", "gdi32", "kernel32", "winmm"}
DEFAULT_WINDOWS_LIBRARIES = SHIM_LIBRARIES | {"winspool", "shell32", "ole32", "oleaut32", "uuid", "comdlg32", "advapi32"}
MSVC_CRT = {"sprintf_s", "swprintf_s", "strcpy_s", "strcat_s", "fopen_s", "_stricmp", "_strnicmp", "_snprintf"}
MSVC_KEYWORDS = {"__forceinline": "inline", "__int64": "long long", "__int32": "int"}
_INCLUDE = r'(?m)^[ \t]*#[ \t]*include[ \t]*(?P<quoted>["<]{name}[">])'


def library_name(text: str) -> str:
    return Path(text.replace("\\", "/")).name.lower().removesuffix(".lib").removesuffix(".a").removeprefix("lib")


def _case_insensitive(base: Path, relative: str) -> list[Path]:
    matches = [base]
    for part in Path(relative).parts:
        step = []
        for directory in matches:
            if part in (".", ".."):
                step.append(directory / part)
            elif directory.is_dir():
                step.extend(child for child in directory.iterdir() if child.name.lower() == part.lower())
        matches = step
    return [match.resolve() for match in matches if match.is_file()]


def _directive_edit(root: Path, file: str, written: str, replacement: str) -> tuple[Edit, ...]:
    data = (root / file).read_bytes().decode("utf-8", "surrogateescape")
    edits = []
    for match in re.finditer(_INCLUDE.format(name=re.escape(written)), data):
        old = match["quoted"]
        offset = len(data[:match.start("quoted")].encode("utf-8", "surrogateescape"))
        edits.append(Edit(file, offset, old, old[0] + replacement + old[-1]))
    return tuple(edits)


def missing_header(gap: Gap, root: Path, include_dirs, shim_include: Path) -> list[Action]:
    written = gap.key
    normalized = written.replace("\\", "/")
    provides = (f"header:{written}@{gap.file}",)
    including = (root / gap.file).parent
    found: list[Path] = []
    for base in (including, *(root / item for item in include_dirs), root):
        found = _case_insensitive(base, normalized)
        if found:
            break
    candidates = []
    if len(found) == 1 and root.resolve() in found[0].parents and (root / gap.file).is_file():
        spelled = Path(os.path.relpath(found[0], including.resolve())).as_posix()
        edits = _directive_edit(root, gap.file, written, spelled)
        if edits:
            candidates.append(Action("include-spelling", provides, 1, edits,
                                     note=f"{written} is spelled {spelled} on disk"))
    for provider, directory in (("win32-shim", shim_include), ("fca-compat", COMPAT / "include")):
        names = [child.name for child in directory.iterdir() if child.name.lower() == normalized.lower()]
        if not names:
            continue
        if provider == "fca-compat":
            settings = (("compat_include", names[0]),)
            if written != names[0]:
                settings += (("alias", f"{written}={names[0]}"),)
            candidates.append(Action("compat-header", (f"header:{written}",), 2, settings=settings,
                                     note=f"{written} provided by FCA", fidelity="aproximada"))
        elif written != names[0]:
            candidates.append(Action("header-alias", (f"header:{written}",), 1,
                                     settings=(("alias", f"{written}={names[0]}"),),
                                     note=f"{written} resolves to the shim {names[0]}"))
            edits = _directive_edit(root, gap.file, written, names[0])
            if edits:
                candidates.append(Action("include-lowercase", provides, 3, edits))
    return candidates


def undeclared(gap: Gap) -> list[Action]:
    if gap.key in MSVC_CRT:
        return [Action("msvc-crt", ("crt:msvc",), 1, settings=(("force", "fca_msvc_crt.h"),),
                       note="MSVC CRT names over bionic; invalid arguments return errors instead of aborting",
                       fidelity="aproximada")]
    if gap.key in MSVC_KEYWORDS:
        return [Action("msvc-keyword", (f"keyword:{gap.key}",), 1,
                       settings=(("define", f"{gap.key}={MSVC_KEYWORDS[gap.key]}"),))]
    return []


def seh(gap: Gap, root: Path, findings: list[dict]) -> list[Action]:
    edits = tuple(Edit(f["file"], f["offset"], f["old"], f["new"]) for f in findings
                  if f["rule"] == "seh-finally" and f["file"] == gap.file and not f["refused"])
    if not edits:
        return []
    return [Action("seh-finally", (f"seh:{gap.file}:{edits[0].offset}",), 3, edits,
                   (("force", "fca_scope_exit.h"),),
                   "__finally runs on scope exit; it no longer runs on hardware faults", "aproximada")]


def path_literal(gap: Gap, findings: list[dict]) -> list[Action]:
    edits = tuple(Edit(f["file"], f["offset"], f["old"], f["new"]) for f in findings
                  if f["rule"] == "path-literal" and f["file"] == gap.file and f["old"] == gap.key)
    if not edits:
        return []
    return [Action("path-separator", (f"path:{gap.file}:{gap.key}",), 1, edits)]


def dependency_dir(toolchain) -> Path:
    return toolchain.gfx_library.parents[3] / "android-libs/lib"


def missing_library(gap: Gap, libraries: Path) -> list[Action]:
    name = library_name(gap.key)
    if name in DEFAULT_WINDOWS_LIBRARIES and name in SHIM_LIBRARIES:
        return [Action("shim-library", ("library:autolink",), 1,
                       settings=(("ldflag", "-Wl,--no-dependent-libraries"),),
                       note="Windows import libraries are replaced by the shim")]
    archive = libraries / f"lib{name}.a"
    if archive.is_file():
        return [Action("dependency-archive", (f"library:{name}",), 2,
                       settings=(("archive", f"{name}={hashlib.sha256(archive.read_bytes()).hexdigest()}"),),
                       note=f"{name} from the dependency store")]
    return []


def storage(gap: Gap, assets: list[str]) -> list[Action]:
    settings = (("cwd", "app"), *(("asset", name) for name in assets))
    return [Action("app-storage", ("storage:cwd",), 1, settings=settings,
                   note="relative paths resolve inside app storage; bundled files are rewritten when the app updates",
                   fidelity="aproximada")]
