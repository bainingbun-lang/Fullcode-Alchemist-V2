from __future__ import annotations

import json
import re
import shutil
import subprocess
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _run(command: list[str], *, timeout: int | None = None, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(command, text=True, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, timeout=timeout, check=False, env=env)


def _capture_and_check_activity(command: list[str], *, adb: str, serial: str,
                                log_path: Path, timeout: int, env: dict[str, str],
                                package: str, activity: str | None = None) -> tuple[int, str, int | None, bool]:
    process = None
    display_id = None
    activity_seen = False
    try:
        with log_path.open("w", encoding="utf-8") as log_file:
            process = subprocess.Popen(command, text=True, stdout=log_file,
                                       stderr=subprocess.STDOUT, env=env)
            deadline = time.monotonic() + 4
            while process.poll() is None and time.monotonic() < deadline:
                log_file.flush()
                output = log_path.read_text(encoding="utf-8", errors="replace")
                match = re.search(r"New display: [^\n]*\(id=(\d+)\)", output)
                if match:
                    display_id = int(match.group(1))
                    activities = _run([adb, "-s", serial, "shell", "dumpsys", "activity", "activities"], timeout=20)
                    activity_seen = activities.returncode == 0 and _package_on_display(
                        activities.stdout, display_id, package, activity)
                    if activity_seen:
                        break
                time.sleep(0.2)
            return_code = process.wait(timeout=timeout)
        output = log_path.read_text(encoding="utf-8", errors="replace")
        return return_code, output, display_id, activity_seen
    finally:
        if process is not None and process.poll() is None:
            process.kill()
            process.wait()


def _package_on_display(dumpsys: str, display_id: int, package: str,
                        activity: str | None = None) -> bool:
    lines = dumpsys.splitlines()
    active = False
    section: list[str] = []
    blocks: list[str] = []
    for line in lines:
        match = re.search(r"Display\s+#(\d+)", line)
        if match:
            if active:
                blocks.append("\n".join(section))
            active = int(match.group(1)) == display_id
            section = [line] if active else []
        elif active:
            section.append(line)
    if active:
        blocks.append("\n".join(section))
    if not blocks:
        blocks = [line for line in lines if re.search(rf"(?:displayId|mDisplayId)={display_id}\b", line)]
    expected = {f"{package}/{activity}"} if activity else {package}
    if activity and activity.startswith(package + "."):
        expected.add(f"{package}/.{activity.rsplit('.', 1)[-1]}")
    return any(any(token in line and ("topResumedActivity" in line or "mResumedActivity" in line)
                   for token in expected for line in block.splitlines()) for block in blocks)


def _find_apk(output: Path) -> tuple[Path, Path | None]:
    if output.is_file() and output.suffix.lower() == ".apk":
        apk = output.resolve()
    elif output.is_dir():
        candidates = sorted(output.glob("*.apk"))
        if not candidates:
            candidates = sorted(output.rglob("*.apk"))
        candidates = [p for p in candidates if "unsigned" not in p.name and ".idsig" not in p.name]
        if not candidates:
            raise ValueError(f"No se encontró un APK firmado en {output}")
        apk = candidates[-1].resolve()
    else:
        raise ValueError(f"La salida no existe o no es un APK/directorio: {output}")
    build_json = next((parent / "logs" / "build.json" for parent in (apk.parent, *apk.parents)
                       if (parent / "logs" / "build.json").is_file()), None)
    return apk, build_json


def _read_package(apk: Path, build_json: Path | None) -> tuple[str, str | None]:
    declared_package = None
    declared_activity = None
    if build_json:
        try:
            meta = json.loads(build_json.read_text(encoding="utf-8"))
            declared_package = meta.get("package")
            declared_activity = meta.get("activity")
        except (OSError, ValueError):
            pass
    aapt = shutil.which("aapt")
    if not aapt:
        if declared_package:
            return str(declared_package), declared_activity
        raise ValueError("No hay build.json con package y tampoco está disponible aapt para identificar el APK")
    result = _run([aapt, "dump", "badging", str(apk)])
    match = re.search(r"^package: name='([^']+)'", result.stdout, re.M)
    if result.returncode or not match:
        raise ValueError("No se pudo leer el nombre del paquete con aapt")
    activity = re.search(r"^launchable-activity: name='([^']+)'", result.stdout, re.M)
    if declared_package and declared_package != match.group(1):
        raise ValueError(f"El package de build.json ({declared_package}) no coincide con el APK ({match.group(1)})")
    return match.group(1), (activity.group(1) if activity else declared_activity)


def verify_android(output: Path, serial: str, *, quick: bool = False) -> dict[str, Any]:
    output = Path(output).expanduser().resolve()
    apk, build_json = _find_apk(output)
    if build_json and output.is_dir():
        try:
            recorded = json.loads(build_json.read_text(encoding="utf-8")).get("apk")
            if recorded and not Path(recorded).is_file():
                local = output / Path(recorded).name
                if local.is_file():
                    apk = local.resolve()
        except (OSError, ValueError):
            pass
    package, activity = _read_package(apk, build_json)
    report_dir = (output if output.is_dir() else apk.parent) / "reports"
    report_dir.mkdir(parents=True, exist_ok=True)
    report_path = report_dir / "verification.json"
    report: dict[str, Any] = {
        "schema_version": 1,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "apk": str(apk), "package": package, "activity": activity,
        "device": {"serial": serial}, "checks": {},
        "limitations": ["No se evalúan controles ni comportamiento del juego; no se proporcionó un perfil de evaluación."],
        "artifacts": {}, "status": "failed",
    }
    def save() -> None:
        report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    try:
        aapt = shutil.which("aapt")
        if not aapt:
            report["checks"]["manifest"] = {"status": "failed", "detail": "aapt no está disponible para validar el package del APK"}
            raise ValueError("Prerequisito ausente: instala aapt")
        report["checks"]["manifest"] = {"status": "passed", "detail": "package y actividad leídos del manifiesto y contrastados con build.json"}
        apksigner = shutil.which("apksigner")
        if not apksigner:
            report["checks"]["signature"] = {"status": "failed", "detail": "apksigner no está disponible"}
            raise ValueError("Prerequisito ausente: instala apksigner")
        signed = _run([apksigner, "verify", "--verbose", str(apk)])
        report["checks"]["signature"] = {"status": "passed" if signed.returncode == 0 else "failed", "detail": signed.stdout[-4000:]}
        if signed.returncode:
            raise ValueError("La verificación de firma del APK falló")
        adb = shutil.which("adb")
        scrcpy = shutil.which("scrcpy")
        ffmpeg = shutil.which("ffmpeg")
        if not adb or not scrcpy or not ffmpeg:
            missing = ", ".join(name for name, path in (("adb", adb), ("scrcpy", scrcpy), ("ffmpeg", ffmpeg)) if not path)
            report["checks"]["device"] = {"status": "failed", "detail": f"No disponible: {missing}"}
            raise ValueError(f"Prerequisito ausente: {missing}")
        state = _run([adb, "-s", serial, "get-state"])
        report["checks"]["device"] = {"status": "passed" if state.returncode == 0 and "device" in state.stdout else "failed", "detail": state.stdout.strip()}
        if report["checks"]["device"]["status"] != "passed":
            raise ValueError(f"Dispositivo {serial} no disponible por ADB")
        install = _run([adb, "-s", serial, "install", "-r", "--no-incremental", str(apk)], timeout=120)
        report["checks"]["install"] = {"status": "passed" if install.returncode == 0 and "Success" in install.stdout else "failed", "detail": install.stdout[-4000:]}
        if report["checks"]["install"]["status"] != "passed":
            raise ValueError("La instalación del APK falló")
        evidence_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        capture = report_dir / f"capture-{evidence_id}.mp4"
        log_path = report_dir / f"scrcpy-{evidence_id}.log"
        duration = 11 if not quick else 5
        cmd = [scrcpy, "--serial", serial, f"--new-display=800x600/160", "--no-vd-system-decorations",
               "--no-audio", "--no-window", "--no-clipboard-autosync", f"--time-limit={duration}",
               "--max-fps=12", f"--start-app=+{package}", f"--record={capture}"]
        run_env = os.environ.copy()
        run_env["SDL_VIDEODRIVER"] = "dummy"
        return_code, scrcpy_output, display_id, activity_seen = _capture_and_check_activity(
            cmd, adb=adb, serial=serial, log_path=log_path, timeout=duration + 30,
            env=run_env, package=package, activity=activity)
        capture_ok = capture.is_file() and capture.stat().st_size > 0
        frame = report_dir / f"frame-{evidence_id}.png"
        frame_result = _run([ffmpeg, "-y", "-sseof", "-0.4", "-i", str(capture), "-frames:v", "1", str(frame)], timeout=30) if capture_ok else None
        frame_ok = bool(frame_result and frame_result.returncode == 0 and frame.is_file() and frame.stat().st_size > 0)
        report["checks"]["launch_capture"] = {"status": "passed" if return_code == 0 and capture_ok and display_id is not None and activity_seen else "failed",
                                                 "detail": scrcpy_output[-4000:], "virtual_display_id": display_id,
                                                 "package_seen_in_display": activity_seen}
        report["checks"]["frame_extraction"] = {"status": "passed" if frame_ok else "failed",
                                                  "detail": frame_result.stdout[-1000:] if frame_result else "no capture file"}
        report["artifacts"] = {"capture": str(capture) if capture_ok else None,
                               "frame": str(frame) if frame_ok else None, "scrcpy_log": str(log_path)}
        if not return_code and capture_ok and frame_ok and display_id is not None and activity_seen:
            report["status"] = "passed"
        else:
            raise ValueError("No se pudo confirmar la actividad del paquete en la pantalla virtual durante la captura")
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        report["error"] = str(exc)
    save()
    return report


def read_report(output: Path) -> dict[str, Any]:
    path = Path(output).expanduser().resolve()
    if path.suffix.lower() == ".apk":
        path = path.parent / "reports" / "verification.json"
    elif path.is_dir():
        path = path / "reports" / "verification.json"
    if not path.is_file():
        raise ValueError(f"No existe un informe de verificación: {path}")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError(f"No se pudo leer el informe {path}: {exc}") from exc
