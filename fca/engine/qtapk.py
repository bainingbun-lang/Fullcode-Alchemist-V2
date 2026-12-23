from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import urllib.request
import zipfile
from pathlib import Path

from fca.engine import qt, sdlapk

ABI = "arm64-v8a"
_COMPAT_NAME = "libfca_compat.so"
_HASH = "_ZNSt6__ndk113__hash_memoryEPKvm"
# shortcut: semaphores always succeed because seccomp kills System V IPC; emulate them if a project locks threads with one
_REPLACED = {
    "semget": "int semget(key_t, int, int) { return 1; }",
    "semop": "int semop(int, struct sembuf *, size_t) { return 0; }",
    "semctl": "int semctl(int, int, int, ...) { return 0; }",
    "shmget": "int shmget(key_t, size_t, int) { errno = ENOSYS; return -1; }",
    "setenv": 'int setenv(const char *name, const char *value, int overwrite) {'
              ' if (!strncmp(name, "QT_QPA_PLATFORM", 15)) return 0;'
              ' return reinterpret_cast<int (*)(const char *, const char *, int)>(dlsym(RTLD_NEXT, "setenv"))'
              '(name, value, overwrite); }',
}
_COMPAT = f"""#include <dlfcn.h>
#include <errno.h>
#include <functional>
#include <stdlib.h>
#include <string.h>
#include <sys/sem.h>
#include <sys/shm.h>
extern "C" size_t fca_hash(const void *data, size_t size) __asm__("{_HASH}");
extern "C" size_t fca_hash(const void *data, size_t size) {{ return std::__murmur2_or_cityhash<size_t>()(data, size); }}
""" + "".join(f'extern "C" {definition}\n' for definition in _REPLACED.values())
_SOURCES = "https://raw.githubusercontent.com/qt/qtbase/v{}/src/tools/{}"


def deps() -> Path:
    return Path(os.environ.get("FCA_DEPS", Path.home() / "fca-deps"))


def deploy_tool(version: str) -> Path:
    """Qt ships androiddeployqt for desktop hosts only, so it is compiled here from its one source file."""
    if found := shutil.which("androiddeployqt"):
        return Path(found)
    root = deps() / "tools" / f"androiddeployqt-{version}"
    binary = root / "bin/androiddeployqt"
    if binary.is_file():
        return binary
    for name in ("androiddeployqt/main.cpp", "shared/depfile_shared.h", "shared/shellquote_shared.h"):
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        urllib.request.urlretrieve(_SOURCES.format(version, name), target)
    headers, libraries = qt.query("QT_INSTALL_HEADERS"), qt.query("QT_INSTALL_LIBS")
    binary.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["clang++", "-std=c++20", "-O1", "-fPIC", f"-I{root / 'shared'}", f"-I{headers}",
                    f"-I{headers}/QtCore", "-DQT_NO_CAST_FROM_ASCII", "-DQT_NO_CAST_TO_ASCII",
                    str(root / "androiddeployqt/main.cpp"), "-o", str(binary), f"-L{libraries}", "-lQt6Core"],
                   check=True)
    return binary


def _symbols(library: Path, which: str) -> set[str]:
    listed = subprocess.run(["llvm-nm", "-D", "-j", which, str(library)], check=True, text=True, capture_output=True)
    return {line.split("@")[0] for line in listed.stdout.splitlines() if line}


def bundle_needed(native: Path, build: Path) -> list[str]:
    """androiddeployqt only follows Qt's libraries; the shared ones the project builds have to be copied too."""
    built = {path.name: path for path in build.rglob("*.so")}
    added, pending = [], sorted(native.glob("*.so"))
    while pending:
        dynamic = subprocess.run(["llvm-readelf", "-d", str(pending.pop())], check=True, text=True,
                                 capture_output=True).stdout
        for name in re.findall(r"\(NEEDED\)[^\[]*\[([^\]]+)\]", dynamic):
            if name in built and not (native / name).exists():
                shutil.copy2(built[name], native / name)
                added.append(name)
                pending.append(native / name)
    return added


