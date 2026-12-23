from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
import zipfile
from xml.sax.saxutils import escape
from pathlib import Path

from fca.analysis.detect import analyze_project
from fca.analysis.importer import import_project
from fca.rules.bionic_macros import compat_header
from fca.rules.shader_literals import adapt_shader_literals
from fca.rules.permissions import infer_permissions, manifest_permissions_xml

_CXX_SUFFIXES = {".cc", ".cpp", ".cxx"}
_ORIENTATIONS = {"unspecified", "landscape", "portrait", "sensorLandscape", "sensorPortrait"}


def manifest_options(report: dict) -> tuple[str, str]:
    features = report.get("features", {})
    permissions = infer_permissions({
        "network": any(item["needs_internet"] for item in features.get("networking", {}).values()),
        "capture": any(item["uses_capture"] for item in features.get("capture", {}).values()),
    })
    orientations = {item["orientation"] for item in features.get("window_config", {}).values() if item["orientation"]}
    orientation = orientations.pop() if len(orientations) == 1 else "unspecified"
    return manifest_permissions_xml(permissions), orientation


def build_android(workspace: Path, *, output: Path, sdl_library: Path,
                  sdl_include: Path, gfx_include: Path, gfx_library: Path, sysroot: Path,
                  android_jar: Path, revision: str | None = None,
                  framework_res: Path = Path("/system/framework/framework-res.apk"),
                  sdl_java: Path, keystore: Path | None = None,
                  extra_includes: tuple[Path, ...] = (), extra_lib_dirs: tuple[Path, ...] = (),
                  extra_libs: tuple[str, ...] = (), defines: tuple[str, ...] = (),
                  assets_dir: Path | None = None, assets_env: str | None = None,
                  ignore_unmapped_keys: bool = False, make_vars: dict[str, str] | None = None,
                  program: str | None = None, orientation: str | None = None,
                  extra_sources: tuple[Path, ...] = (), sources: tuple[str, ...] = (),
                  win32_shim: Path | None = None, assets_as: str | None = None, assets_cwd: str | None = None,
                  extra_cflags: tuple[str, ...] = (), extra_ldflags: tuple[str, ...] = ()) -> Path:
    workspace = Path(workspace).resolve()
    output = Path(output).resolve()
    if output == workspace or workspace in output.parents:
        raise ValueError("Output directory must be outside the imported source tree")
    if output.exists():
        raise ValueError(f"Output directory already exists: {output}")
    output.mkdir(parents=True, exist_ok=False)
    source = output / "source"
    source.mkdir()
    with tempfile.TemporaryDirectory(prefix="fca-android-import-") as temp:
        imported = import_project(workspace, Path(temp) / "project", revision)
        root = source / "project"
        shutil.copytree(imported, root)
    report = analyze_project(root, make_vars)
    if (not sources and report["build_systems"] not in (["CMake"], ["Make"])) or not report["languages"] or not set(report["languages"]) <= {"C", "C++"}:
        raise ValueError("Android profile supports one CMake or Make project written in C or C++")
    supported = set(_TOUCH_KEYS)
    keys = set(report["input"]["keys"])
    ignored_keys = sorted(keys - supported)
    if ignored_keys and not ignore_unmapped_keys:
        raise ValueError("Android touch profile currently supports detected SDLK_LEFT, SDLK_RIGHT, SDLK_UP, SDLK_DOWN, SDLK_SPACE, SDLK_RETURN, and SDLK_ESCAPE")
    keys &= supported
    if bool(assets_dir) != bool(assets_env):
        raise ValueError("--assets-dir and --assets-env go together")
    if assets_env and not re.fullmatch(r"[A-Z_][A-Z0-9_]*", assets_env):
        raise ValueError(f"Invalid environment variable name: {assets_env!r}")
    if assets_dir and not Path(assets_dir).is_dir():
        raise ValueError(f"Assets directory does not exist: {assets_dir}")
    if (assets_as or assets_cwd) and not assets_dir:
        raise ValueError("--assets-as and --assets-cwd need --assets-dir")
    if assets_cwd is not None and assets_cwd != "." and not re.fullmatch(r"[A-Za-z0-9_-]+", assets_cwd):
        raise ValueError(f"Invalid working folder name: {assets_cwd!r}")
    if assets_as and not re.fullmatch(r"[A-Za-z0-9_.-]+", assets_as):
        raise ValueError(f"Invalid assets folder name: {assets_as!r}")
    for name in defines:
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*(=.*)?", name):
            raise ValueError(f"Invalid define: {name!r}")
    targets = [item for item in report["targets"] if item["type"] == "executable" and item["sources"]]
    if sources:
        for relative in sources:
            path = (root / relative).resolve()
            if root.resolve() not in path.parents or not path.is_file() or path.suffix.lower() not in _CXX_SUFFIXES | {".c"}:
                raise ValueError(f"Source must be an existing C or C++ file inside the project: {relative}")
        targets = [{"name": program or Path(sources[0]).stem, "type": "executable", "sources": list(sources),
                    "include_dirs": [], "defines": []}]
    elif program:
        targets = [item for item in targets if item["name"] == program]
    if len(targets) != 1:
        names = ", ".join(sorted(item["name"] for item in targets)) or "none"
        raise ValueError(f"Android profile requires exactly one executable with listed C or C++ sources (choose with --program): {names}")
    target = targets[0]
    for extra in extra_sources:
        if not Path(extra).is_file() or Path(extra).suffix.lower() not in _CXX_SUFFIXES | {".c"}:
            raise ValueError(f"Extra source must be an existing C or C++ file: {extra}")
    shim = Path(win32_shim).resolve() if win32_shim else None
    shim_sources = []
    platform = None
    if shim:
        shim_sources = sorted((shim / "src").glob("*.cpp"))
        if not (shim / "include/windows.h").is_file() or not shim_sources:
            raise ValueError(f"Win32 compatibility layer not found in {shim}")
        extra_includes = (*extra_includes, shim / "include")
        extra_sources = (*extra_sources, *shim_sources)
        platform = shim / "include/fca_windows_platform.h"
        if not platform.is_file():
            defines = (*defines, "_WIN32", "WIN32")
    defines = (*target.get("defines", ()), *defines)
    if orientation is not None and orientation not in _ORIENTATIONS:
        raise ValueError(f"Invalid orientation: {orientation!r}")
    if not _safe_target_name(target["name"]):
        raise ValueError(f"Unsafe CMake target name: {target['name']!r}")
    if any(Path(name).suffix.lower() not in _CXX_SUFFIXES | {".c"} for name in target["sources"]):
        raise ValueError("Android profile currently supports C and C++ source files only")

    build = output / "build"
    logs = output / "logs"
    stage = output / "stage"
    for path in (build, logs):
        path.mkdir(parents=True, exist_ok=True)
    stage.mkdir()

    cc = Path(shutil.which("clang") or "clang")
    abi = "aarch64-linux-android24"
    sdl_library, sdl_include, gfx_include, gfx_library = map(Path, (sdl_library, sdl_include, gfx_include, gfx_library))
    sysroot, android_jar, framework_res = map(Path, (sysroot, android_jar, framework_res))
    for required in (cc, sysroot, sdl_library, sdl_include, gfx_include, gfx_library, android_jar, framework_res):
        if not required.exists():
            raise ValueError(f"Required Android build input does not exist: {required}")

    def run(name: str, command: list[str]) -> None:
        result = subprocess.run(command, text=True, capture_output=True)
        safe = list(map(str, command))
        for secret in ("-storepass", "-keypass", "--ks-pass", "--key-pass"):
            if secret in safe:
                safe[safe.index(secret) + 1] = "[REDACTED]"
        (logs / f"{name}.log").write_text("$ " + " ".join(safe) + "\n" + result.stdout + result.stderr)
        if result.returncode:
            raise ValueError(f"{name} failed ({result.returncode}); see {logs / (name + '.log')}")

    generated = build / "generated"
    generated.mkdir(exist_ok=True)
    for name, content in report["generated_headers"].items():
        header = (generated / name).resolve()
        if generated.resolve() not in header.parents:
            raise ValueError(f"Generated header escapes the build directory: {name!r}")
        header.parent.mkdir(parents=True, exist_ok=True)
        header.write_text(content)
    _sdl_header_alias(generated / "SDL2", (sdl_include, *map(Path, extra_includes), gfx_include,
                                           sdl_include.parent.parent / "include-config-release/SDL2"))
    compat = generated / "fca_compat.h"
    compat_text = compat_header()
    if shim and not platform.is_file() and (shim / "include/fca_win32_memory.h").is_file():
        compat_text += '#if defined(_WIN32)\n#include "fca_win32_memory.h"\n#endif\n'
    compat.write_text(compat_text)
    stdio_source = generated / "fca_stdio_log.c"
    stdio_source.write_text(_stdio_log_source())
    extra_sources = (*extra_sources, stdio_source)
    if assets_cwd is not None:
        cwd_source = generated / "fca_assets_cwd.c"
        cwd_source.write_text(_assets_cwd_source(assets_env, assets_cwd))
        extra_sources = (*extra_sources, cwd_source)
    adapted = {}
    for relative in report["source_files"]:
        path = root / relative
        text, count = adapt_shader_literals(path.read_text(encoding="utf-8", errors="replace"))
        if count:
            path.write_text(text)
            adapted[relative] = count
    (logs / "shaders.json").write_text(json.dumps(adapted, indent=2, sort_keys=True) + "\n")
    cxx = Path(shutil.which("clang++") or "clang++")
    uses_cxx = False
    include_dirs = [root / item for item in target["include_dirs"]]
    include_dirs.extend((generated, *map(Path, extra_includes), sdl_include, gfx_include,
                         sdl_include.parent.parent / "include-config-release/SDL2"))
    objects = []
    for index, relative in enumerate([*target["sources"], *map(str, extra_sources)]):
        obj = build / f"source-{index:03}.o"
        path = Path(relative)
        is_cxx = path.suffix.lower() in _CXX_SUFFIXES
        uses_cxx |= is_cxx
        source_defines = defines
        if path in shim_sources:
            source_defines = tuple(
                name for name in defines if name.partition("=")[0] not in {"_WIN32", "WIN32"}
            )
        compiler = ["ccache", str(cxx if is_cxx else cc)] if shutil.which("ccache") else [str(cxx if is_cxx else cc)]
        windows = ("-include", str(platform)) if platform and platform.is_file() and path not in shim_sources else ()
        command = [*compiler, f"--target={abi}", f"--sysroot={sysroot}", "-std=c++17" if is_cxx else "-std=c17",
                   "-fPIC", "-O2", "-Wall", "-Wextra", "-include", str(compat), *windows, *extra_cflags, *(f"-D{name}" for name in source_defines)]
        command.extend(f"-I{path}" for path in include_dirs)
        command.extend(("-c", str(root / path), "-o", str(obj)))
        run(f"compile-{index:03}", command)
        objects.append(obj)

    main_lib = build / "libmain.so"
    unwinders = sorted(sysroot.parent.glob("lib/clang/*/lib/linux/aarch64/libunwind.a")) if uses_cxx else []
    if uses_cxx and not unwinders:
        raise ValueError(f"C++ projects need libunwind.a from the NDK toolchain next to {sysroot}")
    run("link", [str(cxx if uses_cxx else cc), f"--target={abi}", f"--sysroot={sysroot}", "--unwindlib=none",
                  *(("-nostdlib++",) if uses_cxx else ()),
                  "-shared", "-fPIC", *map(str, objects), str(gfx_library), *map(str, unwinders[-1:]),
                  f"-L{sdl_library.parent}", *(f"-L{path}" for path in extra_lib_dirs), *extra_libs, *extra_ldflags,
                  "-lSDL2", *(("-lc++_shared",) if uses_cxx else ()),
                  "-landroid", "-llog", "-lGLESv1_CM",
                  "-lGLESv2", "-lOpenSLES", "-lEGL", "-ldl", "-lm",
                  "-Wl,--no-undefined", "-Wl,-soname,libmain.so", "-o", str(main_lib)])
    run("strip-rpath", ["patchelf", "--remove-rpath", str(main_lib)])

    package = "org.fca.game." + "game_" + re.sub(r"[^a-z0-9_]", "_", target["name"].lower())
    classes = build / "dex-classes"
    classes.mkdir(exist_ok=True)
    java_src = Path(sdl_java)
    java_files = sorted(java_src.glob("org/libsdl/app/*.java"))
    if not java_files:
        raise ValueError(f"Upstream SDL2 Java sources not found: {java_src}")
    app_java = build / "FcaSDLActivity.java"
    app_java.write_text(_activity_source(package, keys))
    extra_java = []
    assets_root = build / "assets"
    if assets_dir:
        shutil.copytree(assets_dir, assets_root / "fca-data" / (assets_as or "."), dirs_exist_ok=True)
        launcher_java = build / "FcaLauncherActivity.java"
        launcher_java.write_text(_launcher_source(package, assets_env))
        extra_java.append(str(launcher_java))
    run("javac", ["javac", "--release", "8", "-classpath", str(android_jar), "-d", str(classes),
                  *map(str, java_files), str(app_java), *extra_java])
    dex_dir = build / "dex"
    dex_dir.mkdir(exist_ok=True)
    run("d8", ["d8", "--min-api", "24", "--lib", str(android_jar), "--output", str(dex_dir),
               *map(str, classes.rglob("*.class"))])

    manifest = build / "AndroidManifest.xml"
    permissions_xml, detected_orientation = manifest_options(report)
    orientation = orientation or detected_orientation
    manifest.write_text(_manifest_xml(package, target["name"], permissions_xml, orientation, bool(assets_dir)))
    unsigned = build / "unsigned.apk"
    run("aapt2", ["aapt2", "link", "-o", str(unsigned), "--manifest", str(manifest),
                   "--min-sdk-version", "24", "--target-sdk-version", "35", "--version-code", "1",
                   "--version-name", "1.0", "-I", str(framework_res),
                   *(("-A", str(assets_root)) if assets_dir else ())])
    with zipfile.ZipFile(unsigned) as bundle:
        bundle.extractall(stage)
    (stage / "lib/arm64-v8a").mkdir(parents=True)
    shutil.copy2(sdl_library, stage / "lib/arm64-v8a/libSDL2.so")
    shutil.copy2(main_lib, stage / "lib/arm64-v8a/libmain.so")
    dynamic = subprocess.run(["llvm-readelf", "-d", str(sdl_library)], text=True, capture_output=True, check=False)
    if dynamic.returncode:
        raise ValueError(f"Cannot inspect SDL2 shared library: {dynamic.stderr.strip()}")
    if "libc++_shared.so" in dynamic.stdout:
        stl = Path(sysroot) / "usr/lib/aarch64-linux-android/libc++_shared.so"
        if not stl.is_file():
            raise ValueError(f"SDL2 needs libc++_shared.so but it is missing: {stl}")
        shutil.copy2(stl, stage / "lib/arm64-v8a/libc++_shared.so")
    shutil.copy2(dex_dir / "classes.dex", stage / "classes.dex")
    aligned = build / "aligned.apk"
    unsigned_full = build / "unsigned-full.apk"
    with zipfile.ZipFile(unsigned_full, "w", compression=zipfile.ZIP_STORED) as bundle:
        for path in sorted(stage.rglob("*")):
            if path.is_file():
                bundle.write(path, path.relative_to(stage).as_posix())
    run("zipalign", ["zipalign", "-f", "-p", "4", str(unsigned_full), str(aligned)])

    key = Path(keystore) if keystore else Path(os.environ.get("FCA_ANDROID_KEYSTORE", output / "debug.keystore"))
    password = os.environ.get("FCA_ANDROID_KEYSTORE_PASSWORD", "android")
    alias = os.environ.get("FCA_ANDROID_KEY_ALIAS", "androiddebugkey")
    if not key.exists():
        run("keytool", ["keytool", "-genkeypair", "-keystore", str(key), "-storepass", password,
                         "-keypass", password, "-alias", alias, "-keyalg", "RSA", "-keysize", "2048",
                         "-validity", "10000", "-dname", "CN=Android Debug,O=Android,C=US"])
    apk = output / f"{target['name']}-arm64-v8a.apk"
    run("apksigner", ["apksigner", "sign", "--ks", str(key), "--ks-pass", f"pass:{password}",
                       "--key-pass", f"pass:{password}", "--out", str(apk), str(aligned)])
    run("verify", ["apksigner", "verify", "--verbose", str(apk)])
    controls = {key: _button_description(key, keys) for key in sorted(keys)}
    (logs / "build.json").write_text(json.dumps({"package": package, "activity": f"{package}.FcaSDLActivity",
        "label": target["name"], "keys": sorted(keys), "supported_touch_keys": sorted(supported),
        "unsupported_key_behavior": "ignored" if ignored_keys else "build fails", "ignored_keys": ignored_keys, "controls": controls,
        "apk": str(apk)}, indent=2) + "\n")
    return apk


