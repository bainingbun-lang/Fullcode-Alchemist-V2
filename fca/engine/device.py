from __future__ import annotations

import io
import os
import random
import re
import shutil
import shlex
import socket
import subprocess
import threading
import time
from pathlib import Path

from fca.build.android import _KEYCODES, _button_position

SERVER = Path(os.environ.get("PREFIX", "/usr")) / "share/scrcpy/scrcpy-server"


def _su(command: str, timeout: int = 120) -> subprocess.CompletedProcess:
    return subprocess.run(["su", "-c", command], capture_output=True, timeout=timeout)


def _text(command: str) -> str:
    return _su(command).stdout.decode("utf-8", "replace")


def _surfaces() -> set[str]:
    return set(re.findall(r"^Display (\d+).*virtual", _text("dumpsys SurfaceFlinger --display-id"), re.M | re.I))


def _crashes(package: str) -> set[str]:
    report = _text(f"dumpsys activity exit-info {package}")
    return {f"{when} {reason}" for when, reason in
            re.findall(r"timestamp=(\S+ \S+) .*\n\s*process=.*?reason=\d+ \((APP CRASH[^)]*\)|ANR)\)", report)}


def unavailable() -> str | None:
    if not shutil.which("su"):
        return "no root access"
    if not SERVER.is_file() or not shutil.which("scrcpy"):
        return "scrcpy is not installed"
    if _su("id -u").stdout.strip() != b"0":
        return "root was not granted"
    return None


class VirtualDisplay:
    def __init__(self, log: Path, size: str = "960x540/160"):
        self.log, self.size = log, size
        self.scid = f"{random.randrange(1, 0x7FFFFFFF):08x}"
        self.id = self.surface = None
        self._socket = self._process = None

    def __enter__(self):
        version = subprocess.run(["scrcpy", "--version"], text=True, capture_output=True).stdout.split()[1]
        before = _surfaces()
        command = (f"CLASSPATH={SERVER} exec app_process / com.genymobile.scrcpy.Server {version} scid={self.scid} "
                   f"log_level=info tunnel_forward=true audio=false control=false raw_stream=true "
                   f"new_display={self.size} vd_system_decorations=false max_fps=5 video_bit_rate=400000 cleanup=true")
        with self.log.open("wb") as log:
            self._process = subprocess.Popen(["su", "-c", command], stdout=log, stderr=log)
        try:
            self._connect()
            deadline = time.time() + 20
            while time.time() < deadline and not self.id:
                found = re.search(r"\(id=(\d+)\)|display id=(\d+)|id=(\d+)", self.log.read_text(errors="replace"))
                self.id = next((int(g) for g in found.groups() if g), None) if found else None
                time.sleep(.25)
            new = _surfaces() - before
            if not self.id or len(new) != 1:
                raise ValueError("could not create an isolated virtual display")
            self.surface = new.pop()
        except BaseException:
            self.__exit__()
            raise
        return self

    def _connect(self) -> None:
        deadline = time.time() + 15
        while True:
            connection = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            try:
                connection.connect(f"\0scrcpy_{self.scid}")
                break
            except OSError:
                connection.close()
                if time.time() > deadline:
                    raise ValueError("the scrcpy server did not start")
                time.sleep(.1)
        self._socket = connection

        def drain():
            try:
                while connection.recv(65536):
                    pass
            except OSError:
                pass

        threading.Thread(target=drain, daemon=True).start()

    def __exit__(self, *_):
        if self._socket:
            self._socket.close()
        if self._process:
            _su(f"pkill -f '[s]cid={self.scid}'")
            try:
                self._process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                pass

    def screenshot(self, path: Path) -> bytes:
        data = _su(f"screencap -d {self.surface} -p").stdout
        if not data.startswith(b"\x89PNG"):
            raise ValueError("could not capture the virtual display")
        path.write_bytes(data)
        return data


def _frame(data: bytes):
    from PIL import Image
    return Image.open(io.BytesIO(data)).convert("RGB")


def _drawn(data: bytes, keys) -> bool:
    image = _frame(data)
    background = max(image.getcolors(1 << 24))[1]
    for key in keys:
        side, x, y = _button_position(key, set(keys))
        left = x if side == "LEFT" else image.width - x - 68
        image.paste(background, (left, image.height - y - 56, left + 68, image.height - y))
    colors = image.getcolors(1 << 24)
    total = sum(count for count, _ in colors)
    return total - max(count for count, _ in colors) > total // 500


