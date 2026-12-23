"""Rebuild whatever can be rebuilt of a project and always leave a report behind."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

from fca.engine import native

_SOURCES = {".c", ".cc", ".cpp", ".cxx"}
_HEADERS = {".h", ".hh", ".hpp", ".hxx"}


def loose(source: Path, output: Path, sysroot: Path) -> tuple[list[Path], dict[str, str]]:
    """Every C and C++ file on its own, for projects whose build description cannot be used."""
    files = sorted(path for path in source.rglob("*") if path.suffix.lower() in _SOURCES and path.is_file())
    includes = sorted({str(path.parent) for path in source.rglob("*") if path.suffix.lower() in _HEADERS}
                      | {str(source)})
    flags = output / "includes.txt"
    flags.write_text("".join(f'-idirafter "{folder}"\n' for folder in includes))
    objects, errors = [], {}
    for number, path in enumerate(files):
        target = output / "objects" / f"{number}_{path.stem}.o"
        target.parent.mkdir(parents=True, exist_ok=True)
        compiler = ["clang", "-std=gnu17"] if path.suffix.lower() == ".c" else ["clang++", "-std=gnu++20"]
        result = subprocess.run([*compiler, "--target=aarch64-linux-android28", f"--sysroot={sysroot}", "-fPIC", "-O1",
                                 f"@{flags}", "-c", str(path), "-o", str(target)], capture_output=True, text=True,
                                errors="replace")
        if result.returncode:
            errors[path.relative_to(source).as_posix()] = first_error(result.stderr)
        else:
            objects.append(target)
    return objects, errors


def first_error(text: str) -> str:
    return next((line.split("error: ", 1)[1] for line in text.splitlines() if "error: " in line), "unknown error")[:200]


def build_errors(log: str, output: Path) -> dict[str, str]:
    errors: dict[str, str] = {}
    for line in log.splitlines():
        if line.startswith("/") and "error: " in line:
            errors.setdefault(line.split(":", 1)[0].removeprefix(f"{output / 'source'}/"), first_error(line))
    return errors


def rescue(source: Path, output: Path, *, jobs: int = 2, data: tuple[Path, ...] = (), defines: tuple[str, ...] = (),
           sysroot: Path | None = None) -> Path:
    source, output = Path(source).resolve(), Path(output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    sysroot = sysroot or native.ndk_sysroot()
    saved, failure = output / "survey.json", ""
    saved.unlink(missing_ok=True)
    if (source / "CMakeLists.txt").is_file():
        try:
            native.survey(source, output, sysroot=sysroot, jobs=jobs, apk=True, data=data, defines=defines)
        except (ValueError, OSError, subprocess.CalledProcessError) as error:
            failure = str(error)
    else:
        failure = "no CMakeLists.txt: files compiled one by one"
    report = json.loads(saved.read_text()) if saved.is_file() else {}
    if report.get("configured"):
        log = (output / "build.log").read_text(errors="replace")
        objects = sorted((output / "build").rglob("*.o"))
        errors = build_errors(log, output)
        total = f"{report['compiled']}/{report['units']}"
    else:
        failure = failure or report.get("error", "")
        objects, errors = loose(source, output, sysroot)
        total = f"{len(objects)}/{len(objects) + len(errors)}"
    partial = output / "partial.a"
    partial.unlink(missing_ok=True)
    if objects and not report.get("apk"):
        listing = output / "objects.txt"
        listing.write_text("".join(f'"{path}"\n' for path in objects))
        subprocess.run(["llvm-ar", "rcs", str(partial), f"@{listing}"], check=True)
    lines = [f"# FCA: {source.name}", "",
             f"- APK: {report.get('apk') or 'no'}",
             f"- Archivos compilados para Android ARM64: {total}",
             f"- Biblioteca parcial: {partial if partial.is_file() else 'no hace falta' if report.get('apk') else 'no'}"]
    if report.get("applied"):
        lines += ["- Resuelto por FCA: " + ", ".join(report["applied"])]
    if failure:
        lines += ["", "## Por qué no salió completo", "", "```", failure.strip()[-1500:], "```"]
    if errors:
        lines += ["", f"## Archivos que fallan ({len(errors)})", ""]
        lines += [f"- `{name}`: {message}" for name, message in sorted(errors.items())]
    result = output / "INFORME.md"
    result.write_text("\n".join(lines) + "\n")
    return result
