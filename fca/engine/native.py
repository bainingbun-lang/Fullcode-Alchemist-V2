from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

from fca.engine import ndk, qt, qtapk, recipes, sdlapk
from fca.engine.toolchain import ABI, parse_diagnostics, parse_link

# Qt 6.12 does not run below Android 9
API = 28
COMPAT = Path(__file__).with_name("compat")
TOOLCHAIN = COMPAT / "fca_android.toolchain.cmake"
_TESTS_ON = re.compile(r"^((?:\w+_)?(?:UNIT_TESTS|BUILD_TESTS|BUILD_TESTING)):BOOL=ON$", re.M)
_HOST_INCLUDE = re.compile(rb'^([ \t]*#[ \t]*include[ \t]*)"/usr/include/([^"]+)"', re.M)
_C_FAMILY = {".c", ".cc", ".cpp", ".cxx", ".h", ".hh", ".hpp"}
_QT_COMPONENT = re.compile(r'Failed to find required Qt component\s+"(\w+)"')
_NOT_STATIC = re.compile(r"\[([\w.+-]+)\] resolved lib missing")
_NESTED_FAILURE = re.compile(r"Command failed.*?/_deps/([\w.+-]+)/work/", re.S)
# what FCA knows about libraries whose Android build the project does not describe
KNOWN = {
    "wxwidgets": {
        # base only, with the system zlib; wx's Android overrides assume 32 bits and no locale
        "settings": {"wxUSE_GUI": "OFF", "wxUSE_ZLIB": "sys"},
        "patches": (
            ("include/wx/android/config_android.h", "#if !defined(__WXQT__)",
             "#if !defined(__WXQT__) && !defined(__LP64__)"),
            ("include/wx/android/chkconf.h", "#ifndef __WXQT__",
             "#if !defined(__WXQT__) && !defined(__LP64__)"),
        ),
    },
}


def bionic_libraries(directory: Path, sysroot: Path) -> Path:
    # names projects written for Linux link: bionic keeps pthread and rt in libc, the NDK hides the other two, X11 has only inline stubs
    directory.mkdir(parents=True, exist_ok=True)
    # Termux clang answers -static-libstdc++ with a static c++_shared, which only exists as this
    (directory / "libc++_shared.a").write_text("INPUT(-lc++_static -lc++abi)\n")
    for name in ("pthread", "rt", "X11"):
        archive = directory / f"lib{name}.a"
        if not archive.is_file():
            subprocess.run(["llvm-ar", "rc", str(archive)], check=True)
    for found in (sysroot / "usr/lib/aarch64-linux-android/libc++_shared.so",
                  *sorted(sysroot.parent.glob("lib/clang/*/lib/linux/aarch64/libatomic.a"))[-1:]):
        link = directory / found.name
        if found.is_file() and not link.exists():
            link.symlink_to(found)
    return directory


def stub_qt_component(root: Path, component: str, version: str) -> Path:
    name = f"Qt6{component}"
    directory = root / "stubs" / name
    directory.mkdir(parents=True, exist_ok=True)
    headers = COMPAT / "qt_absent" / component
    usage = (f"  set_target_properties(Qt6::{component} PROPERTIES INTERFACE_INCLUDE_DIRECTORIES \"{headers}\")\n"
             if headers.is_dir() else "")
    (directory / f"{name}Config.cmake").write_text(
        f"set({name}_FOUND TRUE)\n"
        f"if(NOT TARGET Qt6::{component})\n"
        f"  add_library(Qt6::{component} INTERFACE IMPORTED GLOBAL)\n"
        f"{usage}"
        f"  add_library(Qt::{component} ALIAS Qt6::{component})\n"
        "endif()\n")
    (directory / f"{name}ConfigVersion.cmake").write_text(
        f"set(PACKAGE_VERSION {version})\nset(PACKAGE_VERSION_COMPATIBLE TRUE)\n")
    return directory


