from __future__ import annotations

import os
import re
import shlex
import shutil
import subprocess
from pathlib import Path

from fca.build.android import _LAUNCHER_TEMPLATE, _manifest_xml, _stdio_log_source
from fca.engine import qtapk

# the activity loads libmain.so and calls SDL_main; desktop programs read their data from the current folder
_ENTRY = """#include <stdlib.h>
#include <unistd.h>
int main(int, char **);
__attribute__((visibility("default"))) int SDL_main(int argc, char **argv)
{
    const char *data = getenv("FCA_DATA");
    if (data) { setenv("HOME", data, 1); chdir(data); }
    return main(argc, argv);
}
"""


def link_command(build: Path, library: str = "libSDL3") -> list[str]:
    """The line that links the one executable of the project that uses the library, tests aside."""
    commands = subprocess.run(["ninja", "-C", str(build), "-t", "commands"], check=True, text=True,
                              capture_output=True).stdout.splitlines()
    found = {}
    for line in commands:
        words = shlex.split(line.removeprefix(": && ").split(" && ")[0])
        if " -pie " in line and library in line and "-o" in words:
            name = words[words.index("-o") + 1]
            if not re.search(r"tests?$", name, re.I):
                found[name] = words
    if len(found) != 1:
        raise ValueError(f"expected one executable using {library}, found {sorted(found) or 'none'}")
    return next(iter(found.values()))


def _mentions(folder: Path, text: bytes) -> bool:
    return any(text in path.read_bytes() for path in folder.rglob("*.cpp"))


def project_activity(source: Path) -> tuple[str, Path] | None:
    """The SDL activity a project brings for Android, which its native code may call back into."""
    for path in sorted(source.rglob("*.java")) if source.is_dir() else ():
        text = path.read_text(errors="replace")
        found = re.search(r"class\s+(\w+)\s+extends\s+SDLActivity\b", text)
        package = re.search(r"^package\s+([\w.]+);", text, re.M)
        if found and package and "libsdl" not in path.parts:
            return f"{package[1]}.{found[1]}", path.parent
    return None


def android_library(build: Path) -> Path | None:
    """The library of a project that already builds itself as one when it sees Android."""
    commands = subprocess.run(["ninja", "-C", str(build), "-t", "commands"], check=True, text=True,
                              capture_output=True).stdout.splitlines()
    found = {word for line in commands if " -shared " in line and "libSDL3" in line
             for word in re.findall(r" -o (\S+\.so) ", line) if not Path(word).name.startswith("libSDL3")}
    return build / found.pop() if len(found) == 1 else None


def shared_link(words: list[str], objects: list[str], output: str) -> list[str]:
    command = []
    for word in words:
        if word.startswith("--dependency-file"):
            command.pop()
        elif word not in ("-pie", "-fPIE"):
            command.append(word)
    command[command.index("-o") + 1] = output
    return [*command, *objects, "-shared", "-Wl,-Bsymbolic", "-llog"]


def data_folder(stage: Path) -> Path:
    found = sorted(path for pattern in ("share/games/*", "share/*") for path in stage.glob(pattern)
                   if path.is_dir() and path.name not in ("games", "doc", "man", "icons", "applications", "pixmaps",
                                                          "metainfo"))
    return found[0] if found else stage


