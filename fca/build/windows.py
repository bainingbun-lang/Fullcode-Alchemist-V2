from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from fca.analysis.detect import analyze_project
from fca.analysis.importer import import_project

_COMPILERS = {
    "x86_64": ("x86_64-w64-mingw32-gcc", "x86_64-w64-mingw32-g++"),
    "arm64": ("aarch64-w64-mingw32-clang", "aarch64-w64-mingw32-clang++"),
}
_CXX_SUFFIXES = {".cc", ".cpp", ".cxx"}
_SOURCE_SUFFIXES = _CXX_SUFFIXES | {".c"}
_SYSTEM_LIBRARIES = (
    "-lgdi32", "-luser32", "-lkernel32", "-lwinmm", "-lole32", "-lshell32", "-ladvapi32", "-lcomdlg32", "-luuid",
)
_DIRECTX_LIBRARIES = {
    "d3d9.h": "-ld3d9",
    "d3d11.h": "-ld3d11",
    "d3d12.h": "-ld3d12",
    "dxgi.h": "-ldxgi",
    "d3dcompiler.h": "-ld3dcompiler",
}
_SUBSYSTEMS = {"auto", "windows", "console"}
_MSVC_COMPAT = "#include <algorithm>\nusing std::min;\nusing std::max;\n"


def _directx_libraries(report: dict) -> list[str]:
    headers = {name for item in report["features"].get("directx", {}).values() for name in item["headers"]}
    found = [library for header, library in _DIRECTX_LIBRARIES.items() if header in headers]
    return [*found, "-ldxguid"] if found else []


def _import_libraries(report: dict) -> list[str]:
    return [f"-l{name[:-4].lower()}" for name in sorted(report["link_libraries"], key=str.lower) if name.lower().endswith(".lib")]


_INCLUDE = re.compile(r'^[ \t]*#[ \t]*include[ \t]*[<"]([^>"\n]+)[>"]', re.MULTILINE)
_HEADER_SUFFIXES = {".h", ".hh", ".hpp", ".hxx", ".inl", ".inc"}


def _system_include_dirs(compiler: str) -> list[Path]:
    result = subprocess.run([compiler, "-E", "-x", "c++", "-", "-v"], input="", text=True, capture_output=True)
    found = []
    reading = False
    for line in result.stderr.splitlines():
        if line.startswith("#include <...> search starts here"):
            reading = True
        elif line.startswith("End of search list"):
            break
        elif reading:
            found.append(Path(line.strip()))
    return found


def _include_aliases(root: Path, compiler: str, target: Path) -> Path | None:
    system = {}
    for directory in _system_include_dirs(compiler):
        for path in directory.rglob("*"):
            if path.is_file():
                system.setdefault(path.relative_to(directory).as_posix().lower(), path.relative_to(directory).as_posix())
    local = {path.name.lower() for path in root.rglob("*") if path.is_file()}
    wanted = {}
    for path in root.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in _SOURCE_SUFFIXES | _HEADER_SUFFIXES:
            continue
        for name in _INCLUDE.findall(path.read_text(encoding="utf-8", errors="replace")):
            name = name.replace("\\", "/")
            real = system.get(name.lower())
            if real and real != name and Path(name).name.lower() not in local and ".." not in Path(name).parts:
                wanted[name] = real
    if not wanted:
        return None
    for name, real in wanted.items():
        alias = target / name
        alias.parent.mkdir(parents=True, exist_ok=True)
        alias.write_text(f"#include <{real}>\n")
    return target


_PRAGMA_LIBRARY = re.compile(r'^[ \t]*#[ \t]*pragma[ \t]+comment[ \t]*\([ \t]*lib[ \t]*,[ \t]*"([^"\n]+)"', re.MULTILINE)


def _pragma_libraries(root: Path) -> list[str]:
    names = set()
    for path in root.rglob("*"):
        if path.is_file() and path.suffix.lower() in _SOURCE_SUFFIXES | _HEADER_SUFFIXES:
            for name in _PRAGMA_LIBRARY.findall(path.read_text(encoding="utf-8", errors="replace")):
                name = name.strip().lower()
                names.add(name[:-4] if name.endswith(".lib") else name)
    return [f"-l{name}" for name in sorted(names)]


def _uses_wide_entry(report: dict) -> bool:
    return any(item.get("entry") == "wWinMain" for item in report["features"].get("win32", {}).values())


def _uses_winmain(report: dict) -> bool:
    return any(item.get("entry") in ("WinMain", "wWinMain") for item in report["features"].get("win32", {}).values())