def prepare_source(source: Path, output: Path) -> tuple[Path, list[str]]:
    target = output / "source"
    if not target.exists():
        partial = output / "source.partial"
        shutil.rmtree(partial, ignore_errors=True)
        shutil.copytree(source, partial, symlinks=True, ignore=shutil.ignore_patterns(".git"))
        partial.rename(target)
    changed = []
    for path in sorted(target.rglob("*")):
        if path.suffix.lower() in _C_FAMILY and path.is_file() and not path.is_symlink():
            data = path.read_bytes()
            fixed = _HOST_INCLUDE.sub(rb"\1<\2>", data)
            if fixed != data:
                path.write_bytes(fixed)
                changed.append(f"host-include:{path.relative_to(target).as_posix()}")
    return target, changed


class Configuration:
    def __init__(self, source: Path, build: Path, sysroot: Path, defines: tuple[str, ...] = ()):
        self.source, self.build, self.sysroot = Path(source), Path(build), sysroot
        self.defines = list(defines)
        self.prefixes: list[Path] = []
        self.stubs: dict[str, Path] = {}
        self.applied: list[str] = []
        self.static: list[str] = []
        self.known: list[str] = []
        self.tools: list[str] = []
        self.log = ""

    @staticmethod
    def dependency_block(name: str) -> str:
        entry = KNOWN[name]
        lines = [f'  set({key} {value} CACHE {"BOOL" if value in ("ON", "OFF") else "STRING"} "" FORCE)'
                 for key, value in entry.get("settings", {}).items()]
        # applied by the toolchain because the project's scripts extract the source again on every attempt
        for file, old, new in entry.get("patches", ()):
            path = f"${{CMAKE_SOURCE_DIR}}/{file}"
            lines += [f'  if(EXISTS "{path}")', f'    file(READ "{path}" _fca_text)',
                      f'    string(FIND "${{_fca_text}}" [==[{new}]==] _fca_done)',
                      "    if(_fca_done EQUAL -1)",
                      f'      string(REPLACE [==[{old}]==] [==[{new}]==] _fca_text "${{_fca_text}}")',
                      f'      file(WRITE "{path}" "${{_fca_text}}")', "    endif()", "  endif()"]
        body = "\n".join(lines)
        return f'if(CMAKE_BINARY_DIR MATCHES "/_deps/{re.escape(name)}/")\n{body}\nendif()\n'

    def command(self) -> list[str]:
        prefixes = ";".join(map(str, self.prefixes))
        host = qt.host_path() if any((path / "lib/cmake/Qt6").is_dir() for path in self.prefixes) else None
        toolchain = self.build.parent / "android.toolchain.cmake"
        toolchain.write_text(
            f'set(FCA_API {API})\n'
            f'set(FCA_SYSROOT "{self.sysroot}")\n'
            f'set(FCA_LIBRARIES "{bionic_libraries(self.build.parent / "bionic", self.sysroot)}")\n'
            f'set(FCA_PREFIXES "{prefixes}")\n'
            f'set(CMAKE_MAKE_PROGRAM "{shutil.which("ninja")}" CACHE FILEPATH "")\n'
            f'set(FCA_STATIC_DEPS "{"|".join(map(re.escape, self.static))}")\n'
            + "".join(map(self.dependency_block, self.known))
            + f'include("{TOOLCHAIN}")\n')
        command = ["cmake", "-S", str(self.source), "-B", str(self.build), "-G", "Ninja",
                   f"-DCMAKE_TOOLCHAIN_FILE={toolchain}", f"-DCMAKE_PREFIX_PATH={prefixes}",
                   "-DCMAKE_BUILD_TYPE=Release", "-DCMAKE_EXPORT_COMPILE_COMMANDS=ON"]
        if host:
            command += [f"-DQT_HOST_PATH={host}", f"-DQT_HOST_PATH_CMAKE_DIR={host}/lib/cmake"]
        command += [f"-DQt6{name}_DIR={path}" for name, path in self.stubs.items()]
        if self.tools:
            # tools the project only needs to exist, because FCA does their job itself
            include = self.build.parent / "project.cmake"
            include.write_text("".join(
                f"if(NOT TARGET {tool})\n  add_executable({tool} IMPORTED GLOBAL)\n"
                f'  set_target_properties({tool} PROPERTIES IMPORTED_LOCATION "{shutil.which("true")}")\nendif()\n'
                for tool in self.tools))
            command.append(f"-DCMAKE_PROJECT_INCLUDE={include}")
        return command + [f"-D{item}" for item in self.defines]

    def provide(self, output: str) -> bool:
        if found := _QT_COMPONENT.search(output):
            component = found[1]
            module = qt.module_of(component)
            if module:
                qt.fetch(module)
                action = f"qt-module:{module}"
            else:
                self.stubs[component] = stub_qt_component(self.build.parent, component, qt.host_version())
                action = f"qt-absent-on-android:{component}"
        elif re.search(r'provided by\s+"Qt6"|Could NOT find Qt6\b', output):
            prefix = qt.fetch("qtbase")
            self.prefixes.append(prefix)
            action = "qt-module:qtbase"
        elif "Could not locate Android SDK build tools" in output:
            # FCA packages the APK itself, so Qt only needs a revision to write down
            self.defines.append("QT_ANDROID_SDK_BUILD_TOOLS_REVISION=34.0.0")
            action = "qt-packaging-by-fca"
        elif "Unable to detect androiddeployqt" in output:
            self.tools.append("Qt6::androiddeployqt")
            action = "qt-deploy-tool-replaced"
        elif needed := [name for name in recipes.missing(output) if f"built-from-source:{name}" not in self.applied]:
            self.prefixes.append(recipes.build(needed[0], self.sysroot, Configuration))
            action = f"built-from-source:{needed[0]}"
        elif found := _NOT_STATIC.search(output):
            self.static.append(found[1])
            shutil.rmtree(self.build / "_deps" / found[1], ignore_errors=True)
            action = f"static-dependency:{found[1]}"
        elif (found := _NESTED_FAILURE.search(output)) and found[1] in KNOWN and found[1] not in self.known:
            self.known.append(found[1])
            shutil.rmtree(self.build / "_deps" / found[1], ignore_errors=True)
            action = f"android-recipe:{found[1]}"
        else:
            return False
        if action in self.applied:
            return False
        self.applied.append(action)
        return True

    def skip_tests(self, options: list[str]) -> bool:
        action = f"tests-off:{','.join(options)}"
        if not options or action in self.applied:
            return False
        self.defines += [f"{name}=OFF" for name in options]
        self.applied.append(action)
        return True

    def reset(self) -> None:
        # dependencies the project builds live in the build tree, so only the configuration is discarded
        (self.build / "CMakeCache.txt").unlink(missing_ok=True)
        shutil.rmtree(self.build / "CMakeFiles", ignore_errors=True)

    def run(self, attempts: int = 30) -> bool:
        ndk.ensure_platform(self.sysroot, API)
        for _ in range(attempts):
            self.reset()
            query = self.build / ".cmake/api/v1/query"
            query.mkdir(parents=True, exist_ok=True)
            (query / "codemodel-v2").touch()
            result = subprocess.run(self.command(), text=True, capture_output=True)
            self.log = result.stdout + result.stderr
            (self.build.parent / "configure.log").write_text(self.log)
            if not result.returncode:
                # test programs are not part of the app and cost a large share of the build
                options = _TESTS_ON.findall((self.build / "CMakeCache.txt").read_text(errors="replace"))
                if not self.skip_tests(options):
                    return True
                continue
            if not self.provide(self.log):
                return False
        return False


