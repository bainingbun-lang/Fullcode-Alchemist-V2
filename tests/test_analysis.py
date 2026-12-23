import contextlib
import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from fca.analysis.detect import analyze_project
from fca.cli.main import main


CORPUS = Path(__file__).parents[1] / "logs/corpus-sources/basic-c-sdl-game"


class AnalyzeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def test_cmake_target_dependencies_and_source_input(self):
        (self.root / "src").mkdir()
        (self.root / "include").mkdir()
        (self.root / "CMakeLists.txt").write_text('''project(sample-game)
file(GLOB SRC
  "src/*.c")
add_executable(${PROJECT_NAME} ${SRC})
find_package(SDL2 REQUIRED)
target_link_libraries(${PROJECT_NAME}
  PRIVATE SDL2::SDL2 SDL2_gfx)
target_include_directories(${PROJECT_NAME} PRIVATE include)
# find_package(SDL2_image REQUIRED)
''')
        (self.root / "src/main.c").write_text('''#include <SDL.h>
// SDL2_image and SDLK_UP are only a comment
void run(void) { const char *text = "SDLK_UP"; SDL_PollEvent(0); int key = SDLK_LEFT + SDLK_RIGHT + SDLK_ESCAPE; }
''')
        result = analyze_project(self.root)
        self.assertEqual(result["languages"], ["C"])
        self.assertEqual(result["targets"], [{"name": "sample-game", "type": "executable",
                                                "sources": ["src/main.c"], "include_dirs": ["include"]}])
        self.assertEqual(result["dependencies"], ["SDL2"])
        self.assertEqual(result["link_libraries"], ["SDL2::SDL2", "SDL2_gfx"])
        self.assertEqual(result["input"], {"events": ["SDL_PollEvent"], "keys": ["ESCAPE", "LEFT", "RIGHT"]})

    @unittest.skipUnless(CORPUS.is_dir(), "falta el corpus local")
    def test_corpus_cli_returns_expected_signals(self):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(["analyze", str(CORPUS)])
        result = json.loads(out.getvalue())
        self.assertEqual(code, 0, err.getvalue())
        self.assertEqual(result["targets"][0]["name"], "basic-c-sdl-game")
        self.assertEqual(result["targets"][0]["type"], "executable")
        self.assertIn("SDL2", result["dependencies"])
        self.assertTrue(any("SDL2_gfx" in item for item in result["dependencies"]))
        self.assertEqual(result["input"]["events"], ["SDL_PollEvent"])
        self.assertEqual(result["input"]["keys"], ["ESCAPE", "LEFT", "RIGHT"])
        self.assertNotIn("SDL2_image", result["dependencies"])
        self.assertTrue(result["source_files"])
        target = result["targets"][0]
        self.assertEqual(target["sources"], ["src/game.c", "src/grid.c", "src/main.c", "src/utils.c"])
        self.assertEqual(target["include_dirs"], ["include"])
        self.assertEqual(result["dependencies"], ["SDL2", "SDL2_gfx"])
        self.assertEqual(result["link_libraries"], ["SDL2::GFX", "SDL2::Main"])

    def test_glob_cannot_escape_project_root(self):
        outside = self.root.parent / f"{self.root.name}-outside.c"
        outside.write_text("int outside(void);\n")
        try:
            (self.root / "CMakeLists.txt").write_text(f'''project(safe)
file(GLOB SRC "../{outside.name}")
add_executable(safe ${{SRC}})
''')
            result = analyze_project(self.root)
            self.assertEqual(result["targets"][0]["sources"], [])
        finally:
            outside.unlink()

    def test_zip_cli_and_module_entrypoint_shape(self):
        archive = self.root / "tiny.zip"
        with zipfile.ZipFile(archive, "w") as bundle:
            bundle.writestr("tiny/CMakeLists.txt", "project(tiny)\nadd_library(tiny src.c)\n")
            bundle.writestr("tiny/src.c", "int main(void) { return 0; }\n")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(main(["analyze", str(archive)]), 0)
        result = json.loads(out.getvalue())
        self.assertEqual(result["build_systems"], ["CMake"])
        self.assertEqual(result["targets"], [{"name": "tiny", "type": "library",
                                                "sources": ["src.c"], "include_dirs": []}])
        self.assertEqual(result["source_files"], ["src.c"])


if __name__ == "__main__":
    unittest.main()
