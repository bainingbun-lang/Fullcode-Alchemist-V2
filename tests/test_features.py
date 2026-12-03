import json
import tempfile
import unittest
from pathlib import Path

from fca.analysis.detect import analyze_project
from fca.analysis.features import collect_features


class CollectFeaturesTests(unittest.TestCase):
    def test_runs_c_detectors_on_c_sources_only(self):
        files = [
            ("src/main.c", 'SDL_CreateWindow("t", 0, 0, 640, 480, SDL_WINDOW_OPENGL);\n'),
            ("notes.txt", 'SDL_CreateWindow("t", 0, 0, 640, 480, 0);\n'),
        ]
        result = collect_features(files)
        self.assertEqual(
            result["window_config"],
            {"src/main.c": {"flags": ["SDL_WINDOW_OPENGL"], "size": (640, 480), "orientation": "landscape"}},
        )
        self.assertNotIn("notes.txt", json.dumps(result))

    def test_runs_build_file_and_language_parsers(self):
        files = [
            ("Makefile", "LDLIBS = -lSDL2\ngame: main.c\n"),
            ("app/build.gradle", "plugins { id 'java' }\n"),
            ("meson.build", "project('demo', 'c')\n"),
            ("game.py", "import pygame\npygame.display.set_mode((320, 200))\n"),
            ("App.java", "import javax.swing.JFrame;\nclass App { JFrame f; }\n"),
            ("app.csproj", "<Project><PropertyGroup><OutputType>Exe</OutputType></PropertyGroup></Project>"),
            ("app.vcxproj", '<Project xmlns="http://schemas.microsoft.com/developer/msbuild/2003"><ItemGroup><ClCompile Include="a.cpp" /></ItemGroup></Project>'),
        ]
        result = collect_features(files)
        self.assertEqual(
            sorted(result), ["csproj", "gradle", "makefile", "meson", "pygame", "swing", "vcxproj"]
        )
        self.assertEqual(result["makefile"]["Makefile"]["libs"], ["-lSDL2"])
        self.assertEqual(result["pygame"]["game.py"]["display_size"], (320, 200))

    def test_omits_results_without_signal_and_skips_malformed_xml(self):
        files = [("a.c", "int add(int a, int b) { return a + b; }\n"), ("bad.csproj", "<Project>"), ("empty.py", "x = 1\n")]
        self.assertEqual(collect_features(files), {})

    def test_orders_features_and_paths(self):
        files = [("b.c", "usleep(1);"), ("a.c", "usleep(1);")]
        self.assertEqual(list(collect_features(files)["timers"]), ["a.c", "b.c"])


class AnalyzeProjectFeaturesTests(unittest.TestCase):
    def test_analyze_project_reports_features_and_stays_json_serializable(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "src").mkdir()
            (root / "src/main.c").write_text('#include <d3d11.h>\nSDL_CreateWindow("t", 0, 0, 480, 800, 0);\n')
            (root / "game.py").write_text("import pygame\n")
            result = analyze_project(root)
        self.assertEqual(result["features"]["directx"]["src/main.c"]["version"], 11)
        self.assertEqual(result["features"]["window_config"]["src/main.c"]["orientation"], "portrait")
        self.assertTrue(result["features"]["pygame"]["game.py"]["uses_pygame"])
        self.assertEqual(result["source_files"], ["src/main.c"])
        json.dumps(result)

    def test_python_files_do_not_become_source_files_or_languages(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "tool.py").write_text("print(1)\n")
            result = analyze_project(root)
        self.assertEqual(result["source_files"], [])
        self.assertEqual(result["languages"], [])
        self.assertEqual(result["features"], {})


if __name__ == "__main__":
    unittest.main()
