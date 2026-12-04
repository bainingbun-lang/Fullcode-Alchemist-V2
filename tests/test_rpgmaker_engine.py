import tempfile
import unittest
import zipfile
from pathlib import Path

from fca.engines import rpgmaker


def make_game(root: Path, core: str = "js/rpg_core.js", nested: bool = True) -> Path:
    web = root / "www" if nested else root
    (web / "js").mkdir(parents=True)
    (web / "index.html").write_text("<html></html>")
    (web / core).write_text("//")
    return root


class RpgMakerEngineTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        self.addCleanup(self.directory.cleanup)

    def test_detects_mv_project_with_www_folder(self):
        game = make_game(self.root / "g")
        self.assertEqual(rpgmaker.detect(game)["version"], "MV")
        self.assertEqual(rpgmaker.detect(game)["web_root"], str(game / "www"))

    def test_detects_mz_project_without_www_folder(self):
        game = make_game(self.root / "g", "js/rmmz_core.js", nested=False)
        self.assertEqual(rpgmaker.detect(game)["version"], "MZ")

    def test_ignores_plain_web_page(self):
        (self.root / "site").mkdir()
        (self.root / "site" / "index.html").write_text("<html></html>")
        self.assertIsNone(rpgmaker.detect(self.root / "site"))

    def test_web_files_are_placed_under_assets_www(self):
        game = make_game(self.root / "g")
        names = [asset for _, asset in rpgmaker._web_files(game / "www")]
        self.assertIn("assets/www/index.html", names)
        self.assertIn("assets/www/js/rpg_core.js", names)

    def test_manifest_escapes_the_label(self):
        self.assertEqual(rpgmaker._escape('A&B "x"'), "A&amp;B &quot;x&quot;")

    def test_package_fails_for_other_projects(self):
        with self.assertRaises(ValueError):
            rpgmaker.package(self.root, self.root / "a.jar", self.root / "o.apk")

    def test_package_puts_game_into_the_apk_with_fake_tools(self):
        game = make_game(self.root / "g")
        jar = self.root / "android.jar"
        jar.write_text("")
        calls = []

        def runner(command, **kwargs):
            calls.append(command[0])
            if command[0] == "d8":
                out = Path(command[command.index("--output") + 1])
                (out / "classes.dex").write_text("dex")
            if command[0] == "javac":
                (Path(command[command.index("-d") + 1]) / "A.class").write_text("c")
            if command[0] == "aapt2":
                with zipfile.ZipFile(command[command.index("-o") + 1], "w") as z:
                    z.writestr("AndroidManifest.xml", "m")
            if command[0] == "zipalign":
                Path(command[-1]).write_bytes(Path(command[-2]).read_bytes())
            if command[0] == "apksigner" and command[1] == "sign":
                Path(command[command.index("--out") + 1]).write_bytes(Path(command[-1]).read_bytes())
            return None

        output = rpgmaker.package(game, jar, self.root / "o.apk", name="My Game", keystore=jar, runner=runner)
        with zipfile.ZipFile(output) as archive:
            self.assertIn("classes.dex", archive.namelist())
            self.assertIn("assets/www/index.html", archive.namelist())
        self.assertEqual(calls, ["javac", "d8", "aapt2", "zipalign", "apksigner", "apksigner"])


if __name__ == "__main__":
    unittest.main()
