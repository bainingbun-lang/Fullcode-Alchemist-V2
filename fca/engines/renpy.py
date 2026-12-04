from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path

SOURCE_SUFFIXES = {".rpy", ".rpym"}
STORED_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".ogg", ".opus", ".mp3", ".rpa", ".mp4", ".webm"}
SIGNATURE_SUFFIXES = {"SF", "RSA", "DSA", "EC", "MF"}
STALE_DIRECTORIES = ("cache", "saves")
GAME_PREFIX = "assets/x-game/"


def detect(source: Path) -> dict | None:
    game = Path(source) / "game"
    if not game.is_dir() or not any(game.rglob("*.rpy*")) and not any(game.rglob("*.rpa")):
        return None
    return {"engine": "renpy", "version": _version(Path(source))}


def _version(source: Path) -> str | None:
    init = source / "renpy" / "__init__.py"
    if not init.is_file():
        return None
    match = re.search(r"version_tuple\s*=\s*VersionTuple\((\d+),\s*(\d+),\s*(\d+)", init.read_text(errors="ignore"))
    return ".".join(match.groups()) if match else None


def asset_name(relative: Path) -> str:
    return GAME_PREFIX + "/".join("x-" + part for part in relative.parts)


def _game_files(game: Path):
    for path in sorted(game.rglob("*")):
        if path.is_file() and path.suffix not in SOURCE_SUFFIXES:
            yield path, asset_name(path.relative_to(game))


def _clean(game: Path) -> None:
    for name in STALE_DIRECTORIES:
        shutil.rmtree(game / name, ignore_errors=True)
    for path in list(game.rglob("*.rpyc")) + list(game.rglob("*.rpymc")):
        path.unlink()


def compile_game(project: Path, sdk: Path, runner=subprocess.run) -> None:
    command = ["grun", "./lib/py3-linux-aarch64/python", "renpy.py", str(project), "compile"]
    result = runner(command, cwd=sdk, capture_output=True, text=True)
    if not any((project / "game").rglob("*.rpyc")):
        raise RuntimeError("Ren'Py SDK compiled nothing:\n" + (result.stdout or "")[-600:] + (result.stderr or "")[-600:])


def _write_apk(template: Path, files: dict[str, Path], output: Path) -> None:
    with zipfile.ZipFile(template) as source, zipfile.ZipFile(output, "w") as target:
        for info in source.infolist():
            name = info.filename
            if name.startswith("META-INF/") and name.rsplit(".", 1)[-1] in SIGNATURE_SUFFIXES:
                continue
            if name.startswith(GAME_PREFIX):
                continue
            target.writestr(info, source.read(name), compress_type=info.compress_type)
        for name, path in files.items():
            stored = path.suffix.lower() in STORED_SUFFIXES
            target.write(path, name, compress_type=zipfile.ZIP_STORED if stored else zipfile.ZIP_DEFLATED)


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", name.lower()) or "game"


def retarget(template: Path, package_name: str, app_name: str, work: Path, runner=subprocess.run) -> Path:
    tree = work / "template"
    runner(["apktool", "d", "-s", "-f", "-o", str(tree), str(template)], check=True, capture_output=True)
    manifest = tree / "AndroidManifest.xml"
    old = re.search(r'\bpackage="([^"]+)"', manifest.read_text()).group(1)
    manifest.write_text(re.sub(rf"(?<![\w.]){re.escape(old)}(?![\w])", package_name, manifest.read_text()))
    strings = tree / "res" / "values" / "strings.xml"
    old_name = json.loads((tree / "assets" / "x-android.json").read_text())["name"]
    strings.write_text(strings.read_text().replace(f">{old_name}<", f">{app_name}<"))
    info = tree / "assets" / "x-android.json"
    data = json.loads(info.read_text())
    data.update(package=package_name, name=app_name, icon_name=app_name)
    info.write_text(json.dumps(data, indent=4))
    rebuilt = work / "template.apk"
    runner(["apktool", "b", "-o", str(rebuilt), str(tree)], check=True, capture_output=True)
    return rebuilt


def package(source: Path, template: Path, sdk: Path, output: Path, keystore: Path | None = None,
            name: str | None = None, runner=subprocess.run) -> Path:
    if detect(source) is None:
        raise ValueError(f"{source} is not a Ren'Py project")
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="fca-renpy-") as temporary:
        work = Path(temporary)
        project = work / "project"
        shutil.copytree(Path(source) / "game", project / "game")
        _clean(project / "game")
        compile_game(project, Path(sdk), runner)
        files = dict((asset, path) for path, asset in _game_files(project / "game"))
        app_name = name or Path(source).resolve().name
        template = retarget(Path(template), "org.fca.renpy." + slug(app_name), app_name, work, runner)
        unsigned = work / "unsigned.apk"
        _write_apk(template, files, unsigned)
        aligned = work / "aligned.apk"
        runner(["zipalign", "-p", "-f", "4", str(unsigned), str(aligned)], check=True)
        key = Path(keystore) if keystore else Path.home() / ".fca" / "debug.keystore"
        if not key.exists():
            key.parent.mkdir(parents=True, exist_ok=True)
            runner(["keytool", "-genkeypair", "-keystore", str(key), "-storepass", "android", "-keypass", "android",
                    "-alias", "debug", "-keyalg", "RSA", "-keysize", "2048", "-validity", "10000",
                    "-dname", "CN=FCA"], check=True, capture_output=True)
        runner(["apksigner", "sign", "--ks", str(key), "--ks-pass", "pass:android", "--ks-key-alias", "debug",
                "--key-pass", "pass:android", "--out", str(output), str(aligned)], check=True)
        runner(["apksigner", "verify", str(output)], check=True, capture_output=True)
    return output