def compile_units(build: Path, source: Path) -> list[tuple[str, bool]]:
    units = []
    for entry in json.loads((build / "compile_commands.json").read_text()):
        path = Path(entry["file"])
        name = path.relative_to(source if source in path.parents else build).as_posix()
        units.append((name, (Path(entry["directory"]) / entry["output"]).is_file()))
    return units


def area(name: str) -> str:
    parts = name.split("/")
    if parts[0] in ("src", "au3", "muse") and len(parts) > 2:
        return "/".join(parts[:2])
    return "generated" if "autogen" in name else parts[0]


def measure(build: Path, source: Path, log: str) -> dict:
    areas: dict[str, list[int]] = {}
    for name, done in compile_units(build, source):
        counts = areas.setdefault(area(name), [0, 0])
        counts[0] += done
        counts[1] += 1
    gaps: dict[tuple[str, str], set[str]] = {}
    for gap in [*parse_diagnostics(log, source), *parse_link(log)]:
        gaps.setdefault((gap.kind, gap.key), set()).add(gap.file)
    return {
        "compiled": sum(done for done, _ in areas.values()),
        "units": sum(total for _, total in areas.values()),
        "areas": {name: f"{done}/{total}" for name, (done, total) in sorted(areas.items())},
        "gaps": [{"kind": kind, "key": key, "files": len(files), "example": min(files)}
                 for (kind, key), files in sorted(gaps.items(), key=lambda item: -len(item[1]))],
    }