def add_compat(native: Path, sysroot: Path) -> list[str]:
    """Replaces what Qt's binaries cannot use on Android: missing libc++ symbols, blocked syscalls, desktop display choices."""
    libraries = [path for path in sorted(native.glob("*.so")) if path.name != _COMPAT_NAME]
    imports = {library: _symbols(library, "--undefined-only") for library in libraries}
    defined = set().union(*(_symbols(library, "--defined-only") for library in libraries))
    missing = {name for names in imports.values() for name in names if "__ndk1" in name} - defined
    if unknown := sorted(missing - {_HASH}):
        raise ValueError("no bundled library provides: " + ", ".join(unknown[:5]))
    wanted = missing | set(_REPLACED)
    users = [library for library, names in imports.items() if names & wanted]
    if not users:
        return []
    compat = native / _COMPAT_NAME
    subprocess.run(["clang++", "--target=aarch64-linux-android28", f"--sysroot={sysroot}", "-shared", "-fPIC", "-O2",
                    "-nostdlib++", "--unwindlib=none", "-fno-exceptions", "-fno-rtti", "-x", "c++", "-",
                    "-o", str(compat), "-ldl"], input=_COMPAT, text=True, check=True)
    for library in users:
        dynamic = subprocess.run(["llvm-readelf", "-d", str(library)], check=True, text=True, capture_output=True)
        if f"[{_COMPAT_NAME}]" not in dynamic.stdout:
            subprocess.run(["patchelf", "--add-needed", _COMPAT_NAME, str(library)], check=True)
    return [library.name for library in users]


def fix_manifest(text: str, package: str) -> str:
    # the file provider comes from androidx, which only Gradle would fetch
    text = re.sub(r"\s*<provider\b.*?</provider>", "", text, flags=re.S)
    text = re.sub(r'package="[^"]*"', f'package="{package}"', text)
    text = text.replace("${applicationId}", package)
    return text.replace("<application", '<application\n        android:extractNativeLibs="true"', 1)


def _links(directory: Path, names: tuple[str, ...]) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    for name in names:
        link = directory / name
        if not link.exists():
            link.symlink_to(shutil.which(name))


def assemble(run, output: Path, apk: Path, manifest: Path, platform_jar: Path, dex: Path, native: Path,
             assets: Path | None, resources: tuple[Path, ...] = (),
             extra: dict[str, bytes] | None = None) -> None:
    unsigned, aligned = output / "unsigned.apk", output / "aligned.apk"
    run("aapt2", "link", "-o", unsigned, "--manifest", manifest, "-I", platform_jar, "--min-sdk-version", "28",
        "--target-sdk-version", "34", "--auto-add-overlay", *(["-A", assets] if assets else []), *resources)
    with zipfile.ZipFile(unsigned, "a", zipfile.ZIP_DEFLATED) as archive:
        for part in sorted(dex.glob("*.dex")):
            archive.write(part, part.name)
        for shared in sorted(native.glob("*.so")):
            archive.write(shared, f"lib/{ABI}/{shared.name}")
        for name, data in (extra or {}).items():
            archive.writestr(name, data)
    run("zipalign", "-f", "4", unsigned, aligned)
    run("apksigner", "sign", "--ks", os.environ.get("FCA_ANDROID_KEYSTORE", deps() / "apk/debug.keystore"),
        "--ks-pass", "pass:android", "--out", apk, aligned)


def plain_executable(build: Path, output: Path, sysroot: Path) -> tuple[dict, Path]:
    """A desktop CMake project declares no Android app: link its program as a library and describe it for Qt."""
    words = sdlapk.link_command(build, "libQt6Core")
    name = Path(words[words.index("-o") + 1]).name
    library = output / f"lib{name}_{ABI}.so"
    subprocess.run(sdlapk.shared_link(words, [], str(library)), cwd=build, check=True)
    android = next(Path(word) for word in words if "libQt6Core" in word).parents[1]
    host = qt.host_path()
    scanner = next(host.glob("**/qmlimportscanner"), None)
    rcc = next(host.glob("**/rcc"), None)
    return {
        "qt": {ABI: str(android)}, "qtDataDirectory": {ABI: "."}, "qtLibExecsDirectory": {ABI: "libexec"},
        "qtLibsDirectory": {ABI: "lib"}, "qtPluginsDirectory": {ABI: "plugins"}, "qtQmlDirectory": {ABI: "qml"},
        "sdkBuildToolsRevision": "34.0.0", "toolchain-prefix": "llvm", "tool-prefix": "llvm", "useLLVM": True,
        "abi": ABI, "architectures": {ABI: "aarch64-linux-android"}, "application-binary": name,
        "stdcpp-path": f"{sysroot}/usr/lib/", "zstdCompression": False,
        "qml-importscanner-binary": str(scanner or ""), "rcc-binary": str(rcc or ""),
        "permissions": [{"name": "android.permission.INTERNET"}],
    }, library


