from __future__ import annotations

import io
import _codecs
import json
import os
import pickle
import posixpath
import re
import shlex
import shutil
import subprocess
import tarfile
import tempfile
import zlib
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


VERSION_PATTERN = re.compile(rb"(\d+\.\d+\.\d+(?:\.\d+)?)")


def home_dir() -> Path:
    return Path(os.environ.get("FCA_RENPY_HOME", Path.home() / ".fca" / "renpy"))


def short_version(version: str | None) -> str | None:
    match = re.match(r"(\d+\.\d+\.\d+)", version or "")
    return match.group(1) if match else None


def _version(source: Path) -> str | None:
    for name in ("vc_version.py", "vc_version.pyc", "vc_version.pyo"):
        path = source / "renpy" / name
        if path.is_file():
            data = path.read_bytes()
            found = re.search(rb"version\s*=\s*'" + VERSION_PATTERN.pattern + rb"'", data) or VERSION_PATTERN.search(data)
            if found:
                return found.group(1).decode()
    init = source / "renpy" / "__init__.py"
    if init.is_file():
        match = re.search(r"version_tuple\s*=\s*(?:VersionTuple)?\((\d+),\s*(\d+),\s*(\d+)", init.read_text(errors="ignore"))
        if match:
            return ".".join(match.groups())
    return None


def sdk_version(sdk: Path) -> str | None:
    found = _version(Path(sdk))
    if found:
        return found
    match = re.search(r"renpy-(\d+\.\d+\.\d+)", Path(sdk).resolve().name)
    return match.group(1) if match else None


def template_version(template: Path) -> str | None:
    with zipfile.ZipFile(template) as archive:
        if "assets/private.mp3" not in archive.namelist():
            return None
        with tarfile.open(fileobj=io.BytesIO(archive.read("assets/private.mp3")), mode="r:gz") as bundle:
            for member in bundle:
                if member.name.endswith(("renpy/vc_version.pyc", "renpy/vc_version.pyo")):
                    found = VERSION_PATTERN.search(bundle.extractfile(member).read())
                    return found.group(1).decode() if found else None
    return None


def register_template(template: Path, home: Path | None = None) -> tuple[str, Path]:
    version = template_version(template)
    if version is None:
        raise ValueError(f"{template} is not an APK of a Ren'Py game (engine version not found)")
    target = (home or home_dir()) / "templates" / f"{version}.apk"
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(template, target)
    return version, target


def list_templates(home: Path | None = None) -> list[str]:
    return sorted(path.stem for path in ((home or home_dir()) / "templates").glob("*.apk"))


def find_template(version: str, home: Path | None = None) -> Path | None:
    wanted = short_version(version)
    for path in sorted(((home or home_dir()) / "templates").glob("*.apk")):
        if short_version(path.stem) == wanted:
            return path
    return None


def find_sdk(version: str, roots: list[Path] | None = None) -> Path | None:
    wanted = short_version(version)
    folders = list(roots or [])
    if os.environ.get("FCA_RENPY_SDK_ROOT"):
        folders.append(Path(os.environ["FCA_RENPY_SDK_ROOT"]))
    folders.append(home_dir() / "sdk")
    for folder in folders:
        for path in sorted(Path(folder).glob("renpy-*")) if Path(folder).is_dir() else []:
            if path.is_dir() and (path / "renpy.py").is_file() and short_version(sdk_version(path)) == wanted:
                return path
    return None


def resolve(source: Path, template: Path | None, sdk: Path | None, version: str | None,
            sdk_roots: list[Path] | None = None, home: Path | None = None) -> tuple[Path, Path, str]:
    found = detect(source)
    if found is None:
        raise ValueError(f"{source} is not a Ren'Py project")
    version = version or found["version"]
    if version is None and sdk is not None:
        version = sdk_version(sdk)
    if version is None and template is not None:
        version = template_version(template)
    if version is None:
        raise ValueError("could not tell the Ren'Py version of the game: pass --engine-version, --sdk or --template")
    sdk = Path(sdk) if sdk else find_sdk(version, sdk_roots)
    if sdk is None:
        raise ValueError(f"no Ren'Py SDK for {short_version(version)}: pass --sdk or put it in {home_dir() / 'sdk'}")
    template = Path(template) if template else find_template(version, home)
    if template is None:
        have = ", ".join(list_templates(home)) or "none"
        raise ValueError(f"no template APK for Ren'Py {short_version(version)} (available: {have}); add one with 'fca renpy-template add APK'")
    sdk_short, template_short = short_version(sdk_version(sdk)), short_version(template_version(template))
    if sdk_short != template_short or short_version(version) != sdk_short:
        raise ValueError(f"version mismatch: game {short_version(version)}, SDK {sdk_short}, template {template_short}; they must be the same")
    return template, sdk, short_version(version)


