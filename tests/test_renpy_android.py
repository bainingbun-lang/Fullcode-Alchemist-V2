import io
import pickle
import zlib
import shutil
import tarfile
import zipfile
from pathlib import Path

from fca.engines import renpy


def fixture(root):
    source = root / "game-source"
    game = source / "game"
    (game / "nested").mkdir(parents=True)
    (source / "renpy").mkdir()
    (source / "renpy" / "vc_version.py").write_text("version = '7.8.5.1'\n")
    (game / "story.rpy").write_text("label start: return\n")
    (game / "story.rpyc").write_bytes(b"stale")
    (game / "nested" / "DATA.BIN").write_bytes(b"loose")
    key_value = 0xA5
    index = {b"story.rpyc": [(4 ^ key_value, 7 ^ key_value, b"")],
             b"packed.bin": [(8 ^ key_value, 4 ^ key_value, b"")]}
    encoded = pickle.dumps(index, protocol=2)
    payload = b"PAYLOAD!!"
    offset = len(f"RPA-3.0 {0:016x} {key_value:08x}\n".encode()) + len(payload)
    header = f"RPA-3.0 {offset:016x} {key_value:08x}\n".encode()
    (game / "archive.rpa").write_bytes(header + payload + zlib.compress(encoded))
    sdk = root / "renpy-sdk"
    (sdk / "lib" / "py2-linux-aarch64").mkdir(parents=True)
    (sdk / "lib" / "py2-linux-aarch64" / "python").touch()
    (sdk / "renpy").mkdir()
    (sdk / "renpy.py").touch()
    (sdk / "renpy" / "vc_version.py").write_text("version = '7.8.5.1'\n")
    payload = io.BytesIO()
    with tarfile.open(fileobj=payload, mode="w:gz") as archive:
        data = b"version = '7.8.5.1'"
        info = tarfile.TarInfo("renpy/vc_version.pyo")
        info.size = len(data)
        archive.addfile(info, io.BytesIO(data))
    template = root / "base.apk"
    with zipfile.ZipFile(template, "w") as archive:
        archive.writestr("assets/private.mp3", payload.getvalue())
        archive.writestr("assets/x-game/old", b"old")
        archive.writestr("META-INF/CERT.RSA", b"signature")
    return source, sdk, template


def runner_factory():
    calls = []
    compiled_compat = []

    def runner(command, **kwargs):
        calls.append(command)
        if command[0] == "grun":
            project = Path(command[3])
            assert not (project / "game" / "story.rpyc").exists()
            (project / "game" / "story.rpyc").write_bytes(b"compiled")
            compat = project / "game" / "00fca_compat.rpy"
            compiled_compat.append(compat.read_text() if compat.exists() else "")
            if compat.exists():
                compat.with_suffix(".rpyc").write_bytes(b"desktop compiled")
        elif command[:2] == ["apktool", "d"]:
            tree = Path(command[command.index("-o") + 1])
            (tree / "assets").mkdir(parents=True)
            (tree / "res" / "values").mkdir(parents=True)
            (tree / "AndroidManifest.xml").write_text('<manifest package="old.app"/>')
            (tree / "assets" / "x-android.json").write_text('{"name":"Old"}')
            (tree / "res" / "values" / "strings.xml").write_text('<resources><string name="app_name">Old</string></resources>')
        elif command[:2] == ["apktool", "b"]:
            with zipfile.ZipFile(command[command.index("-o") + 1], "w") as archive:
                archive.writestr("classes.dex", b"dex")
        elif command[0] == "zipalign":
            shutil.copyfile(command[-2], command[-1])
        elif command[:2] == ["apksigner", "sign"]:
            shutil.copyfile(command[-1], command[command.index("--out") + 1])
        class Result:
            stdout = ""
            stderr = ""
            returncode = 0
        return Result()

    return runner, calls, compiled_compat