def build_windows(workspace: Path, *, output: Path, program: str | None = None, sources: tuple[str, ...] = (),
                  defines: tuple[str, ...] = (), include_dirs: tuple[str, ...] = (), libs: tuple[str, ...] = (),
                  make_vars: dict[str, str] | None = None, subsystem: str = "auto", arch: str = "x86_64",
                  revision: str | None = None) -> Path:
    workspace = Path(workspace).resolve()
    output = Path(output).resolve()
    if arch not in _COMPILERS:
        raise ValueError(f"Unsupported Windows architecture: {arch!r}")
    if subsystem not in _SUBSYSTEMS:
        raise ValueError(f"Invalid subsystem: {subsystem!r}")
    if output == workspace or workspace in output.parents:
        raise ValueError("Output directory must be outside the imported source tree")
    if output.exists():
        raise ValueError(f"Output directory already exists: {output}")
    for name in defines:
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*(=.*)?", name):
            raise ValueError(f"Invalid define: {name!r}")
    c_name, cxx_name = _COMPILERS[arch]
    c_compiler, cxx_compiler = shutil.which(c_name), shutil.which(cxx_name)
    if not c_compiler or not cxx_compiler:
        raise ValueError(f"Windows cross compiler not found: {c_name} and {cxx_name}")

    output.mkdir(parents=True)
    with tempfile.TemporaryDirectory(prefix="fca-windows-import-") as temp:
        imported = import_project(workspace, Path(temp) / "project", revision)
        root = output / "project"
        shutil.copytree(imported, root)
    report = analyze_project(root, make_vars)

    if sources:
        chosen = list(sources)
        name = program or Path(chosen[0]).stem
        target = {"defines": [], "include_dirs": []}
        for relative in chosen:
            path = (root / relative).resolve()
            if root.resolve() not in path.parents or not path.is_file() or path.suffix.lower() not in _SOURCE_SUFFIXES:
                raise ValueError(f"Source must be an existing C or C++ file inside the project: {relative}")
    else:
        targets = [item for item in report["targets"] if item["type"] == "executable" and item["sources"]]
        if program:
            targets = [item for item in targets if item["name"] == program]
        if len(targets) != 1:
            names = ", ".join(sorted(item["name"] for item in targets)) or "none"
            raise ValueError(f"Windows build requires exactly one executable with listed sources (choose with --program or --source-file): {names}")
        target = targets[0]
        chosen = target["sources"]
        name = target["name"]

    flags = ["-O2", *(f"-D{item}" for item in (*target.get("defines", []), *defines))]
    aliases = _include_aliases(root, cxx_compiler, output / "include-aliases")
    if aliases:
        flags.extend(("-idirafter", str(aliases)))
    for relative in {str(Path(item).parent) for item in chosen} | set(target.get("include_dirs", [])) | set(include_dirs):
        flags.append(f"-I{root / relative}")
    compat = output / "msvc-compat.h"
    compat.write_text(_MSVC_COMPAT)
    objects = []
    objects_dir = output / "objects"
    objects_dir.mkdir()
    logs = output / "logs"
    logs.mkdir()
    for index, relative in enumerate(chosen):
        is_cxx = Path(relative).suffix.lower() in _CXX_SUFFIXES
        obj = objects_dir / f"{index:03}.o"
        command = [cxx_compiler if is_cxx else c_compiler, *flags, *(("-include", str(compat)) if is_cxx else ()),
                   "-c", str(root / relative), "-o", str(obj)]
        _run(command, logs / f"compile-{index:03}.log")
        objects.append(str(obj))

    gui = subsystem == "windows" or (subsystem == "auto" and _uses_winmain(report))
    exe = output / f"{name}.exe"
    link = [cxx_compiler, *objects, "-o", str(exe), "-static", "-static-libgcc", "-static-libstdc++",
            "-mwindows" if gui else "-mconsole", *(("-municode",) if _uses_wide_entry(report) else ()),
            *libs, *_import_libraries(report), *_pragma_libraries(root), *_directx_libraries(report), *_SYSTEM_LIBRARIES]
    _run(link, logs / "link.log")
    (output / "build.json").write_text(json.dumps({
        "name": name, "arch": arch, "subsystem": "windows" if gui else "console",
        "sources": chosen, "exe": exe.name,
    }, indent=2) + "\n")
    return exe


def _run(command: list[str], log: Path) -> None:
    result = subprocess.run(command, text=True, capture_output=True)
    log.write_text("$ " + " ".join(command) + "\n" + result.stdout + result.stderr)
    if result.returncode:
        raise ValueError(f"{log.stem} failed ({result.returncode}); see {log}")
