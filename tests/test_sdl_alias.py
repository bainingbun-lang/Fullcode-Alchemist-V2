import tempfile
import unittest
from pathlib import Path

from fca.build.android import _sdl_header_alias


class SdlAliasTests(unittest.TestCase):
    def folders(self, temp: str, layout: dict[str, list[str]]) -> list[Path]:
        found = []
        for name, headers in layout.items():
            folder = Path(temp) / name
            folder.mkdir()
            for header in headers:
                (folder / header).write_text(f"// {name}/{header}")
            found.append(folder)
        return found

    def test_headers_from_every_folder_appear_under_sdl2(self):
        with tempfile.TemporaryDirectory() as temp:
            sources = self.folders(temp, {"core": ["SDL.h", "SDL_video.h"], "image": ["SDL_image.h"], "config": ["SDL_config.h"]})
            target = Path(temp) / "out" / "SDL2"
            _sdl_header_alias(target, sources)
            self.assertEqual(sorted(path.name for path in target.iterdir()), ["SDL.h", "SDL_config.h", "SDL_image.h", "SDL_video.h"])
            self.assertEqual((target / "SDL_image.h").read_text(), "// image/SDL_image.h")

    def test_the_first_folder_wins_for_repeated_names(self):
        with tempfile.TemporaryDirectory() as temp:
            sources = self.folders(temp, {"a": ["SDL.h"], "b": ["SDL.h"]})
            target = Path(temp) / "SDL2"
            _sdl_header_alias(target, sources)
            self.assertEqual((target / "SDL.h").read_text(), "// a/SDL.h")

    def test_other_files_and_missing_folders_are_ignored(self):
        with tempfile.TemporaryDirectory() as temp:
            sources = self.folders(temp, {"core": ["SDL.h", "other.h", "readme.txt"]})
            target = Path(temp) / "SDL2"
            _sdl_header_alias(target, [*sources, Path(temp) / "absent"])
            self.assertEqual([path.name for path in target.iterdir()], ["SDL.h"])

    def test_running_twice_is_harmless(self):
        with tempfile.TemporaryDirectory() as temp:
            sources = self.folders(temp, {"core": ["SDL.h"]})
            target = Path(temp) / "SDL2"
            _sdl_header_alias(target, sources)
            _sdl_header_alias(target, sources)
            self.assertEqual([path.name for path in target.iterdir()], ["SDL.h"])


if __name__ == "__main__":
    unittest.main()