def export_android_source_into(output: Path, sdl_source: Path, gfx_source: Path) -> Path:
    output = Path(output).resolve()
    source = output / "source"
    project = source / "project"
    if not project.is_dir():
        raise ValueError("APK output does not contain the imported project")
    report = analyze_project(project)
    target = next(item for item in report["targets"] if item["type"] == "executable")
    deps = source / "third_party"
    deps.mkdir(exist_ok=True)
    for origin, name, sentinel in ((sdl_source, "SDL2", "CMakeLists.txt"),
                                   (gfx_source, "SDL2_gfx", "SDL2_gfxPrimitives.c")):
        origin = Path(origin).resolve()
        if output == origin or output in origin.parents or origin in output.parents:
            raise ValueError("APK output and dependency source trees must not contain one another")
        if not (origin / sentinel).is_file():
            raise ValueError(f"Invalid {name} source root: {origin}")
        shutil.copytree(origin, deps / name)
    plan = {"target": target, "keys": sorted(report["input"]["keys"]),
            "generated_headers": report["generated_headers"],
            "sdl": "third_party/SDL2", "gfx": "third_party/SDL2_gfx",
            "compiler": "clang/clang++ --target=aarch64-linux-android24 --sysroot=<NDK sysroot> -std=c17/c++17 -fPIC -O2 -Wall -Wextra",
            "prerequisites": ["Termux: cmake, ninja, clang, patchelf, zip, python, Java",
                              "Android SDK: android.jar, aapt2, d8, zipalign, apksigner",
                              "Android NDK: arm64-v8a API 24 LLVM toolchain"]}
    (source / "plan.json").write_text(json.dumps(plan, indent=2) + "\n")
    shutil.copy2(output / "build" / "AndroidManifest.xml", source / "AndroidManifest.xml")
    shutil.copy2(output / "build" / "FcaSDLActivity.java", source / "FcaSDLActivity.java")
    (source / "LICENSES.md").write_text("""# Bundled dependency licenses\n\n- SDL2: `third_party/SDL2/LICENSE.txt` (zlib license).\n- SDL2_gfx: `third_party/SDL2_gfx/COPYING` (zlib license).\n- Game source: see license files in `project/`.\n""")
    shutil.copy2(Path(__file__).with_name("android_source_builder.py"), source / "build.py")
    (source / "README.md").write_text(_export_instructions())
    return source


