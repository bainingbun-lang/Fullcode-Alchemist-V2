from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path, PurePosixPath
from typing import Callable

ACTIVITY = "com.winlator/com.winlator.XServerDisplayActivity"
DEFAULT_PREFIX = "/home/xuser/.wine"
DEFAULT_DRIVES = {"D": "/storage/emulated/0/Download"}
_ALIASES = ("/sdcard", "/storage/self/primary", "/mnt/sdcard")
_NAME = re.compile(r"[A-Za-z0-9_. -]+")


def _canonical(path: str) -> str:
    for alias in _ALIASES:
        if path == alias or path.startswith(alias + "/"):
            return "/storage/emulated/0" + path[len(alias):]
    return path


def to_wine_path(android_path: str | Path, drives: dict[str, str] | None = None) -> str:
    path = _canonical(str(android_path))
    for letter, root in sorted((drives or DEFAULT_DRIVES).items(), key=lambda item: -len(item[1])):
        base = _canonical(root).rstrip("/")
        if path == base or path.startswith(base + "/"):
            return f"{letter.upper()}:{path[len(base):] or '/'}"
    raise ValueError(f"Path is not on a drive of the container: {android_path}")


def shortcut_text(name: str, wine_path: str, prefix: str = DEFAULT_PREFIX) -> str:
    if not _NAME.fullmatch(name):
        raise ValueError(f"Invalid shortcut name: {name!r}")
    if '"' in wine_path or "\\" in wine_path or "\n" in wine_path:
        raise ValueError(f"Use forward slashes and no quotes in the Wine path: {wine_path!r}")
    return (
        "[Desktop Entry]\n"
        f"Name={name}\n"
        f'Exec=env WINEPREFIX="{prefix}" wine "{wine_path}"\n'
        "Type=Application\n"
        f"Icon={name}\n"
        "\n"
        "[Extra Data]\n"
    )


def desktop_directory(container_id: int) -> str:
    return f"/data/data/com.winlator/files/rootfs/home/xuser-{container_id}/.wine/drive_c/users/xuser/Desktop"


def launch_command(container_id: int, shortcut_path: str, display: int | None = None) -> list[str]:
    shell = f"am start {'--display %d ' % display if display is not None else ''}-n {ACTIVITY} --ei container_id {container_id} --es shortcut_path {shortcut_path}"
    return ["su", "-c", shell]


def install_shortcut(name: str, text: str, container_id: int = 1,
                     run: Callable[[list[str]], subprocess.CompletedProcess] | None = None) -> str:
    run = run or (lambda command: subprocess.run(command, text=True, capture_output=True))
    folder = desktop_directory(container_id)
    owner = run(["su", "-c", f"stat -c %u {folder}"])
    uid = owner.stdout.strip()
    if owner.returncode or not uid.isdigit():
        raise ValueError(f"Winlator container {container_id} not found (root access is required)")
    target = f"{folder}/{name}.desktop"
    staging = Path(f"/data/local/tmp/fca-{name}.desktop".replace(" ", "_"))
    escaped = text.replace("'", "'\\''")
    result = run(["su", "-c", f"printf '%s' '{escaped}' > {staging} && cp {staging} '{target}' && "
                              f"chown {uid}:{uid} '{target}' && chmod 660 '{target}'; rm -f {staging}"])
    if result.returncode:
        raise ValueError(f"Could not install the shortcut: {result.stderr.strip()}")
    return target


def stage_executable(exe: Path, destination: Path) -> Path:
    exe = Path(exe)
    if exe.suffix.lower() != ".exe" or not exe.is_file():
        raise ValueError(f"Not an existing .exe: {exe}")
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    target = destination / PurePosixPath(exe.name).name
    shutil.copy2(exe, target)
    return target
