from __future__ import annotations

import re
import shutil
import subprocess
import sys
import sysconfig
import tempfile
import zipfile
from pathlib import Path

RUNTIME = Path(__file__).resolve().parents[2] / "runtime" / "engines" / "pygame"
ROOT_LIBS = ("libpython3.14.so", "libSDL2_mixer-2.0.so.0", "libSDL2_ttf-2.0.so.0", "libSDL2_image-2.0.so.0",
             "libfreetype.so")
SYSTEM = {"libc.so", "libm.so", "libdl.so", "liblog.so", "libandroid.so", "libz.so", "libGLESv1_CM.so",
          "libGLESv2.so", "libEGL.so", "libOpenSLES.so", "libstdc++.so", "libc++_shared.so"}
RENAMED = {"libSDL2-2.0.so": "libSDL2.so", "libz.so.1": "libz.so"}
SKIP_DIRS = {"test", "tests", "idlelib", "tkinter", "turtledemo", "ensurepip", "site-packages", "__pycache__",
             "lib2to3", "pydoc_data", "docs", "examples", "__pyinstaller", "__briefcase"}
STORED = {".png", ".jpg", ".ogg", ".mp3", ".zip", ".so"}
ENTRY_NAMES = ("main.py", "game.py", "app.py", "run.py")
MANIFEST = """<?xml version="1.0" encoding="utf-8"?>
<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="{package}">
    <uses-feature android:glEsVersion="0x00020000" android:required="true"/>
    <application android:label="{label}" android:hardwareAccelerated="true" android:extractNativeLibs="true">
        <activity android:name="org.fca.pygame.FcaPythonActivity" android:exported="true"
            android:screenOrientation="sensorLandscape"
            android:configChanges="orientation|screenSize|keyboardHidden|smallestScreenSize|screenLayout|uiMode|density">
            <intent-filter>
                <action android:name="android.intent.action.MAIN"/>
                <category android:name="android.intent.category.LAUNCHER"/>
            </intent-filter>
        </activity>
    </application>
</manifest>
"""


def _python_files(source: Path):
    for path in sorted(Path(source).rglob("*.py")):
        if not any(part.startswith(".") or part in SKIP_DIRS for part in path.relative_to(source).parts[:-1]):
            yield path


def detect(source: Path) -> dict | None:
    pattern = re.compile(r"^\s*(?:import\s+pygame|from\s+pygame\b)", re.M)
    for path in _python_files(source):
        if pattern.search(path.read_text(errors="ignore")):
            return {"engine": "pygame", "version": None, "entry": find_entry(source)}
    return None


def find_entry(source: Path) -> str | None:
    source = Path(source)
    for name in ENTRY_NAMES:
        if (source / name).is_file():
            return name
    for path in _python_files(source):
        text = path.read_text(errors="ignore")
        if "pygame" in text and re.search(r"__name__\s*==\s*['\"]__main__['\"]", text):
            return path.relative_to(source).as_posix()
    return None


def library_name(original: str) -> str:
    if original in RENAMED:
        return RENAMED[original]
    if original.endswith(".so"):
        return original
    return re.sub(r"\.so((?:\.\d+)*)$", lambda m: m.group(1).replace(".", "_") + ".so", original)


def _needed(path: Path, runner=subprocess.run) -> list[str]:
    out = runner(["readelf", "-d", str(path)], capture_output=True, text=True).stdout
    return re.findall(r"NEEDED.*\[(.*)\]", out)


def library_closure(lib_dir: Path, runner=subprocess.run) -> dict[str, Path]:
    found: dict[str, Path] = {}
    todo = list(ROOT_LIBS)
    while todo:
        name = todo.pop()
        if name in found or name in SYSTEM or name in RENAMED:
            continue
        path = Path(lib_dir) / name
        if not path.is_file():
            raise FileNotFoundError(f"missing library {name} in {lib_dir}")
        found[name] = path
        todo.extend(_needed(path, runner))
    return found


def _patch(path: Path, mapping: dict[str, str], set_soname: str | None, runner=subprocess.run) -> None:
    command = ["patchelf", "--remove-rpath"]
    if set_soname:
        command += ["--set-soname", set_soname]
    for dep in _needed(path, runner):
        if dep in mapping and mapping[dep] != dep:
            command += ["--replace-needed", dep, mapping[dep]]
    runner(command + [str(path)], check=True, capture_output=True)


def _loadable(path: Path, known: set[str], runner=subprocess.run) -> bool:
    return all(dep in known or dep in SYSTEM or dep in RENAMED for dep in _needed(path, runner))


def prepare_runtime(pygame_build: Path, output: Path, lib_dir: Path | None = None, python_lib: Path | None = None,
                    runner=subprocess.run) -> Path:
    lib_dir = Path(lib_dir or Path(sys.prefix) / "lib")
    python_lib = Path(python_lib or sysconfig.get_paths()["stdlib"])
    output = Path(output)
    if output.exists():
        shutil.rmtree(output)
    libs_out = output / "libs"
    libs_out.mkdir(parents=True)
    closure = library_closure(lib_dir, runner)
    mapping = {name: library_name(name) for name in closure} | RENAMED
    known = set(closure)
    for name, path in closure.items():
        target = libs_out / mapping[name]
        shutil.copy2(path, target)
        _patch(target, mapping, mapping[name], runner)
    stdlib = output / "python" / "lib" / python_lib.name
    shutil.copytree(python_lib, stdlib, ignore=lambda _d, names: [n for n in names if n in SKIP_DIRS])
    for module in list((stdlib / "lib-dynload").glob("*.so")):
        if _loadable(module, known, runner):
            _patch(module, mapping, None, runner)
        else:
            module.unlink()
    site = output / "site-packages"
    shutil.copytree(Path(pygame_build) / "pygame", site / "pygame", ignore=lambda _d, names: [n for n in names if n in SKIP_DIRS])
    for module in site.rglob("*.so"):
        _patch(module, mapping, None, runner)
    return output