_NOT_FOUND = re.compile(r"sh: \d+: ([\w.+-]+): not found")


def compile_all(build: Path, jobs: int) -> str:
    path = os.environ.get("PATH", "")
    # an NDK build expects its libc++ on the device; Termux has one
    libraries = {"LD_LIBRARY_PATH": f"{os.environ['PREFIX']}/lib"} if "PREFIX" in os.environ else {}
    ran: set[str] = set()
    while True:
        with (build.parent / "build.log").open("w") as log:
            subprocess.run(["cmake", "--build", str(build), "-j", str(jobs), "--", "-k", "0"],
                           stdout=log, stderr=subprocess.STDOUT, env={**os.environ, **libraries, "PATH": path})
        text = (build.parent / "build.log").read_text(errors="replace")
        # the project runs programs it builds itself; the phone is the target, so they run here
        tools = sorted(set(_NOT_FOUND.findall(text)) - ran)
        ran.update(tools)
        built = [tool for tool in tools
                 if not subprocess.run(["cmake", "--build", str(build), "--target", tool], capture_output=True).returncode]
        found = [str(file.parent) for tool in built for file in build.rglob(tool) if file.is_file()]
        if not found:
            return text
        path = os.pathsep.join([*found, path])


def ndk_sysroot() -> Path:
    deps = Path(os.environ.get("FCA_DEPS", Path.home() / "fca-deps"))
    path = Path(os.environ.get("NDK_SYSROOT", deps / "ndk/sysroot"))
    if not path.is_dir():
        raise ValueError(f"missing NDK sysroot (NDK_SYSROOT): {path}")
    return ndk.modern(path, deps / "ndk-r28")


def survey(source: Path, output: Path, *, sysroot: Path | None = None, defines: tuple[str, ...] = (), jobs: int = 2,
           resume: bool = False, apk: bool = False, data: tuple[Path, ...] = ()) -> dict:
    source, output = Path(source).resolve(), Path(output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    source, transforms = prepare_source(source, output)
    sysroot = sysroot or ndk_sysroot()
    # one cache for every build directory, keyed by relative paths
    os.environ.setdefault("CCACHE_BASEDIR", str(output))
    os.environ.setdefault("CCACHE_NOHASHDIR", "1")
    saved = output / "survey.json"
    report = json.loads(saved.read_text()) if resume and saved.is_file() else {}
    if report.get("configured") and (output / "build/build.ninja").is_file():
        # ninja reconfigures by itself when the project's scripts change
        bionic_libraries(output / "bionic", sysroot)
    else:
        configuration = Configuration(source, output / "build", sysroot, defines)
        configured = configuration.run()
        report = {"target": ABI.removesuffix("24") + str(API), "configured": configured,
                  "applied": configuration.applied, "transforms": transforms,
                  "error": "" if configured else configuration.log[-3000:]}
    if report["configured"]:
        report.update(measure(output / "build", source, compile_all(output / "build", jobs)))
    saved.write_text(json.dumps(report, indent=2) + "\n")
    if apk and report["configured"]:
        cache = (output / "build/CMakeCache.txt").read_text(errors="replace")
        qt_app = re.search(r"^Qt6Core_DIR:", cache, re.M)
        extra = () if qt_app else (data,)
        report["apk"] = str((qtapk if qt_app else sdlapk).package(output / "build", output, sysroot, *extra))
        saved.write_text(json.dumps(report, indent=2) + "\n")
    return report