def asset_name(relative: Path) -> str:
    return GAME_PREFIX + "/".join("x-" + part for part in relative.parts)


def _game_files(game: Path):
    for path in sorted(game.rglob("*")):
        if path.is_file() and not path.is_symlink() and path.suffix.lower() not in SOURCE_SUFFIXES:
            yield path, asset_name(path.relative_to(game))


def _clean(game: Path) -> None:
    for name in STALE_DIRECTORIES:
        shutil.rmtree(game / name, ignore_errors=True)
    for compiled in list(game.rglob("*.rpyc")) + list(game.rglob("*.rpymc")):
        source = compiled.with_suffix(compiled.suffix[:-1])
        if source.exists():
            compiled.unlink()


class _RpaUnpickler(pickle.Unpickler):
    def find_class(self, module, name):
        if module == "_codecs" and name == "encode":
            return _safe_encode
        if module == "__builtin__" and name == "bytes":
            return _empty_bytes
        raise pickle.UnpicklingError(f"unsupported RPA index global: {module}.{name}")


def _empty_bytes() -> bytes:
    return b""


def _safe_encode(value, encoding="latin1", errors="strict"):
    if encoding not in ("latin1", "latin-1") or errors != "strict":
        raise pickle.UnpicklingError("RPA index encoding is not supported")
    return _codecs.encode(value, encoding, errors)


def _rpa_name(value) -> str:
    if isinstance(value, bytes):
        value = value.decode("utf-8")
    if not isinstance(value, str):
        raise ValueError("RPA index contains a non-text filename")
    normalized = posixpath.normpath(value.replace("\\", "/"))
    while normalized.startswith("./"):
        normalized = normalized[2:]
    return normalized.lower()


def prune_rpa_archives(game: Path) -> list[str]:
    loose = {_rpa_name(path.relative_to(game).as_posix()) for path in game.rglob("*")
             if path.is_file() and path.suffix.lower() != ".rpa"}
    compiled = {name + "c" for name in loose if name.endswith((".rpy", ".rpym"))}
    processed = []
    for archive in sorted(game.rglob("*.rpa")):
        with archive.open("r+b") as stream:
            header = stream.readline(129).rstrip(b"\r\n")
            if len(header) > 128:
                raise ValueError(f"invalid RPA header in {archive}: header exceeds 128 bytes")
            if not header.startswith(b"RPA-3.0 "):
                if header.startswith(b"RPA-"):
                    raise ValueError(f"unsupported archive format in {archive}; only RPA-3.0 indexes can be pruned")
                raise ValueError(f"invalid RPA header in {archive}")
            try:
                offset = int(header.split()[1], 16)
                stream.seek(0, os.SEEK_END)
                archive_size = stream.tell()
                if offset < len(header) + 1 or offset > archive_size:
                    raise ValueError("index offset is outside the archive")
                stream.seek(offset)
                index_blob = stream.read()
                index = _RpaUnpickler(io.BytesIO(zlib.decompress(index_blob)), encoding="bytes").load()
                if not isinstance(index, dict):
                    raise ValueError("index is not a mapping")
                kept = {}
                for name, value in index.items():
                    normalized = _rpa_name(name)
                    if normalized not in loose and normalized not in compiled:
                        kept[name] = value
                if len(kept) != len(index):
                    stream.seek(offset)
                    stream.write(zlib.compress(pickle.dumps(kept, protocol=2)))
                    stream.truncate()
                processed.append(archive.relative_to(game).as_posix())
            except (ValueError, UnicodeError, zlib.error, pickle.UnpicklingError, EOFError,
                    AttributeError, IndexError, TypeError, OverflowError) as error:
                raise ValueError(f"cannot safely process {archive}: {error}") from error
    return processed