def package(build: Path, output: Path, sysroot: Path) -> Path:
    found = sorted(build.rglob("android-*-deployment-settings.json"))
    if len(found) > 1:
        raise ValueError(f"expected one Qt application, found {len(found)} deployment settings")
    if found:
        settings = json.loads(found[0].read_text())
        name = settings["application-binary"]
        library = next(build.rglob(f"lib{name}_{ABI}.so"), None)
        if library is None:
            raise ValueError(f"the application was not linked: lib{name}_{ABI}.so")
    else:
        output.mkdir(parents=True, exist_ok=True)
        settings, library = plain_executable(build, output, sysroot)
        name = settings["application-binary"]
    android = Path(settings["qt"][ABI])
    platform_jar = Path(os.environ.get("ANDROID_JAR", deps() / "android.jar"))

    sdk, tools = output / "sdk", output / "ndk"
    (sdk / "platforms/android-34").mkdir(parents=True, exist_ok=True)
    jar = sdk / "platforms/android-34/android.jar"
    if not jar.exists():
        jar.symlink_to(platform_jar.resolve())
    _links(tools / "toolchains/llvm/prebuilt/linux-aarch64/bin", ("llvm-readobj", "llvm-strip"))
    (tools / "source.properties").write_text("Pkg.Revision = 26.3.11579264\n")
    settings.update({"sdk": str(sdk), "ndk": str(tools), "ndk-host": "linux-aarch64"})

    project = output / "android"
    shutil.rmtree(project, ignore_errors=True)
    shutil.copytree(android / "src/android/templates", project)
    native = project / "libs" / ABI
    native.mkdir(parents=True)
    shutil.copy2(library, native)
    input_file = output / "deployment.json"
    input_file.write_text(json.dumps(settings))
    with (output / "package.log").open("w") as log:
        def run(*command) -> None:
            if subprocess.run([str(part) for part in command], stdout=log, stderr=subprocess.STDOUT).returncode:
                raise ValueError(f"{Path(command[0]).name} failed, see {output / 'package.log'}")

        run(deploy_tool(qt.host_version()), "--input", input_file, "--output", project, "--aux-mode",
            "--android-platform", "android-34")
        bundle_needed(native, build)
        for shared in native.glob("*.so"):
            run("llvm-strip", "--strip-unneeded", shared)
        add_compat(native, sysroot)
        identifier = "org.fca." + re.sub(r"[^a-z0-9]", "", name.lower())
        manifest = project / "AndroidManifest.xml"
        manifest.write_text(fix_manifest(manifest.read_text(), identifier))
        dex = output / "dex"
        shutil.rmtree(dex, ignore_errors=True)
        dex.mkdir()
        jars = sorted((project / "libs").glob("*.jar"))
        # QtApplication and QtActivity ship as Java sources, which Gradle would have compiled
        java, classes = android / "src/android/java", output / "classes"
        shutil.rmtree(classes, ignore_errors=True)
        run("javac", "--release", "11", "-classpath", os.pathsep.join(map(str, (platform_jar, *jars))),
            "-d", classes, *sorted((java / "src").rglob("*.java")))
        run("d8", "--min-api", "28", "--lib", platform_jar, "--output", dex, *jars, *sorted(classes.rglob("*.class")))
        run("aapt2", "compile", "--dir", java / "res", "-o", output / "qt-res.zip")
        run("aapt2", "compile", "--dir", project / "res", "-o", output / "res.zip")
        apk = output / f"{name}.apk"
        assets = project / "assets"
        assemble(run, output, apk, manifest, platform_jar, dex, native, assets if assets.is_dir() else None,
                 (output / "qt-res.zip", output / "res.zip"))
    return apk
