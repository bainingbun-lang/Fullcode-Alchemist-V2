from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

from fca.engine.toolchain import CXX_SUFFIXES

_SOURCE = Path(__file__).with_name("clang") / "fca_scan.cpp"


def build_scanner(cache: Path | None = None) -> Path:
    cache = Path(cache or Path.home() / ".cache/fca")
    cache.mkdir(parents=True, exist_ok=True)
    version = subprocess.run(["clang", "--version"], text=True, capture_output=True).stdout
    digest = hashlib.sha256(_SOURCE.read_bytes() + version.encode()).hexdigest()[:12]
    binary = cache / f"fca-scan-{digest}"
    if binary.is_file():
        return binary
    prefix = Path(os.environ.get("PREFIX", "/usr"))
    result = subprocess.run(
        ["clang++", "-std=c++17", "-fno-rtti", "-O1", str(_SOURCE), "-o", str(binary),
         f"-I{prefix / 'include'}", f"-L{prefix / 'lib'}", "-lclang-cpp", "-lLLVM"],
        text=True, capture_output=True)
    if result.returncode:
        raise ValueError(f"cannot build the AST scanner: {result.stderr.strip()[-800:]}")
    return binary


def windows_arguments() -> list[str] | None:
    mingw = shutil.which("x86_64-w64-mingw32-clang++")
    if not mingw:
        return None
    probe = subprocess.run([mingw, "-x", "c++", "-E", "-v", "-"], input="", text=True, capture_output=True)
    block = re.search(r"#include <\.\.\.> search starts here:\n(.*?)End of search list", probe.stderr, re.S)
    if probe.returncode or not block:
        return None
    resource = subprocess.run(["clang", "-print-resource-dir"], text=True, capture_output=True).stdout.strip()
    arguments = ["--target=x86_64-w64-windows-gnu", "-fms-extensions", "-nostdinc", "-nostdinc++",
                 "-resource-dir", resource]
    directories = [line.strip() for line in block[1].splitlines() if line.strip()]
    cxx = [d for d in directories if "c++" in d]
    builtin = [f"{resource}/include"]
    rest = [d for d in directories if d not in cxx and "/lib/clang/" not in d]
    for directory in (*cxx, *builtin, *rest):
        arguments += ["-isystem", directory]
    return arguments


def scan(scanner: Path, root: Path, source: Path, defines, include_dirs, base: list[str]) -> list[dict]:
    is_cxx = source.suffix.lower() in CXX_SUFFIXES
    arguments = [*base, "-std=c++17" if is_cxx else "-std=c17", "-x", "c++" if is_cxx else "c",
                 *(f"-D{name}" for name in defines), *(f"-I{root / item}" for item in include_dirs)]
    result = subprocess.run([str(scanner), str(root), str(source), "--", *arguments], capture_output=True, timeout=300)
    if result.returncode:
        raise ValueError(f"AST scan failed for {source.name}: {result.stderr.decode('utf-8', 'replace')[-500:]}")
    findings = [json.loads(line) for line in result.stdout.decode("utf-8", "replace").splitlines() if line.startswith("{")]
    return list({(f["rule"], f["file"], f["offset"]): f for f in findings}.values())
