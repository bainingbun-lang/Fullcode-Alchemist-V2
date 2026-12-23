from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from fca.engine.actions import Gap
from fca.rules.bionic_macros import compat_header

REPOSITORY = Path(__file__).resolve().parents[2]
ABI = "aarch64-linux-android24"
CXX_SUFFIXES = {".cc", ".cpp", ".cxx"}
_DIAGNOSTIC = re.compile(r"^(?P<file>[^:\n]+):(?P<line>\d+):\d+: (?:fatal )?error: (?P<message>.*)$", re.M)


@dataclass(frozen=True)
class Toolchain:
    sysroot: Path
    android_jar: Path
    sdl_library: Path
    sdl_include: Path
    sdl_java: Path
    gfx_library: Path
    gfx_include: Path
    keystore: Path
    shim: Path = REPOSITORY / "runtime/shims/win32"

    @property
    def build_inputs(self) -> dict:
        return {
            "sysroot": self.sysroot, "android_jar": self.android_jar, "sdl_library": self.sdl_library,
            "sdl_include": self.sdl_include, "sdl_java": self.sdl_java, "gfx_library": self.gfx_library,
            "gfx_include": self.gfx_include, "keystore": self.keystore,
        }

    @property
    def include_dirs(self) -> list[Path]:
        return [self.sdl_include, self.gfx_include, self.sdl_include.parent.parent / "include-config-release/SDL2"]


def load_toolchain() -> Toolchain:
    deps = Path(os.environ.get("FCA_DEPS", Path.home() / "fca-deps"))
    defaults = {
        "sysroot": ("NDK_SYSROOT", deps / "ndk/sysroot"),
        "android_jar": ("ANDROID_JAR", deps / "android.jar"),
        "sdl_library": ("SDL_LIB", deps / "build/native/stage/lib/arm64-v8a/libSDL2.so"),
        "sdl_include": ("SDL_INC", deps / "build/native/sdl-build/include/SDL2"),
        "sdl_java": ("SDL_JAVA", deps / "export/third_party/SDL2/android-project/app/src/main/java"),
        "gfx_library": ("GFX_LIB", deps / "build/native/gfx-build/libSDL2_gfx.a"),
        "gfx_include": ("GFX_INC", deps / "export/third_party/SDL2_gfx"),
        "keystore": ("FCA_ANDROID_KEYSTORE", deps / "apk/debug.keystore"),
    }
    values = {name: Path(os.environ.get(variable, fallback)) for name, (variable, fallback) in defaults.items()}
    missing = [f"{name} ({defaults[name][0]}): {path}" for name, path in values.items() if not path.exists()]
    missing += [tool for tool in ("clang", "clang++", "aapt2", "d8", "apksigner", "zipalign", "javac", "patchelf")
                if not shutil.which(tool)]
    if missing:
        raise ValueError("missing build inputs:\n  " + "\n  ".join(missing))
    return Toolchain(**values)


def parse_diagnostics(output: str, root: Path) -> list[Gap]:
    gaps = {}
    root = Path(root).resolve()
    for match in _DIAGNOSTIC.finditer(output):
        path = Path(match["file"])
        try:
            name = path.resolve().relative_to(root).as_posix()
        except ValueError:
            name = path.as_posix()
        message = match["message"].strip()
        if found := re.match(r"'(.+)' file not found", message):
            kind, key = "missing_header", found[1]
        elif found := re.match(r"(?:use of undeclared identifier|unknown type name) '(?!__(?:try|finally|except|leave)')(\w+)'", message):
            kind, key = "undeclared", found[1]
        elif message.startswith("SEH ") or re.search(r"'__(try|finally|except|leave)'", message):
            kind, key = "seh", "__try"
        else:
            kind, key = "error", message
        gap = Gap(kind, key, name, int(match["line"]), message)
        gaps.setdefault(gap.ident, gap)
    return list(gaps.values())


def parse_link(output: str) -> list[Gap]:
    gaps = {}
    for symbol in re.findall(r"error: undefined symbol: (.+)$", output, re.M):
        gap = Gap("undefined_symbol", symbol.strip(), message=f"undefined symbol {symbol.strip()}")
        gaps[gap.ident] = gap
    for name in re.findall(r"unable to find library (?:-l|from dependent library specifier: )(\S+)", output):
        gap = Gap("missing_library", name, message=f"library {name} not found")
        gaps[gap.ident] = gap
    if not gaps and re.search(r"\berror:", output):
        line = re.search(r"^.*\berror:.*$", output, re.M)[0]
        gaps[("link", line, "")] = Gap("link", line, message=line)
    return list(gaps.values())


class Compiler:
    def __init__(self, toolchain: Toolchain, cache: Path):
        self.toolchain = toolchain
        self.cache = Path(cache)
        self.cache.mkdir(parents=True, exist_ok=True)
        self.compat = self.cache / "fca_compat.h"
        self.compat.write_text(compat_header())
        self.version = subprocess.run(["clang", "--version"], text=True, capture_output=True).stdout.splitlines()[0]
        self.hits = self.misses = 0

    def command(self, source: Path, root: Path, defines, include_dirs, cflags) -> list[str]:
        is_cxx = source.suffix.lower() in CXX_SUFFIXES
        return [
            "clang++" if is_cxx else "clang", f"--target={ABI}", f"--sysroot={self.toolchain.sysroot}",
            "-std=c++17" if is_cxx else "-std=c17", "-fPIC", "-O2", "-ferror-limit=0",
            "-fno-caret-diagnostics", "-fno-color-diagnostics", "-include", str(self.compat), *cflags,
            *(f"-D{name}" for name in defines),
            *(f"-I{root / item}" for item in include_dirs),
            *(f"-I{path}" for path in (self.toolchain.shim / "include", *self.toolchain.include_dirs)),
            str(source),
        ]

    def _fingerprint(self, command: list[str], root: Path) -> str:
        listing = subprocess.run([*command, "-M", "-MG", "-w"], text=True, capture_output=True, cwd=root).stdout
        digest = hashlib.sha256((self.version + "\0".join(command)).encode())
        for name in sorted(set(listing.replace("\\\n", " ").split()[1:])):
            path = root / name
            digest.update(name.encode())
            if path.is_file():
                digest.update(path.read_bytes())
        digest.update((root / command[-1]).read_bytes())
        return digest.hexdigest()

    def check(self, source: Path, root: Path, defines, include_dirs, cflags) -> tuple[int, list[Gap]]:
        command = self.command(source, root, defines, include_dirs, cflags)
        entry = self.cache / f"{self._fingerprint(command, root)}.json"
        if entry.is_file():
            self.hits += 1
            saved = json.loads(entry.read_text())
        else:
            self.misses += 1
            result = subprocess.run([*command, "-fsyntax-only"], capture_output=True, cwd=root)
            saved = {"code": result.returncode, "output": result.stderr.decode("utf-8", "replace")}
            entry.write_text(json.dumps(saved))
        gaps = parse_diagnostics(saved["output"], root)
        if not saved["code"]:
            return 2, []
        if not gaps:
            gaps = [Gap("error", saved["output"].strip()[:200], source.relative_to(root).as_posix())]
        return (0 if any(gap.kind == "missing_header" for gap in gaps) else 1), gaps