def compile_game(project: Path, sdk: Path, runner=subprocess.run) -> None:
    python = next((f"./lib/{name}/python" for name in ("py3-linux-aarch64", "py2-linux-aarch64") if (sdk / "lib" / name / "python").is_file()), "./lib/py3-linux-aarch64/python")
    command = ["grun", python, "renpy.py", str(project), "compile"]
    game = project / "game"
    if any(not path.with_suffix(path.suffix[:-1]).exists()
           for path in list(game.rglob("*.rpyc")) + list(game.rglob("*.rpymc"))):
        command.append("--keep-orphan-rpyc")
    result = runner(command, cwd=sdk, capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError("Ren'Py SDK compile failed:\n" + (result.stdout or "")[-600:] + (result.stderr or "")[-600:])
    if not any(game.rglob("*.rpyc")) and any(game.rglob("*.rpy")):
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


def provision_commands(apk: Path, package_name: str, sidecar: Path | None = None) -> str:
    apk = Path(apk)
    sidecar = Path(sidecar) if sidecar else apk.with_name(apk.stem + ".gamefiles.tar")
    app_dir = f"/data/data/{package_name}"
    files_dir = f"{app_dir}/files"
    script = (f"set -e; mkdir -p {shlex.quote(files_dir + '/game')}; "
              f"owner=$(stat -c %u:%g {shlex.quote(app_dir)}); "
              f"chown \"$owner\" {shlex.quote(files_dir)}; "
              f"tar -xf - -C {shlex.quote(files_dir)}; "
              f"chown -R \"$owner\" {shlex.quote(files_dir + '/game')}; "
              f"restorecon -R {shlex.quote(files_dir)}")
    return "\n".join((
        f"adb install -r {shlex.quote(str(apk))}",
        f"adb shell -T {shlex.quote('su -c ' + shlex.quote(script))} < {shlex.quote(str(sidecar))}",
    ))


def package(source: Path, template: Path | None, sdk: Path | None, output: Path, keystore: Path | None = None,
            name: str | None = None, runner=subprocess.run, version: str | None = None,
            sdk_roots: list[Path] | None = None, desktop_ui: bool = False) -> Path:
    template, sdk, _ = resolve(source, template, sdk, version, sdk_roots)
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    app_name = name or Path(source).resolve().name
    package_name = "org.fca.renpy." + slug(app_name)
    sidecar = output.with_name(output.stem + ".gamefiles.tar")
    with tempfile.TemporaryDirectory(prefix="fca-renpy-") as temporary, \
            tempfile.TemporaryDirectory(prefix=".fca-publish-", dir=output.parent) as publication:
        work = Path(temporary)
        staged_apk = Path(publication) / output.name
        staged_tar = Path(publication) / sidecar.name
        project = work / "project"
        shutil.copytree(Path(source) / "game", project / "game")
        _clean(project / "game")
        if desktop_ui:
            config = project / "game" / "00fca_compat.rpy"
            desktop_setting = 'python early:\n    config.variants = [v for v in config.variants if v != "small"]\n'
            current = config.read_text() if config.exists() else ""
            if desktop_setting not in current:
                with config.open("a") as stream:
                    if current and not current.endswith("\n"):
                        stream.write("\n")
                    stream.write(desktop_setting)
        game = project / "game"
        prune_rpa_archives(game)
        compile_game(project, Path(sdk), runner)
        prune_rpa_archives(game)
        all_files = dict((asset, path) for path, asset in _game_files(game))
        apk_files = {asset: path for asset, path in all_files.items() if path.suffix.lower() != ".rpa"}
        with tarfile.open(staged_tar, "w") as bundle:
            directories = sorted((path for path in game.rglob("*")
                                  if path.is_dir() and not path.is_symlink()),
                                 key=lambda path: path.relative_to(game).as_posix())
            for path in directories:
                bundle.add(path, arcname="game/" + path.relative_to(game).as_posix(), recursive=False)
            for path in all_files.values():
                bundle.add(path, arcname="game/" + path.relative_to(game).as_posix(), recursive=False)
        template = retarget(Path(template), package_name, app_name, work, runner)
        unsigned = work / "unsigned.apk"
        _write_apk(template, apk_files, unsigned)
        aligned = work / "aligned.apk"
        runner(["zipalign", "-p", "-f", "4", str(unsigned), str(aligned)], check=True)
        key = Path(keystore) if keystore else Path.home() / ".fca" / "debug.keystore"
        if not key.exists():
            key.parent.mkdir(parents=True, exist_ok=True)
            runner(["keytool", "-genkeypair", "-keystore", str(key), "-storepass", "android", "-keypass", "android",
                    "-alias", "debug", "-keyalg", "RSA", "-keysize", "2048", "-validity", "10000",
                    "-dname", "CN=FCA"], check=True, capture_output=True)
        runner(["apksigner", "sign", "--ks", str(key), "--ks-pass", "pass:android",
                "--key-pass", "pass:android", "--out", str(staged_apk), str(aligned)], check=True)
        runner(["apksigner", "verify", str(staged_apk)], check=True, capture_output=True)
        staged_tar.replace(sidecar)
        staged_apk.replace(output)
    return output