def _manifest_xml(package: str, label: str, permissions_xml: str, orientation: str, launcher: bool) -> str:
    intent = '<intent-filter><action android:name="android.intent.action.MAIN" /><category android:name="android.intent.category.LAUNCHER" /></intent-filter>'
    game_filter = "" if launcher else f"\n      {intent}"
    launcher_activity = (
        f'\n    <activity android:name="{package}.FcaLauncherActivity" android:screenOrientation="{orientation}" '
        f'android:exported="true">\n      {intent}\n    </activity>'
        if launcher else ""
    )
    return f'''<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="{package}">
  <uses-sdk android:minSdkVersion="24" android:targetSdkVersion="35" />
{permissions_xml}  <application android:label="{escape(label)}" android:hasCode="true" android:theme="@android:style/Theme.Material.NoActionBar" android:hardwareAccelerated="true">{launcher_activity}
    <activity android:name="{package}.FcaSDLActivity" android:screenOrientation="{orientation}" android:configChanges="orientation|keyboardHidden|screenSize|uiMode" android:exported="{"false" if launcher else "true"}">
      <meta-data android:name="android.app.lib_name" android:value="main" />{game_filter}
    </activity>
  </application>
</manifest>
'''


_LAUNCHER_TEMPLATE = """package @PACKAGE@;

import android.app.Activity;
import android.content.Intent;
import android.content.res.AssetManager;
import android.os.Bundle;
import android.system.Os;
import android.view.Gravity;
import android.widget.TextView;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;

public class FcaLauncherActivity extends Activity {
    private TextView status;

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        status = new TextView(this);
        status.setGravity(Gravity.CENTER);
        status.setTextSize(18);
        status.setText("Preparando datos...");
        setContentView(status);
        new Thread(new Runnable() {
            public void run() { prepare(); }
        }).start();
    }

    private void prepare() {
        try {
            File root = new File(getFilesDir(), "fca-data");
            File mark = new File(getFilesDir(), "fca-data.listo");
            String stamp = String.valueOf(getPackageManager().getPackageInfo(getPackageName(), 0).lastUpdateTime);
            if (!mark.isFile() || !stamp.equals(read(mark))) {
                copy(getAssets(), "fca-data", root);
                write(mark, stamp);
            }
            Os.setenv("@ENV@", root.getAbsolutePath(), true);
            runOnUiThread(new Runnable() {
                public void run() {
                    startActivity(new Intent(FcaLauncherActivity.this, FcaSDLActivity.class));
                    finish();
                }
            });
        } catch (final Exception error) {
            runOnUiThread(new Runnable() {
                public void run() { status.setText("No se pudieron preparar los datos: " + error); }
            });
        }
    }

    private static void copy(AssetManager assets, String path, File target) throws IOException {
        String[] names = assets.list(path);
        if (names != null && names.length > 0) {
            target.mkdirs();
            for (String name : names) copy(assets, path + "/" + name, new File(target, name));
            return;
        }
        File parent = target.getParentFile();
        if (parent != null) parent.mkdirs();
        try (InputStream in = assets.open(path); OutputStream out = new FileOutputStream(target)) {
            byte[] buffer = new byte[65536];
            for (int n; (n = in.read(buffer)) > 0; ) out.write(buffer, 0, n);
        } catch (IOException missing) {
            target.mkdirs();
        }
    }

    private static String read(File file) throws IOException {
        try (InputStream in = new java.io.FileInputStream(file)) {
            byte[] data = new byte[(int) file.length()];
            int offset = 0;
            while (offset < data.length) {
                int n = in.read(data, offset, data.length - offset);
                if (n < 0) break;
                offset += n;
            }
            return new String(data, 0, offset);
        }
    }

    private static void write(File file, String text) throws IOException {
        try (OutputStream out = new FileOutputStream(file)) { out.write(text.getBytes()); }
    }
}
"""


