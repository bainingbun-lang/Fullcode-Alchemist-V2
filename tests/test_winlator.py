import contextlib
import io
import subprocess
import tempfile
import unittest
from pathlib import Path

from fca.build import winlator
from fca.cli.main import main


class WinePathTests(unittest.TestCase):
    def test_download_folder_maps_to_the_d_drive(self):
        self.assertEqual(winlator.to_wine_path("/storage/emulated/0/Download/fca-windows/a.exe"), "D:/fca-windows/a.exe")
        self.assertEqual(winlator.to_wine_path("/storage/emulated/0/Download"), "D:/")

    def test_sdcard_aliases_are_the_same_place(self):
        self.assertEqual(winlator.to_wine_path("/sdcard/Download/a.exe"), "D:/a.exe")
        self.assertEqual(winlator.to_wine_path("/storage/self/primary/Download/a.exe"), "D:/a.exe")

    def test_the_longest_matching_drive_wins(self):
        drives = {"D": "/storage/emulated/0/Download", "E": "/storage/emulated/0/Download/juegos"}
        self.assertEqual(winlator.to_wine_path("/sdcard/Download/juegos/x.exe", drives), "E:/x.exe")
        self.assertEqual(winlator.to_wine_path("/sdcard/Download/otro/x.exe", drives), "D:/otro/x.exe")

    def test_similar_prefixes_do_not_match(self):
        with self.assertRaises(ValueError):
            winlator.to_wine_path("/storage/emulated/0/Downloads/a.exe")

    def test_paths_outside_every_drive_are_rejected(self):
        with self.assertRaises(ValueError):
            winlator.to_wine_path("/data/data/com.termux/files/home/a.exe")


class ShortcutTextTests(unittest.TestCase):
    def test_exact_desktop_file(self):
        self.assertEqual(
            winlator.shortcut_text("juego", "D:/fca-windows/juego.exe"),
            '[Desktop Entry]\nName=juego\nExec=env WINEPREFIX="/home/xuser/.wine" wine "D:/fca-windows/juego.exe"\n'
            "Type=Application\nIcon=juego\n\n[Extra Data]\n",
        )

    def test_invalid_names_and_paths_are_rejected(self):
        for name in ("a/b", "x\ny", "", 'q"q'):
            with self.subTest(name=name), self.assertRaises(ValueError):
                winlator.shortcut_text(name, "D:/a.exe")
        for path in ("D:\\a.exe", 'D:/a".exe', "D:/a\n.exe"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                winlator.shortcut_text("ok", path)


class CommandTests(unittest.TestCase):
    def test_desktop_directory_and_launch_command(self):
        self.assertTrue(winlator.desktop_directory(2).endswith("xuser-2/.wine/drive_c/users/xuser/Desktop"))
        command = winlator.launch_command(1, "/x/a.desktop")
        self.assertEqual(command[:2], ["su", "-c"])
        self.assertIn("com.winlator/com.winlator.XServerDisplayActivity", command[2])
        self.assertIn("--ei container_id 1 --es shortcut_path /x/a.desktop", command[2])
        self.assertNotIn("--display", command[2])
        self.assertIn("--display 7 ", winlator.launch_command(1, "/x/a.desktop", display=7)[2])


class InstallTests(unittest.TestCase):
    def runner(self, uid="10425", stat_code=0, copy_code=0, copy_error=""):
        calls = []

        def run(command):
            calls.append(command)
            if len(calls) == 1:
                return subprocess.CompletedProcess(command, stat_code, uid, "")
            return subprocess.CompletedProcess(command, copy_code, "", copy_error)

        return run, calls

    def test_installs_with_the_owner_of_the_desktop_folder(self):
        run, calls = self.runner()
        target = winlator.install_shortcut("juego", "[Desktop Entry]\nName=it's\n", 1, run)
        self.assertTrue(target.endswith("/Desktop/juego.desktop"))
        self.assertIn("stat -c %u", calls[0][2])
        self.assertIn("chown 10425:10425", calls[1][2])
        self.assertIn("chmod 660", calls[1][2])
        self.assertIn("it'\\''s", calls[1][2])

    def test_unknown_container_is_reported(self):
        run, _ = self.runner(uid="", stat_code=1)
        with self.assertRaises(ValueError) as caught:
            winlator.install_shortcut("juego", "x", 9, run)
        self.assertIn("container 9", str(caught.exception))

    def test_copy_errors_are_reported(self):
        run, _ = self.runner(copy_code=1, copy_error="denied")
        with self.assertRaises(ValueError) as caught:
            winlator.install_shortcut("juego", "x", 1, run)
        self.assertIn("denied", str(caught.exception))


class StageTests(unittest.TestCase):
    def test_copies_the_executable(self):
        with tempfile.TemporaryDirectory() as temp:
            exe = Path(temp) / "a.exe"
            exe.write_bytes(b"MZ")
            target = winlator.stage_executable(exe, Path(temp) / "stage")
            self.assertEqual(target.read_bytes(), b"MZ")

    def test_rejects_other_files(self):
        with tempfile.TemporaryDirectory() as temp:
            other = Path(temp) / "a.txt"
            other.write_text("x")
            with self.assertRaises(ValueError):
                winlator.stage_executable(other, Path(temp) / "stage")
            with self.assertRaises(ValueError):
                winlator.stage_executable(Path(temp) / "missing.exe", Path(temp) / "stage")


class CommandLineTests(unittest.TestCase):
    def test_prints_the_shortcut_for_a_staged_executable(self):
        with tempfile.TemporaryDirectory() as temp:
            exe = Path(temp) / "build" / "demo.exe"
            exe.parent.mkdir()
            exe.write_bytes(b"MZ")
            drive = Path(temp) / "drive"
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                code = main(["winlator", str(exe), "--drive", f"F={drive}", "--stage", str(drive / "juegos")])
        self.assertEqual(code, 0)
        self.assertIn('wine "F:/juegos/demo.exe"', output.getvalue())
        self.assertIn("Name=demo", output.getvalue())

    def test_executables_outside_a_drive_fail_cleanly(self):
        with tempfile.TemporaryDirectory() as temp:
            exe = Path(temp) / "demo.exe"
            exe.write_bytes(b"MZ")
            errors = io.StringIO()
            with contextlib.redirect_stderr(errors), contextlib.redirect_stdout(io.StringIO()):
                code = main(["winlator", str(exe)])
        self.assertNotEqual(code, 0)
        self.assertIn("not on a drive", errors.getvalue())


if __name__ == "__main__":
    unittest.main()