def _differs(first: bytes, second: bytes) -> bool:
    from PIL import ImageChops
    return ImageChops.difference(_frame(first), _frame(second)).getbbox() is not None


def _foreground(package: str, display: int) -> bool:
    report = _text("dumpsys activity activities")
    for section in re.split(r"(?m)^(?=Display #)", report):
        if section.startswith(f"Display #{display} "):
            return any(f" {package}/" in line for line in section.splitlines() if "ResumedActivity" in line)
    return False


def verify_apk(apk: Path, package: str, evidence: Path, keys: list[str] = ()) -> dict:
    reason = unavailable()
    if reason:
        return {"level": None, "summary": f"not verified: {reason}"}
    if not re.fullmatch(r"org\.fca\.[A-Za-z0-9_.]+", package):
        return {"level": None, "summary": f"not verified: refusing to install {package}"}
    evidence.mkdir(parents=True, exist_ok=True)
    staged = f"/data/local/tmp/fca-verify-{package}.apk"
    if _text(f"pm path {package}").strip():
        return {"level": None, "summary": f"not verified: {package} is already installed; it was left untouched"}
    installed = _su(f"cp {shlex.quote(str(Path(apk).resolve()))} {staged} && chmod 644 {staged} && pm install -r {staged}", 180)
    _su(f"rm -f {staged}")
    if installed.returncode:
        message = (installed.stdout + installed.stderr).decode("utf-8", "replace").strip()[-300:]
        return {"level": "V0", "summary": f"V0 built; installation failed: {message}"}
    result = {"level": "V0", "package": package, "responded_to": []}
    try:
        with VirtualDisplay(evidence / "display.log") as display:
            before_exits = _crashes(package)
            activity = _text(f"cmd package resolve-activity --brief {package}").strip().splitlines()[-1]
            _su(f"am start --display {display.id} -n '{activity}'")
            time.sleep(8)
            frames = [display.screenshot(evidence / "start.png")]
            for name in ("middle", "idle"):
                time.sleep(3)
                frames.append(display.screenshot(evidence / f"{name}.png"))
            alive = bool(_text(f"pidof {package}").strip()) and _foreground(package, display.id)
            animated = any(_differs(frames[0], frame) for frame in frames[1:])
            drawn = _drawn(frames[-1], keys)
            previous = frames[-1]
            for key in keys:
                if not alive or animated or key not in _KEYCODES or key == "ESCAPE":
                    continue
                _su(f"input -d {display.id} keyevent {_KEYCODES[key][1]}")
                time.sleep(1.5)
                current = display.screenshot(evidence / f"after-{key.lower()}.png")
                time.sleep(2)
                settled = display.screenshot(evidence / f"settled-{key.lower()}.png")
                alive = _foreground(package, display.id)
                if _differs(current, settled):
                    animated = True
                elif alive and _differs(previous, current):
                    result["responded_to"].append(key)
                previous = settled
            alive = alive and bool(_text(f"pidof {package}").strip())
            crash = sorted(_crashes(package) - before_exits)
            if crash:
                dropped = _text("dumpsys dropbox --print data_app_native_crash data_app_crash")
                blocks = [b for b in dropped.split("=" * 40) if f"Process: {package}" in b]
                (evidence / "crash.log").write_text("\n".join(crash) + "\n" + (blocks[-1] if blocks else ""))
            memory = re.search(r"TOTAL PSS:\s+(\d+)|TOTAL:\s+(\d+)", _text(f"dumpsys meminfo {package}"))
            result["memory_pss_kb"] = int(next(g for g in memory.groups() if g)) if memory else None
    except (ValueError, subprocess.TimeoutExpired) as error:
        result["summary"] = f"V0 built; verification incomplete: {error}"
        return result
    finally:
        _su(f"am force-stop {package}")
        _su(f"pm uninstall {package}")
    if not alive or crash:
        result["summary"] = "V0 built; the app left the screen or crashed after launch"
        return result
    result["level"], parts = "V1", ["V1 launched and stayed alive"]
    if not drawn:
        parts.append("V2 failed: nothing is drawn besides the touch buttons")
    elif result["responded_to"]:
        result["level"] = "V2"
        parts.append("V2 draws and the screen changes with " + ", ".join(result["responded_to"])
                     + (" (it later animated by itself; the other keys were not tried)" if animated else ""))
    else:
        cause = "the screen animates by itself" if animated else "no key changed the screen"
        parts.append(f"V2 inconclusive: draws, but {cause}")
    result["summary"] = "; ".join(parts)
    return result