def _stdio_log_source() -> str:
    return """#include <android/log.h>
#include <pthread.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>

static int fca_pipe[2];

static void *fca_stdio_reader(void *unused)
{
    char buffer[1024];
    size_t used = 0;
    ssize_t count;
    (void)unused;
    while ((count = read(fca_pipe[0], buffer + used, sizeof buffer - used - 1)) > 0) {
        char *start = buffer;
        char *end;
        used += (size_t)count;
        buffer[used] = 0;
        while ((end = memchr(start, '\\n', (size_t)(buffer + used - start))) != NULL) {
            *end = 0;
            __android_log_write(ANDROID_LOG_INFO, "fca-stdio", start);
            start = end + 1;
        }
        used = (size_t)(buffer + used - start);
        memmove(buffer, start, used);
        if (used >= sizeof buffer - 1) {
            buffer[used] = 0;
            __android_log_write(ANDROID_LOG_INFO, "fca-stdio", buffer);
            used = 0;
        }
    }
    return NULL;
}

__attribute__((constructor)) static void fca_stdio_to_log(void)
{
    pthread_t thread;
    if (pipe(fca_pipe) != 0) {
        return;
    }
    setvbuf(stdout, NULL, _IOLBF, 0);
    setvbuf(stderr, NULL, _IONBF, 0);
    dup2(fca_pipe[1], 1);
    dup2(fca_pipe[1], 2);
    if (pthread_create(&thread, NULL, fca_stdio_reader, NULL) == 0) {
        pthread_detach(thread);
    }
}
"""


