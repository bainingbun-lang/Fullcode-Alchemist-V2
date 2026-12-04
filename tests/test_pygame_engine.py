import tempfile
import unittest
import zipfile
from pathlib import Path

from fca.engines import detect_engine, pygame


def make_game(root: Path, files: dict[str, str]) -> Path:
    root.mkdir(parents=True)
    for name, text in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text)
    return root


class PygameEngineTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        self.addCleanup(self.directory.cleanup)

    def test_detects_a_project_that_imports_pygame(self):
        game = make_game(self.root / "g", {"main.py": "import pygame\n"})
        self.assertEqual(pygame.detect(game)["entry"], "main.py")
        self.assertEqual(detect_engine(game)["engine"], "pygame")

    def test_detects_from_import_and_ignores_comments(self):
        self.assertIsNotNone(pygame.detect(make_game(self.root / "a", {"x.py": "from pygame import Rect\n"})))
        self.assertIsNone(pygame.detect(make_game(self.root / "b", {"x.py": "# import pygame\nprint(1)\n"})))

    def test_entry_prefers_known_names_then_main_guard(self):
        named = make_game(self.root / "n", {"app.py": "import pygame\n", "other.py": "import pygame\n"})
        self.assertEqual(pygame.find_entry(named), "app.py")
        guarded = make_game(self.root / "m", {"juego.py": "import pygame\nif __name__ == '__main__':\n    pass\n"})
        self.assertEqual(pygame.find_entry(guarded), "juego.py")

    def test_entry_is_none_without_a_runnable_script(self):
        self.assertIsNone(pygame.find_entry(make_game(self.root / "l", {"lib.py": "import pygame\n"})))

    def test_library_names_end_in_so_and_keep_sdl_and_zlib_system_names(self):
        self.assertEqual(pygame.library_name("libjpeg.so.8"), "libjpeg_8.so")
        self.assertEqual(pygame.library_name("libbz2.so.1.0"), "libbz2_1_0.so")
        self.assertEqual(pygame.library_name("libfreetype.so"), "libfreetype.so")
        self.assertEqual(pygame.library_name("libSDL2-2.0.so"), "libSDL2.so")
        self.assertEqual(pygame.library_name("libz.so.1"), "libz.so")

    def test_closure_follows_needed_and_skips_system_libraries(self):
        libs = self.root / "lib"
        libs.mkdir()
        for name in ("libpython3.14.so", "libSDL2_mixer-2.0.so.0", "libSDL2_ttf-2.0.so.0", "libSDL2_image-2.0.so.0",
                     "libfreetype.so", "libpng16.so"):
            (libs / name).write_text("")
        needs = {"libfreetype.so": ["libpng16.so", "libc.so", "libz.so.1"]}

        def runner(command, **kwargs):
            deps = needs.get(Path(command[-1]).name, ["libc.so"])
            return type("R", (), {"stdout": "".join(f" 0x1 (NEEDED) Shared library: [{d}]\n" for d in deps)})()

        found = pygame.library_closure(libs, runner)
        self.assertIn("libpng16.so", found)
        self.assertNotIn("libc.so", found)
        self.assertNotIn("libz.so.1", found)

    def test_closure_fails_when_a_library_is_missing(self):
        with self.assertRaises(FileNotFoundError):
            pygame.library_closure(self.root, lambda *a, **k: None)

    def test_python_zip_holds_stdlib_site_packages_game_and_entry(self):
        runtime = self.root / "rt"
        (runtime / "python/lib").mkdir(parents=True)
        (runtime / "python/lib/os.py").write_text("")
        (runtime / "site-packages/pygame").mkdir(parents=True)
        (runtime / "site-packages/pygame/__init__.py").write_text("")
        game = make_game(self.root / "g", {"main.py": "import pygame\n"})
        target = self.root / "python.zip"
        pygame._python_zip(runtime, game, "main.py", target)
        with zipfile.ZipFile(target) as archive:
            names = set(archive.namelist())
            self.assertEqual(archive.read("entry.txt"), b"main.py")
        self.assertTrue({"lib/os.py", "site-packages/pygame/__init__.py", "game/main.py"} <= names)

    def test_package_rejects_projects_without_entry(self):
        game = make_game(self.root / "g", {"lib.py": "import pygame\n"})
        with self.assertRaises(ValueError):
            pygame.package(game, self.root, self.root, self.root, self.root, self.root, self.root, self.root / "o.apk")


if __name__ == "__main__":
    unittest.main()