def package(build: Path, output: Path, sysroot: Path, data: tuple[Path, ...] = ()) -> Path:
    library = android_library(build)
    if library:
        words, name = [], library.stem.removeprefix("lib")
        sdl = next(build.rglob("CMakeCache.txt")).read_text(errors="replace")
        sdl = Path(re.search(r"^SDL3_DIR:\w+=(.+)$", sdl, re.M)[1]).parents[1] / "libSDL3.so"
    else:
        words = link_command(build)
        name = Path(words[words.index("-o") + 1]).name
        sdl = next(Path(word) for word in words if re.search(r"libSDL3[^/]*\.so", word))
    sdl = sdl.resolve()
    java = sdl.parents[2] / "src/android-project/app/src/main/java"
    if not java.is_dir():
        raise ValueError(f"SDL3 Java sources not found next to {sdl}")
    platform_jar = Path(os.environ.get("ANDROID_JAR", qtapk.deps() / "android.jar"))

    project = output / "android"
    shutil.rmtree(project, ignore_errors=True)
    native, assets = project / "libs" / qtapk.ABI, project / "assets"
    for directory in (native, assets, project / "classes", project / "dex"):
        directory.mkdir(parents=True)
    identifier = "org.fca." + re.sub(r"[^a-z0-9]", "", name.lower())
    package_dir = project / "java" / identifier.replace(".", "/")
    package_dir.mkdir(parents=True)
    base, overrides, own = "org.libsdl.app.SDLActivity", "", []
    if library and (activity := project_activity(output / "source")):
        base, own = activity[0], sorted(activity[1].glob("*.java"))
        stem = library.stem.removeprefix("lib")
        overrides = (f'\n    @Override protected String[] getLibraries() {{ return new String[] {{"SDL3", "{stem}"}}; }}'
                     f'\n    @Override protected String getMainSharedObject() {{ return "{library.name}"; }}\n')
    (package_dir / "FcaSDLActivity.java").write_text(
        f"package {identifier};\npublic class FcaSDLActivity extends {base} {{{overrides}}}\n")
    (package_dir / "FcaLauncherActivity.java").write_text(
        _LAUNCHER_TEMPLATE.replace("@PACKAGE@", identifier).replace("@ENV@", "FCA_DATA"))

    stage = output / "stage"
    shutil.rmtree(stage, ignore_errors=True)
    with (output / "package.log").open("w") as log:
        def run(*command, cwd=None) -> None:
            if subprocess.run([str(part) for part in command], cwd=cwd, stdout=log,
                              stderr=subprocess.STDOUT).returncode:
                raise ValueError(f"{Path(command[0]).name} failed, see {output / 'package.log'}")

        if library:
            shutil.copy2(library, native / (library.name if own else "libmain.so"))
            if (output / "source/data").is_dir() and _mentions(output / "source/src", b'"data.zip"'):
                shutil.make_archive(str(assets / "data"), "zip", output / "source/data")
        else:
            objects = []
            for stem, source in (("fca_entry", _ENTRY), ("fca_log", _stdio_log_source())):
                (project / f"{stem}.c").write_text(source)
                objects.append(str(project / f"{stem}.o"))
                run("clang", "--target=aarch64-linux-android28", f"--sysroot={sysroot}", "-fPIC", "-O2", "-c",
                    project / f"{stem}.c", "-o", objects[-1])
            run(*shared_link(words, objects, str(native / "libmain.so")), cwd=build)
            run("cmake", "--install", build, "--prefix", stage)
            shutil.copytree(data_folder(stage), assets / "fca-data")
        for extra in data:
            shutil.copytree(extra, assets / "fca-data", dirs_exist_ok=True)
        shutil.copy2(sdl, native)
        qtapk.bundle_needed(native, sdl.parent)
        shutil.copy2(sysroot / "usr/lib/aarch64-linux-android/libc++_shared.so", native)
        for shared in native.glob("*.so"):
            run("llvm-strip", "--strip-unneeded", shared)
        manifest = project / "AndroidManifest.xml"
        manifest.write_text(_manifest_xml(
            identifier, name, '  <uses-permission android:name="android.permission.INTERNET" />\n',
            "sensorLandscape", not library).replace('minSdkVersion="24"', 'minSdkVersion="28"')
            .replace("<application ", '<application android:extractNativeLibs="true" '))
        run("javac", "--release", "11", "-classpath", platform_jar, "-d", project / "classes",
            *sorted(java.rglob("*.java")), *own,
            *sorted(package_dir.glob("*.java")))
        run("d8", "--min-api", "28", "--lib", platform_jar, "--output", project / "dex",
            *sorted((project / "classes").rglob("*.class")))
        apk = output / f"{name}.apk"
        qtapk.assemble(run, output, apk, manifest, platform_jar, project / "dex", native, assets)
    return apk