def _zip_tree(archive: zipfile.ZipFile, base: Path, prefix: str) -> None:
    for path in sorted(base.rglob("*")):
        if path.is_file() and "__pycache__" not in path.parts:
            archive.write(path, prefix + path.relative_to(base).as_posix())


def _python_zip(runtime: Path, source: Path, entry: str, target: Path) -> None:
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        _zip_tree(archive, runtime / "python", "")
        _zip_tree(archive, runtime / "site-packages", "site-packages/")
        _zip_tree(archive, Path(source), "game/")
        archive.writestr("entry.txt", entry)


def package(source: Path, runtime: Path, sdl_library: Path, sdl_include: Path, sdl_java: Path, sysroot: Path,
            android_jar: Path, output: Path, name: str | None = None, entry: str | None = None,
            keystore: Path | None = None, python_include: Path | None = None, runner=subprocess.run) -> Path:
    source, runtime, output = Path(source), Path(runtime), Path(output)
    entry = entry or find_entry(source)
    if detect(source) is None or entry is None:
        raise ValueError(f"{source} is not a pygame project with a runnable entry script (use --entry)")
    label = name or source.resolve().name
    package_name = "org.fca.pygame." + (re.sub(r"[^a-z0-9]+", "", label.lower()) or "game")
    python_include = Path(python_include or sysconfig.get_paths()["include"])
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="fca-pygame-") as temporary:
        work = Path(temporary)
        main_lib = work / "libmain.so"
        runner(["clang", "--target=aarch64-linux-android24", f"--sysroot={sysroot}", "--unwindlib=none", "-shared", "-fPIC", "-O2",
                f"-I{python_include}", f"-I{sdl_include}", str(RUNTIME / "main.c"), f"-L{runtime / 'libs'}",
                f"-L{Path(sdl_library).parent}", "-lpython3.14", "-lSDL2", "-llog", "-ldl", "-lm",
                "-Wl,--allow-shlib-undefined", "-Wl,-soname,libmain.so", "-o", str(main_lib)], check=True)
        runner(["patchelf", "--remove-rpath", str(main_lib)], check=True)
        classes = work / "classes"
        classes.mkdir()
        java = sorted(Path(sdl_java).rglob("org/libsdl/app/*.java")) + [RUNTIME / "FcaPythonActivity.java"]
        runner(["javac", "--release", "8", "-classpath", str(android_jar), "-d", str(classes), *map(str, java)],
               check=True, capture_output=True)
        dex = work / "dex"
        dex.mkdir()
        runner(["d8", "--min-api", "24", "--lib", str(android_jar), "--output", str(dex),
                *map(str, classes.rglob("*.class"))], check=True, capture_output=True)
        manifest = work / "AndroidManifest.xml"
        manifest.write_text(MANIFEST.format(package=package_name, label=label.replace("&", "&amp;").replace('"', "&quot;")))
        base = work / "base.apk"
        runner(["aapt2", "link", "-o", str(base), "--manifest", str(manifest), "--min-sdk-version", "24",
                "--target-sdk-version", "34", "--version-code", "1", "--version-name", "1.0", "-I", str(android_jar)],
               check=True, capture_output=True)
        bundle = work / "python.zip"
        _python_zip(runtime, source, entry, bundle)
        unsigned = work / "unsigned.apk"
        with zipfile.ZipFile(base) as original, zipfile.ZipFile(unsigned, "w") as target:
            for info in original.infolist():
                target.writestr(info, original.read(info.filename), compress_type=info.compress_type)
            target.write(dex / "classes.dex", "classes.dex", compress_type=zipfile.ZIP_DEFLATED)
            target.write(bundle, "assets/python.zip", compress_type=zipfile.ZIP_STORED)
            libs = {path.name: path for path in (runtime / "libs").glob("*.so")}
            libs["libSDL2.so"] = Path(sdl_library)
            libs["libmain.so"] = main_lib
            libs["libc++_shared.so"] = Path(sysroot) / "usr/lib/aarch64-linux-android/libc++_shared.so"
            for lib_name, path in sorted(libs.items()):
                target.write(path, f"lib/arm64-v8a/{lib_name}", compress_type=zipfile.ZIP_STORED)
        aligned = work / "aligned.apk"
        runner(["zipalign", "-p", "-f", "4", str(unsigned), str(aligned)], check=True)
        key = Path(keystore) if keystore else Path.home() / ".fca" / "debug.keystore"
        if not key.exists():
            key.parent.mkdir(parents=True, exist_ok=True)
            runner(["keytool", "-genkeypair", "-keystore", str(key), "-storepass", "android", "-keypass", "android",
                    "-alias", "debug", "-keyalg", "RSA", "-keysize", "2048", "-validity", "10000", "-dname", "CN=FCA"],
                   check=True, capture_output=True)
        runner(["apksigner", "sign", "--ks", str(key), "--ks-pass", "pass:android", "--ks-key-alias", "debug",
                "--key-pass", "pass:android", "--out", str(output), str(aligned)], check=True)
        runner(["apksigner", "verify", str(output)], check=True, capture_output=True)
    return output
