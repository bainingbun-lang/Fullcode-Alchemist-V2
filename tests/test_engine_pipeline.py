import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image

from fca.engine import astscan, device
from fca.engine.pipeline import _patch, port, replay
from fca.engine.toolchain import load_toolchain, parse_diagnostics, parse_link

FIXTURE = Path(__file__).parent / "fixtures/engine/atrapa"


def _toolchain():
    try:
        return load_toolchain()
    except ValueError:
        return None


class EngineDiagnosticTests(unittest.TestCase):
    def test_seh_and_msvc_library_messages(self):
        gaps = parse_diagnostics("a.cpp:3:5: error: use of undeclared identifier '__try'\n", Path("."))
        self.assertEqual([(g.kind, g.key) for g in gaps], [("seh", "__try")])
        log = "ld.lld: error: a.o: unable to find library from dependent library specifier: winmm.lib\n"
        self.assertEqual([(g.kind, g.key) for g in parse_link(log)], [("missing_library", "winmm.lib")])

    def test_patch_keeps_form_feeds_inside_their_line(self):
        with tempfile.TemporaryDirectory() as directory:
            before, after = Path(directory) / "a", Path(directory) / "b"
            for folder, text in ((before, b"one\x0ctwo\nx\n"), (after, b"one\x0ctwo\ny\n")):
                folder.mkdir()
                (folder / "f.c").write_bytes(text)
            self.assertIn(" one\x0ctwo\n-x\n+y\n", _patch(before, after))

    def test_touch_buttons_alone_are_not_a_drawn_screen(self):
        image = Image.new("RGB", (960, 540))
        image.paste((90, 90, 90), (20, 464, 88, 520))
        data = io.BytesIO()
        image.save(data, "PNG")
        self.assertFalse(device._drawn(data.getvalue(), ["LEFT"]))
        self.assertTrue(device._drawn(data.getvalue(), []))

    def test_no_root_is_reported_as_not_verified(self):
        with mock.patch.object(device.shutil, "which", return_value=None):
            result = device.verify_apk(Path("x.apk"), "org.fca.game.x", Path("unused"))
        self.assertTrue(result["summary"].startswith("not verified"))


@unittest.skipUnless(_toolchain(), "Android build inputs are not available")
class EnginePortTests(unittest.TestCase):
    def test_only_crt_and_windows_path_arguments_are_rewritten(self):
        toolchain = load_toolchain()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "a.cpp").write_text(
                '#include <cstdio>\n'
                'struct Names { void remove(const char *); };\n'
                'void rename(int, const char *);\n'
                'void use(Names &names) {\n'
                '    names.remove("DOMAIN\\\\user");\n'
                '    rename(1, "a\\\\b");\n'
                '    remove("data\\\\old.txt");\n'
                '}\n')
            base = ["--target=aarch64-linux-android24", f"--sysroot={toolchain.sysroot}"]
            found = astscan.scan(astscan.build_scanner(), root, root / "a.cpp", (), (), base)
            self.assertEqual([item["old"] for item in found], ['"data\\\\old.txt"'])

    def test_port_then_replay_without_search(self):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            source = work / "atrapa"
            shutil.copytree(FIXTURE, source)
            report = port(source, work / "out")
            self.assertTrue(report["solved"], report["unsolved"])
            self.assertLessEqual({"header-alias", "include-spelling", "seh-finally", "path-separator",
                                  "msvc-crt", "app-storage", "shim-library"},
                                 {item["rule"] for item in report["applied"]})
            again = replay(work / "out/fca.lock", source, work / "again")
            self.assertTrue(again["solved"], again["unsolved"])
            self.assertEqual((work / "out/export/changes.patch").read_bytes(),
                             (work / "again/export/changes.patch").read_bytes())
            (source / "data/level.txt").write_text("2 2\n")
            with self.assertRaisesRegex(ValueError, "data/level.txt"):
                replay(work / "out/fca.lock", source, work / "changed")
            (source / "data/level.txt").write_text("6 4\n")
            lock = json.loads((work / "out/fca.lock").read_text())
            for number, setting in enumerate((["ldflag", "-fuse-ld=/bin/false"], ["force", "../../x.h"],
                                              ["asset", "../out/fca.lock=x"], ["alias", "a.h=/etc/passwd"])):
                hostile = json.loads(json.dumps(lock))
                hostile["actions"][0]["settings"].append(setting)
                (work / "hostile.lock").write_text(json.dumps(hostile))
                with self.assertRaisesRegex(ValueError, "not allowed|outside"):
                    replay(work / "hostile.lock", source, work / f"hostile{number}")
            with self.assertRaisesRegex(ValueError, "outside the source"):
                port(source, source / "out")


if __name__ == "__main__":
    unittest.main()
