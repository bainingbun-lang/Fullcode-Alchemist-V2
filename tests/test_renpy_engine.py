import tempfile
import unittest
import zipfile
from pathlib import Path

from fca.engines import renpy


def make_project(root: Path, version: str = "8.6.1") -> Path:
    game = root / "game"
    (game / "images").mkdir(parents=True)
    (game / "script.rpy").write_text("label start:\n    return\n")
    (game / "images" / "bg.png").write_bytes(b"png")
    engine = root / "renpy"
    engine.mkdir()
    major, minor, patch = version.split(".")
    (engine / "__init__.py").write_text(f"version_tuple = VersionTuple({major}, {minor}, {patch}, 1)\n")
    return root


class RenpyEngineTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        self.addCleanup(self.directory.cleanup)

    def test_detects_project_and_version(self):
        project = make_project(self.root / "p")
        self.assertEqual(renpy.detect(project), {"engine": "renpy", "version": "8.6.1"})

    def test_detects_project_without_engine_folder(self):
        project = make_project(self.root / "p")
        for path in (project / "renpy").iterdir():
            path.unlink()
        (project / "renpy").rmdir()
        self.assertEqual(renpy.detect(project), {"engine": "renpy", "version": None})

    def test_ignores_other_projects(self):
        (self.root / "other").mkdir()
        (self.root / "other" / "main.c").write_text("int main(void){return 0;}\n")
        self.assertIsNone(renpy.detect(self.root / "other"))

    def test_asset_names_prefix_each_path_part(self):
        self.assertEqual(renpy.asset_name(Path("images/bg.png")), "assets/x-game/x-images/x-bg.png")

    def test_replaces_template_game_and_drops_old_signature(self):
        template = self.root / "template.apk"
        with zipfile.ZipFile(template, "w") as archive:
            archive.writestr("classes.dex", "dex")
            archive.writestr("assets/x-game/x-old.rpyc", "old")
            archive.writestr("META-INF/CERT.RSA", "sig")
        files = self.root / "new.rpyc"
        files.write_text("new")
        output = self.root / "out.apk"
        renpy._write_apk(template, {"assets/x-game/x-script.rpyc": files}, output)
        with zipfile.ZipFile(output) as archive:
            self.assertEqual(sorted(archive.namelist()), ["assets/x-game/x-script.rpyc", "classes.dex"])

    def test_package_fails_for_non_renpy_source(self):
        with self.assertRaises(ValueError):
            renpy.package(self.root, self.root / "t.apk", self.root, self.root / "o.apk")

    def test_slug_keeps_only_letters_and_digits(self):
        self.assertEqual(renpy.slug("The Question!"), "thequestion")


if __name__ == "__main__":
    unittest.main()
