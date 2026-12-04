import io
import tarfile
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


def make_template(path: Path, version: str) -> Path:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as bundle:
        data = f"version = '{version}'".encode()
        info = tarfile.TarInfo("renpy/vc_version.pyc")
        info.size = len(data)
        bundle.addfile(info, io.BytesIO(data))
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("assets/private.mp3", buffer.getvalue())
    return path


def make_sdk(root: Path, version: str) -> Path:
    (root / "renpy").mkdir(parents=True)
    (root / "renpy.py").write_text("")
    (root / "renpy" / "vc_version.py").write_text(f"version = '{version}'\n")
    return root


class RenpyVersionTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        self.addCleanup(self.directory.cleanup)
        self.home = self.root / "home"

    def test_short_version_drops_the_commit_number(self):
        self.assertEqual(renpy.short_version("8.6.1.26111705"), "8.6.1")
        self.assertIsNone(renpy.short_version(None))

    def test_reads_version_from_template_sdk_and_project(self):
        self.assertEqual(renpy.template_version(make_template(self.root / "t.apk", "8.6.1.26111705")), "8.6.1.26111705")
        self.assertEqual(renpy.sdk_version(make_sdk(self.root / "sdk", "8.5.3.1")), "8.5.3.1")
        game = make_project(self.root / "p", "7.4.11")
        self.assertEqual(renpy.detect(game)["version"], "7.4.11")

    def test_sdk_version_falls_back_to_the_folder_name(self):
        (self.root / "renpy-8.2.1-sdkarm").mkdir()
        self.assertEqual(renpy.sdk_version(self.root / "renpy-8.2.1-sdkarm"), "8.2.1")

    def test_registers_and_finds_templates_by_version(self):
        apk = make_template(self.root / "t.apk", "8.6.1.26111705")
        renpy.register_template(apk, self.home)
        self.assertEqual(renpy.list_templates(self.home), ["8.6.1.26111705"])
        self.assertIsNotNone(renpy.find_template("8.6.1.1", self.home))
        self.assertIsNone(renpy.find_template("8.5.3", self.home))

    def test_registering_a_non_renpy_apk_fails(self):
        plain = self.root / "plain.apk"
        with zipfile.ZipFile(plain, "w") as archive:
            archive.writestr("classes.dex", "")
        with self.assertRaises(ValueError):
            renpy.register_template(plain, self.home)

    def test_finds_sdks_by_version_in_the_given_roots(self):
        make_sdk(self.root / "sdks" / "renpy-8.6.1-sdkarm", "8.6.1.26111705")
        make_sdk(self.root / "sdks" / "renpy-8.5.3-sdkarm", "8.5.3.2")
        self.assertEqual(renpy.find_sdk("8.5.3", [self.root / "sdks"]).name, "renpy-8.5.3-sdkarm")
        self.assertIsNone(renpy.find_sdk("7.4.11", [self.root / "sdks"]))

    def test_resolve_picks_matching_sdk_and_template(self):
        game = make_project(self.root / "p", "8.6.1")
        make_sdk(self.root / "sdks" / "renpy-8.6.1-sdkarm", "8.6.1.26111705")
        renpy.register_template(make_template(self.root / "t.apk", "8.6.1.26111705"), self.home)
        template, sdk, version = renpy.resolve(game, None, None, None, [self.root / "sdks"], self.home)
        self.assertEqual((version, sdk.name), ("8.6.1", "renpy-8.6.1-sdkarm"))
        self.assertTrue(template.name.startswith("8.6.1"))

    def test_resolve_rejects_mismatched_versions(self):
        game = make_project(self.root / "p", "8.6.1")
        sdk = make_sdk(self.root / "renpy-8.5.3-sdkarm", "8.5.3.2")
        template = make_template(self.root / "t.apk", "8.6.1.26111705")
        with self.assertRaisesRegex(ValueError, "mismatch"):
            renpy.resolve(game, template, sdk, "8.6.1", None, self.home)

    def test_resolve_explains_what_is_missing(self):
        game = make_project(self.root / "p", "8.6.1")
        with self.assertRaisesRegex(ValueError, "no Ren'Py SDK"):
            renpy.resolve(game, None, None, None, [self.root / "empty"], self.home)
        make_sdk(self.root / "sdks" / "renpy-8.6.1-sdkarm", "8.6.1.1")
        with self.assertRaisesRegex(ValueError, "no template APK"):
            renpy.resolve(game, None, None, None, [self.root / "sdks"], self.home)

    def test_resolve_needs_a_version_when_none_can_be_read(self):
        game = make_project(self.root / "p")
        for path in (game / "renpy").iterdir():
            path.unlink()
        with self.assertRaisesRegex(ValueError, "engine-version"):
            renpy.resolve(game, None, None, None, None, self.home)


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