def _sdl_header_alias(target: Path, directories) -> None:
    target.mkdir(parents=True, exist_ok=True)
    for directory in directories:
        directory = Path(directory)
        if not directory.is_dir():
            continue
        for header in sorted(directory.glob("SDL*.h")):
            link = target / header.name
            if not link.exists():
                link.symlink_to(header.resolve())


def _assets_cwd_source(env_name: str, subfolder: str = ".") -> str:
    enter = ""
    if subfolder != ".":
        enter = (
            f'        char path[4096];\n        snprintf(path, sizeof path, "%s/{subfolder}", folder);\n'
            "        mkdir(path, 0777);\n        chdir(path);\n"
        )
    else:
        enter = "        chdir(folder);\n"
    return (
        "#define _GNU_SOURCE\n#include <dlfcn.h>\n#include <stdio.h>\n#include <stdlib.h>\n#include <sys/stat.h>\n#include <unistd.h>\n"
        "typedef struct SDL_RWops SDL_RWops;\nSDL_RWops *SDL_RWFromFP(void *fp, int autoclose);\n"
        "SDL_RWops *SDL_RWFromFile(const char *file, const char *mode)\n{\n"
        "    static SDL_RWops *(*next)(const char *, const char *);\n"
        "    FILE *handle = file && mode ? fopen(file, mode) : NULL;\n"
        "    if (handle) {\n        return SDL_RWFromFP(handle, 1);\n    }\n"
        '    if (!next) {\n        next = (SDL_RWops *(*)(const char *, const char *))dlsym(RTLD_NEXT, "SDL_RWFromFile");\n    }\n'
        "    return next ? next(file, mode) : NULL;\n}\n"
        "__attribute__((constructor)) static void fca_assets_chdir(void)\n{\n"
        f'    const char *folder = getenv("{env_name}");\n'
        "    if (folder && *folder) {\n" + enter + "    }\n}\n"
    )


