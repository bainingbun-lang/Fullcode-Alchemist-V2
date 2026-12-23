from __future__ import annotations

import io
import re
import shutil
import stat
import urllib.request
import zipfile
from pathlib import Path

NDK_URL = "https://dl.google.com/android/repository/android-ndk-r26d-linux.zip"
_PREFIX = "android-ndk-r26d/toolchains/llvm/prebuilt/linux-x86_64/sysroot/usr/lib/aarch64-linux-android/"


class RemoteFile(io.RawIOBase):
    def __init__(self, url: str):
        self.url, self.position = url, 0
        with urllib.request.urlopen(urllib.request.Request(url, method="HEAD"), timeout=60) as response:
            self.length = int(response.headers["Content-Length"])

    def readable(self) -> bool:
        return True

    def seekable(self) -> bool:
        return True

    def tell(self) -> int:
        return self.position

    def seek(self, offset: int, whence: int = 0) -> int:
        self.position = offset + (0, self.position, self.length)[whence]
        return self.position

    def readinto(self, buffer) -> int:
        end = min(self.position + len(buffer), self.length) - 1
        if end < self.position:
            return 0
        request = urllib.request.Request(self.url, headers={"Range": f"bytes={self.position}-{end}"})
        with urllib.request.urlopen(request, timeout=120) as response:
            if response.status != 206:
                raise ValueError(f"{self.url} ignored the byte range")
            data = response.read()
        buffer[:len(data)] = data
        self.position += len(data)
        return len(data)


def ensure_platform(sysroot: Path, api: int, archive=None) -> Path:
    target = Path(sysroot) / f"usr/lib/aarch64-linux-android/{api}"
    if (target / "libc.so").is_file():
        return target
    # only the stub libraries of one API level are read out of the official NDK
    archive = archive or io.BufferedReader(RemoteFile(NDK_URL), 1 << 20)
    partial = target.with_name(f"{api}.partial")
    shutil.rmtree(partial, ignore_errors=True)
    partial.mkdir(parents=True)
    with zipfile.ZipFile(archive) as package:
        prefix = f"{_PREFIX}{api}/"
        names = [name for name in package.namelist() if name.startswith(prefix) and not name.endswith("/")]
        if not names:
            raise ValueError(f"the NDK has no API level {api}")
        for name in names:
            (partial / name.removeprefix(prefix).replace("/", "_")).write_bytes(package.read(name))
    partial.rename(target)
    return target


def modern(sysroot: Path, directory: Path, archive=None) -> Path:
    """The given sysroot, or the r28 one when its libc++ is too old for current C++20 projects."""
    config = Path(sysroot) / "usr/include/c++/v1/__config"
    version = re.search(r"define _LIBCPP_VERSION (\d+)", config.read_text()) if config.is_file() else None
    if not version or int(version[1]) >= 190000:
        return Path(sysroot)
    done = directory / "complete"
    if not done.is_file():
        # headers, libraries and unwinder only: about 50 MB read out of the official NDK
        root = "android-ndk-r28c/toolchains/llvm/prebuilt/linux-x86_64/"
        wanted = re.compile(r"sysroot/usr/include/|sysroot/usr/lib/aarch64-linux-android/(28/)?[^/]+$|"
                            r"lib/clang/[^/]+/lib/linux/aarch64/(libunwind|libatomic)\.a$")
        archive = archive or io.BufferedReader(RemoteFile(NDK_URL.replace("r26d", "r28c")), 1 << 22)
        with zipfile.ZipFile(archive) as package:
            for item in sorted(package.infolist(), key=lambda item: item.header_offset):
                name = item.filename.removeprefix(root)
                path = directory / name
                if (name == item.filename or item.is_dir() or not wanted.match(name) or path.exists()
                        or path.is_symlink() or ".." in name.split("/")):
                    continue
                path.parent.mkdir(parents=True, exist_ok=True)
                if stat.S_ISLNK(item.external_attr >> 16):
                    path.symlink_to(package.read(item).decode())
                else:
                    path.write_bytes(package.read(item))
        done.touch()
    return directory / "sysroot"
