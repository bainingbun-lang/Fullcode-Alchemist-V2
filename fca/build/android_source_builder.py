#!/usr/bin/env python3
import argparse
import json
import os
import pathlib
import shutil
import shlex
import subprocess
import zipfile


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--ndk", required=True, type=pathlib.Path)
    parser.add_argument("--android-jar", required=True, type=pathlib.Path)
    parser.add_argument("--build-tools", type=pathlib.Path)
    args = parser.parse_args()
    root = pathlib.Path(__file__).resolve().parent
    plan = json.loads((root / "plan.json").read_text())
    ndk = args.ndk.resolve()
    host = "linux-x86_64"
    toolchain = ndk / "toolchains/llvm/prebuilt" / host
    sysroot = toolchain / "sysroot"
    for p in (sysroot, args.android_jar):
        if not p.exists():
            raise SystemExit(f"missing prerequisite: {p}")
    out = root.parent / "build"
    out.mkdir(exist_ok=True)
    work = out / "native"
    work.mkdir(exist_ok=True)
    overlay = work / "ndk-overlay"
    overlay.mkdir(exist_ok=True)
    for name in ("build", "meta", "sources", "source.properties"):
        original = ndk / name
        link = overlay / name
        if original.exists() and not link.exists():
            link.symlink_to(original, target_is_directory=original.is_dir())
    overlay_toolchain = overlay / "toolchains/llvm/prebuilt" / host
    overlay_toolchain.mkdir(parents=True, exist_ok=True)
    link = overlay_toolchain / "sysroot"
    if not link.exists():
        link.symlink_to(sysroot, target_is_directory=True)
    for name in ("clang", "clang++", "ld.lld", "llvm-ar", "llvm-ranlib", "llvm-strip", "llvm-nm"):
        link = overlay_toolchain / "bin" / name
        link.parent.mkdir(parents=True, exist_ok=True)
        host_tool = shutil.which(name)
        if not host_tool:
            raise SystemExit(f"missing Termux host tool on PATH: {name}")
        if link.is_symlink() and link.resolve() != pathlib.Path(host_tool).resolve():
            link.unlink()
        if name in ("clang", "clang++"):
            link.write_text(f"#!{shutil.which('sh')}\nexec {shlex.quote(os.path.abspath(host_tool))} \"$@\"\n")
            link.chmod(0o755)
        elif not link.exists():
            link.symlink_to(host_tool)
    resource = pathlib.Path(subprocess.check_output(["clang", "-print-resource-dir"], text=True).strip())
    clang_link = overlay_toolchain / "lib/clang" / resource.name
    clang_link.parent.mkdir(parents=True, exist_ok=True)
    if not clang_link.exists():
        clang_link.symlink_to(resource, target_is_directory=True)
    bin_dir = work / "bin"
    bin_dir.mkdir(exist_ok=True)
    for name in ("clang", "clang++", "ld.lld", "llvm-ar", "llvm-ranlib", "llvm-strip", "llvm-nm"):
        src = shutil.which(name)
        if not src:
            raise SystemExit(f"missing Termux host tool on PATH: {name}")
        dst = bin_dir / name
        if dst.is_symlink() and dst.resolve() != pathlib.Path(src).resolve():
            dst.unlink()
        if name in ("clang", "clang++"):
            dst.write_text(f"#!{shutil.which('sh')}\nexec {shlex.quote(os.path.abspath(src))} \"$@\"\n")
            dst.chmod(0o755)
        elif not dst.exists():
            dst.symlink_to(src)
    env = os.environ.copy()
    env["PATH"] = str(bin_dir) + os.pathsep + env.get("PATH", "")
    libpaths = [toolchain / "lib/clang/17/lib/linux/aarch64", sysroot / "usr/lib/aarch64-linux-android"]
    env["LIBRARY_PATH"] = os.pathsep.join(map(str, libpaths)) + os.pathsep + env.get("LIBRARY_PATH", "")
    wrapper = work / "android.toolchain.cmake"
    wrapper.write_text(f'set(ANDROID_HOST_TAG {host})\nset(ANDROID_NDK "{overlay}")\ninclude("{overlay}/build/cmake/android.toolchain.cmake")\n')
    env["ANDROID_NDK_ROOT"] = str(overlay)
    env["ANDROID_NDK_HOME"] = str(overlay)
    sdl = root / plan["sdl"]
    sdl_build = work / "sdl-build"
    cmake_cmd = ["cmake", "-S", str(sdl), "-B", str(sdl_build), "-G", "Ninja",
        f"-DCMAKE_TOOLCHAIN_FILE={wrapper}", "-DANDROID_ABI=arm64-v8a", "-DANDROID_PLATFORM=android-24",
        f"-DANDROID_NDK={overlay}",
        "-DANDROID_STL=c++_shared", "-DSDL_HIDAPI=ON", "-DSDL_SHARED=ON", "-DSDL_STATIC=OFF",
        "-DSDL_TEST=OFF", "-DCMAKE_POLICY_VERSION_MINIMUM=3.5", "-DCMAKE_BUILD_TYPE=Release"]
    if shutil.which("ccache"):
        cmake_cmd.append("-DANDROID_CCACHE=ccache")
    subprocess.run(cmake_cmd, env=env, check=True)
    subprocess.run(["cmake", "--build", str(sdl_build), "--parallel", "2"], env=env, check=True)
    sdl_lib = sdl_build / "libSDL2.so"
    subprocess.run(["patchelf", "--set-soname", "libSDL2.so", str(sdl_lib)], check=True)
    subprocess.run(["patchelf", "--remove-rpath", str(sdl_lib)], check=True)
    gfx = root / plan["gfx"]
    gfx_build = work / "gfx-build"
    gfx_build.mkdir(exist_ok=True)
    cc = str(bin_dir / "clang")
    ar = shutil.which("llvm-ar")
    gfx_objs = []
    for src in ("SDL2_gfxPrimitives.c", "SDL2_imageFilter.c", "SDL2_rotozoom.c", "SDL2_framerate.c"):
        obj = gfx_build / (src + ".o")
        command = [cc, "--target=aarch64-linux-android24", f"--sysroot={sysroot}", "-fPIC", "-O2",
            f"-I{sdl / 'include'}", f"-I{sdl_build / 'include-config-release/SDL2'}", f"-I{gfx}",
            "-c", str(gfx / src), "-o", str(obj)]
        if shutil.which("ccache"):
            command.insert(0, "ccache")
        subprocess.run(command, env=env, check=True)
        gfx_objs.append(str(obj))
    gfx_lib = gfx_build / "libSDL2_gfx.a"
    subprocess.run([ar, "rcs", str(gfx_lib), *gfx_objs], check=True)
    target = plan["target"]
    objects = []
    generated = work / "generated"
    generated.mkdir(exist_ok=True)
    for name, content in plan.get("generated_headers", {}).items():
        header = (generated / name).resolve()
        if generated.resolve() not in header.parents:
            raise SystemExit(f"generated header escapes the build directory: {name}")
        header.parent.mkdir(parents=True, exist_ok=True)
        header.write_text(content)
    compat = generated / "fca_compat.h"
    compat.write_text("#include <limits.h>\n#undef PASS_MAX\n")
    cxx = str(bin_dir / "clang++")
    cxx_suffixes = {".cc", ".cpp", ".cxx"}
    uses_cxx = any(pathlib.Path(rel).suffix.lower() in cxx_suffixes for rel in target["sources"])
    include_dirs = [root / "project" / p for p in target["include_dirs"]]
    include_dirs += [generated, sdl / "include", sdl_build / "include-config-release/SDL2", gfx]
    for i, rel in enumerate(target["sources"]):
        obj = work / f"game-{i}.o"
        is_cxx = pathlib.Path(rel).suffix.lower() in cxx_suffixes
        cmd = [cxx if is_cxx else cc, "--target=aarch64-linux-android24", f"--sysroot={sysroot}",
               "-std=c++17" if is_cxx else "-std=c17", "-fPIC", "-O2", "-Wall", "-Wextra", "-include", str(compat)]
        cmd += [f"-I{x}" for x in include_dirs] + ["-c", str(root / "project" / rel), "-o", str(obj)]
        if shutil.which("ccache"):
            cmd.insert(0, "ccache")
        subprocess.run(cmd, env=env, check=True)
        objects.append(str(obj))
    mainlib = work / "libmain.so"
    unwinders = sorted((toolchain).glob("lib/clang/*/lib/linux/aarch64/libunwind.a")) if uses_cxx else []
    if uses_cxx and not unwinders:
        raise SystemExit(f"missing libunwind.a in the NDK toolchain: {toolchain}")
    subprocess.run([cxx if uses_cxx else cc, "--target=aarch64-linux-android24", f"--sysroot={sysroot}", "--unwindlib=none",
        *(["-nostdlib++"] if uses_cxx else []), "-shared", "-fPIC",
        *objects, str(gfx_lib), *map(str, unwinders[-1:]), f"-L{sdl_lib.parent}", "-lSDL2",
        *(["-lc++_shared"] if uses_cxx else []), "-landroid", "-llog", "-lGLESv1_CM", "-lGLESv2",
        "-lOpenSLES", "-lEGL", "-ldl", "-lm", "-Wl,--no-undefined", "-Wl,-soname,libmain.so", "-o", str(mainlib)], env=env, check=True)
    subprocess.run(["patchelf", "--remove-rpath", str(mainlib)], check=True)
    def tool(name):
        candidate = args.build_tools / name if args.build_tools else None
        if candidate and candidate.is_file():
            return str(candidate)
        found = shutil.which(name)
        if not found:
            raise SystemExit(f"missing tool {name}: put it on PATH or pass --build-tools")
        return found
    java_src = sdl / "android-project/app/src/main/java/org/libsdl/app"
    java_files = sorted(java_src.glob("*.java"))
    classes = work / "classes"
    classes.mkdir(exist_ok=True)
    subprocess.run(["javac", "--release", "8", "-classpath", str(args.android_jar), "-d", str(classes),
        *map(str, java_files), str(root / "FcaSDLActivity.java")], check=True)
    dex = work / "dex"
    dex.mkdir(exist_ok=True)
    subprocess.run(["d8", "--min-api", "24", "--lib", str(args.android_jar), "--output", str(dex),
        *map(str, classes.rglob("*.class"))], check=True)
    unsigned = work / "unsigned.apk"
    subprocess.run([tool("aapt2"), "link", "-o", str(unsigned), "--manifest", str(root / "AndroidManifest.xml"),
        "--min-sdk-version", "24", "--target-sdk-version", "35", "--version-code", "1", "--version-name", "1.0",
        "-I", str(args.android_jar)], check=True)
    stage = work / "stage"
    if stage.exists():
        shutil.rmtree(stage)
    stage.mkdir()
    with zipfile.ZipFile(unsigned) as z:
        z.extractall(stage)
    libdir = stage / "lib/arm64-v8a"
    libdir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(sdl_lib, libdir / "libSDL2.so")
    shutil.copy2(mainlib, libdir / "libmain.so")
    shutil.copy2(sysroot / "usr/lib/aarch64-linux-android/libc++_shared.so", libdir / "libc++_shared.so")
    shutil.copy2(dex / "classes.dex", stage / "classes.dex")
    unsigned_full = work / "unsigned-full.apk"
    with zipfile.ZipFile(unsigned_full, "w", compression=zipfile.ZIP_STORED) as z:
        for item in sorted(stage.rglob("*")):
            if item.is_file():
                z.write(item, item.relative_to(stage).as_posix())
    aligned = work / "aligned.apk"
    subprocess.run([tool("zipalign"), "-f", "-p", "4", str(unsigned_full), str(aligned)], check=True)
    key = work / "debug.keystore"
    if not key.exists():
        subprocess.run(["keytool", "-genkeypair", "-keystore", str(key), "-storepass", "android", "-keypass", "android",
            "-alias", "androiddebugkey", "-keyalg", "RSA", "-keysize", "2048", "-validity", "10000",
            "-dname", "CN=Android Debug,O=Android,C=US"], check=True)
    apk = out / f"{target['name']}-arm64-v8a.apk"
    subprocess.run([tool("apksigner"), "sign", "--ks", str(key), "--ks-pass", "pass:android", "--key-pass", "pass:android",
        "--out", str(apk), str(aligned)], check=True)
    subprocess.run([tool("apksigner"), "verify", "--verbose", str(apk)], check=True)
    print(apk)


if __name__ == "__main__":
    main()