def _launcher_source(package: str, env_name: str) -> str:
    return _LAUNCHER_TEMPLATE.replace("@PACKAGE@", package).replace("@ENV@", env_name)


def _export_instructions() -> str:
    return """# Rebuild Android APK\n\nThis folder can be moved and rebuilt without FCA or the original repository. Python 3, CMake, Ninja, Clang, patchelf, Java, Android SDK and NDK tools must be installed separately. SDL2 and SDL2_gfx sources and their license files are included.\n\nFrom this directory, pass the NDK and platform android.jar. The build tools must be on PATH in Termux. You can also provide a directory of host-compatible build tools with --build-tools.\n\n```sh\npython3 build.py --ndk /path/to/ndk --android-jar /path/to/platforms/android-35/android.jar\n```\n\nThe APK and intermediate files are created in `../build/`. Set `CCACHE_DIR` to enable persistent ccache when available. Relative source and compiler inputs are recorded in `plan.json`.\n"""


def _activity_source(package: str, keys: set[str]) -> str:
    return f'''package {package};

import android.os.Bundle;
import android.view.Gravity;
import android.view.KeyEvent;
import android.view.MotionEvent;
import android.view.View;
import android.widget.Button;
import android.widget.FrameLayout;
import org.libsdl.app.SDLActivity;
import java.util.HashSet;
import java.util.Set;

public class FcaSDLActivity extends SDLActivity {{
    private final Set<Integer> held = new HashSet<Integer>();
    private FrameLayout controls;

    @Override protected void onCreate(Bundle state) {{
        super.onCreate(state);
        controls = new FrameLayout(this);
        addContentView(controls, new FrameLayout.LayoutParams(-1, -1));
        {''.join(_button_line(key, keys) for key in sorted(keys))}
    }}

    private void addButton(String label, final int key, int gravity, int x, int y) {{
        Button button = new Button(this);
        button.setText(label);
        button.setAlpha(0.72f);
        FrameLayout.LayoutParams p = new FrameLayout.LayoutParams(dp(68), dp(56), gravity);
        p.leftMargin = dp(x); p.rightMargin = dp(x); p.bottomMargin = dp(y);
        controls.addView(button, p);
        button.setOnTouchListener(new View.OnTouchListener() {{
            public boolean onTouch(View view, MotionEvent event) {{
                if (event.getAction() == MotionEvent.ACTION_DOWN) press(key);
                else if (event.getAction() == MotionEvent.ACTION_UP || event.getAction() == MotionEvent.ACTION_CANCEL) release(key);
                return true;
            }}
        }});
    }}

    private int dp(int value) {{ return (int)(value * getResources().getDisplayMetrics().density + 0.5f); }}
    private void press(int key) {{ if (held.add(key)) onNativeKeyDown(key); }}
    private void release(int key) {{ if (held.remove(key)) onNativeKeyUp(key); }}
    private void releaseAll() {{ for (Integer key : new HashSet<Integer>(held)) release(key); }}
    @Override protected void onPause() {{ releaseAll(); super.onPause(); }}
    @Override public void onWindowFocusChanged(boolean focus) {{ super.onWindowFocusChanged(focus); if (!focus) releaseAll(); }}
    @Override protected void onDestroy() {{ releaseAll(); super.onDestroy(); }}
}}
'''


