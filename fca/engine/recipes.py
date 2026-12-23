"""Libraries FCA builds from their own sources when a project asks for them."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import tarfile
import urllib.request
from pathlib import Path

_PCSC_STUB = Path(__file__).with_name("compat") / "pcsc_stub.c"

_STATIC = ("BUILD_SHARED_LIBS=OFF", "CMAKE_POLICY_VERSION_MINIMUM=3.5")
_BOOST = ("system;asio;crc;variant;variant2;optional;pool;multi_index;intrusive;multiprecision;logic;date_time;"
          "beast;circular_buffer;container_hash;dynamic_bitset;parameter;scope;stacktrace;utility")


def _github(name: str, tag: str, *settings: str, commands: tuple[str, ...] = (), archive: str = "",
            url: str = "") -> dict:
    return {"url": url or f"https://github.com/{name}.git", "tag": tag, "settings": (*_STATIC, *settings),
            "commands": commands, "archive": archive}


# commands are for libraries without CMake; {cc}, {cxx} and {prefix} are filled in and they run in the sources
RECIPES = {
    "sdl3": _github("libsdl-org/SDL", "release-3.4.22", "BUILD_SHARED_LIBS=ON"),
    "sdl3_image": _github("libsdl-org/SDL_image", "release-3.4.10", "SDLIMAGE_VENDORED=OFF", "SDLIMAGE_SAMPLES=OFF", "SDLIMAGE_TESTS=OFF", "SDLIMAGE_AVIF=OFF",
                          "SDLIMAGE_JXL=OFF", "SDLIMAGE_TIF=OFF", "SDLIMAGE_WEBP=OFF"),
    "sdl3_ttf": _github("libsdl-org/SDL_ttf", "release-3.2.2", "SDLTTF_VENDORED=OFF", "SDLTTF_SAMPLES=OFF", "SDLTTF_HARFBUZZ=OFF",
                        "SDLTTF_PLUTOSVG=OFF"),
    "png": _github("pnggroup/libpng", "v1.6.59", "PNG_SHARED=OFF", "PNG_TESTS=OFF", "PNG_TOOLS=OFF"),
    "physfs": _github("icculus/physfs", "release-3.2.0", "PHYSFS_BUILD_SHARED=OFF", "PHYSFS_BUILD_TEST=OFF"),
    "fmt": _github("fmtlib/fmt", "12.2.1", "FMT_TEST=OFF"),
    "glm": _github("g-truc/glm", "1.0.3", "GLM_BUILD_TESTS=OFF"),
    "freetype": _github("freetype/freetype", "VER-2-15-0", "FT_DISABLE_HARFBUZZ=ON", "FT_DISABLE_BROTLI=ON",
                        "FT_DISABLE_BZIP2=ON"),
    "curl": _github("curl/curl", "curl-8_24_0", "CURL_ENABLE_SSL=OFF", "CURL_USE_LIBPSL=OFF", "CURL_USE_LIBSSH2=OFF",
                    "BUILD_CURL_EXE=OFF", "BUILD_TESTING=OFF", "USE_LIBIDN2=OFF", "CURL_BROTLI=OFF",
                    "CURL_ZSTD=OFF", "USE_NGHTTP2=OFF"),
    "openal": _github("kcat/openal-soft", "1.24.3", "LIBTYPE=STATIC", "ALSOFT_UTILS=OFF", "ALSOFT_EXAMPLES=OFF"),
    "ogg": _github("xiph/ogg", "v1.3.6", "BUILD_TESTING=OFF"),
    "vorbis": _github("xiph/vorbis", "v1.3.7"),
    "qrencode": _github("fukuchi/libqrencode", "v4.1.1", "WITH_TOOLS=NO"),
    "minizip": _github("zlib-ng/minizip-ng", "4.0.10", "MZ_COMPAT=ON", "MZ_FETCH_LIBS=OFF", "MZ_ZSTD=OFF",
                       "MZ_LZMA=OFF", "MZ_BZIP2=OFF", "MZ_OPENSSL=OFF"),
    "libtorrentrasterbar": _github("arvidn/libtorrent", "v2.0.16"),
    "boost": _github("boostorg/boost", "boost-1.93.0", f"BOOST_INCLUDE_LIBRARIES={_BOOST}",
                     archive="releases/download/boost-1.93.0/boost-1.93.0-cmake.tar.xz"),
    "openssl": _github("openssl/openssl", "openssl-3.5.10", commands=(
        'perl Configure linux-aarch64 --prefix="{prefix}" --libdir=lib no-shared no-tests no-apps CC="{cc}"',
        "make -j3 build_libs", "make install_dev")),
    "botan": _github("randombit/botan", "3.14.1", commands=(
        'python3 configure.py --os=android --cpu=aarch64 --cc=clang --cc-bin="{cxx}" --prefix="{prefix}"'
        " --build-targets=static --without-documentation",
        "make -j3", "make install")),
    "argon2": _github("P-H-C/phc-winner-argon2", "20190702", commands=(
        "for f in argon2 core encoding thread ref blake2/blake2b;"
        " do {cc} -O3 -fPIC -Iinclude -Isrc -c src/$f.c -o $(basename $f).o || exit 1; done",
        'mkdir -p "{prefix}/lib" "{prefix}/include" && llvm-ar rcs "{prefix}/lib/libargon2.a" *.o'
        ' && cp include/argon2.h "{prefix}/include/"')),
    "pcsc": _github("LudovicRousseau/PCSC", "2.5.5", commands=(
        "sed 's/@VERSION@/2.5.5/' src/PCSC/pcsclite.h.in > src/PCSC/pcsclite.h",
        '{cc} -fPIC -Isrc/PCSC -c "' + str(_PCSC_STUB) + '" -o stub.o',
        'mkdir -p "{prefix}/lib" "{prefix}/include/PCSC" && llvm-ar rcs "{prefix}/lib/libpcsclite.a" stub.o'
        ' && cp src/PCSC/pcsclite.h src/PCSC/winscard.h src/PCSC/wintypes.h src/PCSC/reader.h "{prefix}/include/PCSC/"')),
    "libusb": _github("libusb/libusb", "v1.0.30", commands=(
        "for f in core descriptor hotplug io strerror sync os/linux_usbfs os/linux_netlink os/events_posix"
        " os/threads_posix; do {cc} -O2 -fPIC -Iandroid -Ilibusb -c libusb/$f.c -o $(basename $f).o || exit 1; done",
        'mkdir -p "{prefix}/lib" "{prefix}/include/libusb-1.0" && llvm-ar rcs "{prefix}/lib/libusb-1.0.a" *.o'
        ' && cp libusb/libusb.h "{prefix}/include/libusb-1.0/"')),
    "keyutils": _github("", "v1.6.3", url="https://git.kernel.org/pub/scm/linux/kernel/git/dhowells/keyutils.git",
                        commands=(
        """{cc} -O2 -fPIC -DPKGVERSION='"keyutils"' -DPKGBUILD='"fca"' -c keyutils.c -o keyutils.o""",
        'mkdir -p "{prefix}/lib" "{prefix}/include" && llvm-ar rcs "{prefix}/lib/libkeyutils.a" keyutils.o'
        ' && cp keyutils.h "{prefix}/include/"')),
}
_ALIASES = {"libpng": "png", "libcurl": "curl", "vorbisfile": "vorbis", "libqrencode": "qrencode",
            "libargon2": "argon2", "minizip-ng": "minizip", "libtorrent": "libtorrentrasterbar"}
_MISSING = tuple(map(re.compile, (
    r'package configuration file provided by\s+"([\w.+-]+)"',
    r'Package "([\w.+-]+)" couldn\'t be found',
    r"Could NOT find ([\w.+-]+)",
    r"Package ([\w.+-]+)(?: >= [\d.]+)? not found",
    r"Could not find ([A-Za-z0-9]+)_(?:INCLUDE_DIR|LIBRAR)\w* using",
)))


def missing(output: str) -> list[str]:
    """Recipes for the packages a configuration says it cannot find, in the order it says so."""
    found = sorted((match.start(), match[1].lower()) for pattern in _MISSING for match in pattern.finditer(output))
    return list(dict.fromkeys(name for name in (_ALIASES.get(name, name) for _, name in found) if name in RECIPES))


def sources(name: str, root: Path) -> Path:
    recipe, target = RECIPES[name], root / "src"
    if (root / "fetched").is_file():
        return target
    shutil.rmtree(target, ignore_errors=True)
    root.mkdir(parents=True, exist_ok=True)
    if recipe["archive"]:
        archive = root / "source.tar.xz"
        urllib.request.urlretrieve(recipe["url"].removesuffix(".git") + "/" + recipe["archive"], archive)
        with tarfile.open(archive) as package:
            package.extractall(root / "unpacked", filter="data")
        next((root / "unpacked").iterdir()).rename(target)
        archive.unlink()
    else:
        clone = subprocess.run(["git", "-c", "advice.detachedHead=false", "clone", "-q", "--depth", "1",
                                "--recurse-submodules", "--shallow-submodules", "--branch", recipe["tag"],
                                recipe["url"], str(target)], capture_output=True, text=True, errors="replace")
        if clone.returncode:
            raise ValueError(f"cannot download {name}: {clone.stderr[-500:]}")
    (root / "fetched").touch()
    return target


def build(name: str, sysroot: Path, configuration) -> Path:
    recipe = RECIPES[name]
    root = Path(os.environ.get("FCA_DEPS", Path.home() / "fca-deps")) / "source-deps" / f"{name}-{recipe['tag']}"
    prefix, done = root / "prefix", root / "installed"
    if done.is_file():
        return prefix
    source = sources(name, root)
    with (root / "recipe.log").open("w") as log:
        def run(command, **options) -> None:
            if subprocess.run(command, stdout=log, stderr=subprocess.STDOUT, **options).returncode:
                raise ValueError(f"cannot build {name}: see {root / 'recipe.log'}")

        if recipe["commands"]:
            compiler = f"--target=aarch64-linux-android28 --sysroot={sysroot}"
            for command in recipe["commands"]:
                run(command.format(cc=f"clang {compiler}", cxx=f"clang++ {compiler}", prefix=prefix),
                    shell=True, cwd=source)
        else:
            (root / "build").mkdir(exist_ok=True)
            dependency = configuration(source, root / "build", sysroot,
                                       (*recipe["settings"], f"CMAKE_INSTALL_PREFIX={prefix}"))
            if not dependency.run():
                raise ValueError(f"cannot configure {name}: see {root / 'configure.log'}")
            run(["cmake", "--build", str(root / "build"), "-j", "3"])
            run(["cmake", "--install", str(root / "build")])
    done.touch()
    return prefix