def test_desktop_ui_exports_safe_relative_gamefiles_without_touching_source(tmp_path):
    source, sdk, template = fixture(tmp_path)
    original = (source / "game" / "story.rpyc").read_bytes()
    original_rpa = (source / "game" / "archive.rpa").read_bytes()
    key = tmp_path / "test.keystore"
    key.touch()
    runner, calls, configs = runner_factory()
    apk = renpy.package(source, template, sdk, tmp_path / "out" / "play.apk", key,
                        runner=runner, desktop_ui=True)
    sidecar = apk.with_name("play.gamefiles.tar")
    assert sidecar.is_file()
    with tarfile.open(sidecar) as archive:
        names = set(archive.getnames())
        assert {"game/nested/DATA.BIN", "game/archive.rpa", "game/story.rpyc", "game/00fca_compat.rpyc"} <= names
        assert not any(name.endswith(".rpy") for name in names)
        assert all(not Path(name).is_absolute() and ".." not in Path(name).parts for name in names)
        rpa = archive.extractfile("game/archive.rpa").read()
        offset = int(rpa.split(b"\n", 1)[0].split()[1], 16)
        assert rpa[:offset].endswith(b"PAYLOAD!!")
        assert pickle.loads(zlib.decompress(rpa[offset:]), encoding="bytes") == {b"packed.bin": [(8 ^ 0xA5, 4 ^ 0xA5, b"")]}
    with zipfile.ZipFile(apk) as archive:
        names = archive.namelist()
        assert not any(name.lower().endswith(".rpa") for name in names)
        assert not any(name.endswith("old") for name in names)
        assert not any(name.startswith("META-INF/") and name.endswith(".RSA") for name in names)
    compile_call = next(call for call in calls if call[0] == "grun")
    assert compile_call[1] == "./lib/py2-linux-aarch64/python"
    assert (source / "game" / "story.rpyc").read_bytes() == original
    assert (source / "game" / "archive.rpa").read_bytes() == original_rpa
    assert configs[0] == 'python early:\n    config.variants = [v for v in config.variants if v != "small"]\n'


def test_default_package_does_not_enable_desktop_ui(tmp_path):
    source, sdk, template = fixture(tmp_path)
    key = tmp_path / "test.keystore"
    key.touch()
    runner, _, configs = runner_factory()
    renpy.package(source, template, sdk, tmp_path / "default.apk", key, runner=runner)
    assert not configs[0]
    assert (tmp_path / "default.gamefiles.tar").is_file()


def test_rpa_pruning_keeps_payload_and_uses_protocol_two_index(tmp_path):
    game = tmp_path / "game"
    game.mkdir()
    (game / "Loose.DAT").write_bytes(b"loose")
    entries = {b"Loose.DAT": [(0 ^ 0xA5, 5 ^ 0xA5, b"prefix")], b"packed.bin": [(5 ^ 0xA5, 4 ^ 0xA5, b"prefix")]}
    index = pickle.dumps(entries, protocol=2)
    payload = b"PAYLOAD!!"
    key_value = 0xA5
    header = f"RPA-3.0 0000000000000000 {key_value:08x}\n".encode()
    offset = len(header) + len(payload)
    archive_data = f"RPA-3.0 {offset:016x} {key_value:08x}\n".encode() + payload + zlib.compress(index)
    (game / "archive.rpa").write_bytes(archive_data)
    assert renpy.prune_rpa_archives(game) == ["archive.rpa"]
    result = (game / "archive.rpa").read_bytes()
    result_offset = int(result.split(b"\n", 1)[0].split()[1], 16)
    assert result[:result_offset].endswith(b"PAYLOAD!!")
    assert result[result_offset:2 + result_offset].startswith(b"\x78")
    reduced = zlib.decompress(result[result_offset:])
    assert reduced.startswith(b"\x80\x02")
    assert pickle.loads(reduced, encoding="bytes") == {b"packed.bin": [(5 ^ 0xA5, 4 ^ 0xA5, b"prefix")]}


def test_renpy_cli_defaults_desktop_ui_off_and_accepts_flag(tmp_path, monkeypatch, capsys):
    import fca.cli.main as cli

    received = []
    monkeypatch.setattr(cli.renpy, "package", lambda *args, **kwargs: received.append(kwargs) or Path(args[3]))
    args = ["renpy", "source", "--template", "template.apk", "--sdk", "sdk", "--output", str(tmp_path / "game.apk")]
    cli.main(args)
    cli.main(args + ["--desktop-ui"])
    assert [call["desktop_ui"] for call in received] == [False, True]
    output = capsys.readouterr().out
    assert "adb shell -T" in output and "files/game" in output
    assert "game.gamefiles.tar" in output