_TOUCH_KEYS = ("LEFT", "RIGHT", "UP", "DOWN", "SPACE", "RETURN", "ESCAPE")
_KEYCODES = {
    "LEFT": ("LEFT", "KEYCODE_DPAD_LEFT"),
    "RIGHT": ("RIGHT", "KEYCODE_DPAD_RIGHT"),
    "UP": ("UP", "KEYCODE_DPAD_UP"),
    "DOWN": ("DOWN", "KEYCODE_DPAD_DOWN"),
    "SPACE": ("SPACE", "KEYCODE_SPACE"),
    "RETURN": ("ENTER", "KEYCODE_ENTER"),
    "ESCAPE": ("ESC", "KEYCODE_ESCAPE"),
}


def _button_position(key: str, keys: set[str] | None) -> tuple[str, int, int]:
    cross = bool(keys and keys & {"UP", "DOWN"})
    if key == "LEFT":
        return "LEFT", 20, 20
    if key == "RIGHT":
        return "LEFT", (172 if cross else 96), 20
    if key == "DOWN":
        return "LEFT", 96, 20
    if key == "UP":
        return "LEFT", 96, 84
    if key == "RETURN":
        return "RIGHT", 96, 20
    if key == "SPACE":
        return "RIGHT", 20, 84
    return "RIGHT", 20, 20


def _button_description(key: str, keys: set[str] | None) -> str:
    side, x, y = _button_position(key, keys)
    return f"{side.lower()}={x}dp,bottom={y}dp,size=68x56dp"


def _button_line(key: str, keys: set[str] | None = None) -> str:
    label, keycode = _KEYCODES.get(key, _KEYCODES["ESCAPE"])
    side, x, y = _button_position(key, keys)
    return f'        addButton("{label}", KeyEvent.{keycode}, Gravity.BOTTOM | Gravity.{side}, {x}, {y});\n'


def _safe_target_name(name: str) -> bool:
    return bool(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", name))
