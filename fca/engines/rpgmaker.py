from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path

SHIM = Path(__file__).resolve().parents[2] / "runtime" / "engines" / "rpgmaker" / "fca-node-shim.js"
ACTIVITY = Path(__file__).resolve().parents[2] / "runtime" / "engines" / "rpgmaker" / "FcaWebActivity.java"
CORE_FILES = ("js/rpg_core.js", "js/rmmz_core.js")
STORED_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".ogg", ".m4a", ".mp3", ".mp4", ".webm"}
MANIFEST = """<?xml version="1.0" encoding="utf-8"?>
<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="{package}">
    <uses-permission android:name="android.permission.INTERNET"/>
    <application android:label="{label}" android:hardwareAccelerated="true" android:usesCleartextTraffic="true">
        <activity android:name="org.fca.rpgmaker.FcaWebActivity" android:exported="true"
            android:screenOrientation="sensorLandscape"
            android:configChanges="orientation|screenSize|keyboardHidden|smallestScreenSize|screenLayout">
            <intent-filter>
                <action android:name="android.intent.action.MAIN"/>
                <category android:name="android.intent.category.LAUNCHER"/>
            </intent-filter>
        </activity>
    </application>
</manifest>
"""


def find_web_root(source: Path) -> Path | None:
    for candidate in (Path(source) / "www", Path(source)):
        if (candidate / "index.html").is_file() and any((candidate / core).is_file() for core in CORE_FILES):
            return candidate
    return None


def detect(source: Path) -> dict | None:
    root = find_web_root(source)
    if root is None:
        return None
    return {"engine": "rpgmaker", "version": "MZ" if (root / "js/rmmz_core.js").is_file() else "MV",
            "web_root": str(root)}


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", name.lower()) or "game"


def _escape(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace('"', "&quot;")


def _web_files(root: Path):
    for path in sorted(root.rglob("*")):
        if path.is_file():
            yield path, "assets/www/" + path.relative_to(root).as_posix()


def build_manifest(root: Path) -> str:
    files = {path.relative_to(root).as_posix(): 1 for path in root.rglob("*") if path.is_file()}
    dirs = {parent: 1 for name in files for parent in (str(p) for p in Path(name).parents) if parent != "."}
    return json.dumps({"files": files, "dirs": dirs})


def inject_shim(index: str) -> str:
    tag = '<script src="fca-node-shim.js"></script>'
    return re.sub(r"<script", tag + "<script", index, count=1) if "<script" in index else index + tag


def package(source: Path, android_jar: Path, output: Path, name: str | None = None,
            keystore: Path | None = None, runner=subprocess.run) -> Path:
    root = find_web_root(source)
    if root is None:
        raise ValueError(f"{source} is not an RPG Maker MV/MZ project")
    label = name or Path(source).resolve().name
    pkg = "org.fca.rpgmaker." + slug(label)
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="fca-rpgmaker-") as temporary:
        work = Path(temporary)
        classes = work / "classes"
        classes.mkdir()
        runner(["javac", "--release", "8", "-classpath", str(android_jar), "-d", str(classes), str(ACTIVITY)],
               check=True, capture_output=True)
        dex = work / "dex"
        dex.mkdir()
        runner(["d8", "--min-api", "24", "--lib", str(android_jar), "--output", str(dex),
                *map(str, classes.rglob("*.class"))], check=True, capture_output=True)
        manifest = work / "AndroidManifest.xml"
        manifest.write_text(MANIFEST.format(package=pkg, label=_escape(label)))
        base = work / "base.apk"
        runner(["aapt2", "link", "-o", str(base), "--manifest", str(manifest), "--min-sdk-version", "24",
                "--target-sdk-version", "35", "--version-code", "1", "--version-name", "1.0",
                "-I", str(android_jar)], check=True, capture_output=True)
        unsigned = work / "unsigned.apk"
        with zipfile.ZipFile(base) as source_zip, zipfile.ZipFile(unsigned, "w") as target:
            for info in source_zip.infolist():
                target.writestr(info, source_zip.read(info.filename), compress_type=info.compress_type)
            target.write(dex / "classes.dex", "classes.dex", compress_type=zipfile.ZIP_DEFLATED)
            overrides = {"assets/www/index.html": inject_shim((root / "index.html").read_text(errors="ignore")),
                         "assets/www/fca-node-shim.js": SHIM.read_text(),
                         "assets/www/fca-manifest.json": build_manifest(root)}
            for path, asset in _web_files(root):
                if asset in overrides:
                    continue
                stored = path.suffix.lower() in STORED_SUFFIXES
                target.write(path, asset, compress_type=zipfile.ZIP_STORED if stored else zipfile.ZIP_DEFLATED)
            for asset, text in overrides.items():
                target.writestr(asset, text, compress_type=zipfile.ZIP_DEFLATED)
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
