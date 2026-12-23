import tempfile
import unittest
from pathlib import Path

from fca.analysis.detect import analyze_project
from fca.analysis.make_project import analyze_make_project


class MakePatternTests(unittest.TestCase):
    def test_implicit_pattern_links_direct_c_sources(self):
        result = analyze_make_project(
            "%: %.c\n\t$(CC) $< -o $@\n",
            {"main.c", "src/tool.c", "readme.txt"},
        )
        self.assertEqual(
            result["targets"],
            [
                {"name": "main", "type": "executable", "sources": ["main.c"],
                 "missing_objects": [], "include_dirs": [], "defines": []},
                {"name": "src/tool", "type": "executable", "sources": ["src/tool.c"],
                 "missing_objects": [], "include_dirs": [], "defines": []},
            ],
        )

    def test_pattern_target_and_multiple_cpp_suffixes(self):
        result = analyze_make_project(
            "%.exe: %.cpp\n\tc++ -o $@ $<\n"
            "%.exe: %.cxx\n\tc++ -o $@ $<\n"
            "%.so: %.cpp\n\tc++ -shared -o $@ $<\n",
            {"game.cpp", "editor.cxx"},
        )
        self.assertEqual([target["name"] for target in result["targets"]], ["game.exe", "editor.exe"])
        self.assertEqual([target["sources"] for target in result["targets"]], [["game.cpp"], ["editor.cxx"]])

    def test_static_pattern_rule_with_substituted_target_lists(self):
        for target_expression, pattern, expected in (
            ("$(ALL_SRCS:%.cpp=%)", "%", ["src/game"]),
            ("$(ALL_SRCS:%.cpp=%.exe)", "%.exe", ["src/game.exe"]),
        ):
            makefile = (
                "ALL_SRCS := $(wildcard src/*.cpp)\n"
                f"TARGETS := {target_expression}\n"
                f"$(TARGETS): {pattern}: %.cpp\n"
                "\tc++ $< -o $@\n"
            )
            result = analyze_make_project(makefile, {"src/game.cpp", "src/readme.txt"})
            self.assertEqual([target["name"] for target in result["targets"]], expected)
            self.assertEqual(result["targets"][0]["sources"], ["src/game.cpp"])

    def test_conditional_recipe_lines_follow_the_active_branch(self):
        makefile = (
            "%.exe: %.cpp\n"
            "ifeq ($(OS),Windows_NT)\n"
            "\tc++ -c $< -o $@\n"
            "else\n"
            "\tc++ -o $@ $<\n"
            "endif\n"
        )
        linux = analyze_make_project(makefile, {"sample.cpp"})
        windows = analyze_make_project(makefile, {"sample.cpp"}, {"OS": "Windows_NT"})
        self.assertEqual([target["name"] for target in linux["targets"]], ["sample.exe"])
        self.assertEqual(linux["targets"][0]["sources"], ["sample.cpp"])
        self.assertEqual(windows["targets"], [])

    def test_unknown_uname_shell_assignment_keeps_linux_profile(self):
        result = analyze_make_project(
            "ALL_SRCS := $(wildcard *.cpp)\n"
            "EXES := $(ALL_SRCS:%.cpp=%)\n"
            "UNAME_S := $(shell unavailable-command -s)\n"
            "ifeq ($(UNAME_S),Linux)\n"
            "$(EXES): %: %.cpp\n"
            "\tc++ $< -o $@\n"
            "else\n"
            "bad.exe: bad.cpp\n\tc++ bad.cpp -o $@\n"
            "endif\n",
            {"game.cpp"},
        )
        self.assertEqual([target["name"] for target in result["targets"]], ["game"])

    def test_pattern_expansion_uses_make_functions_and_linux_default(self):
        result = analyze_make_project(
            "ifeq ($(UNAME_S),Linux)\n"
            "$(if $(findstring Linux,$(UNAME_S)),%.bin,%.exe): %.cpp\n"
            "\t$(foreach source,$<,c++ $(source) -o $@)\n"
            "endif\n",
            {"game.cpp"},
        )
        self.assertEqual([target["name"] for target in result["targets"]], ["game.bin"])

    def test_makefile_in_subdirectory_reports_project_relative_paths(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source_dir = root / "engine"
            source_dir.mkdir()
            (source_dir / "GNUmakefile").write_text("%: %.cc\n\tc++ $< -o $@\n")
            (source_dir / "runner.cc").write_text("int main() { return 0; }\n")
            (root / "rootapp.c").write_text("int main(void) { return 0; }\n")
            result = analyze_project(root)
        self.assertEqual(result["build_systems"], ["Make"])
        self.assertEqual(result["targets"][0]["name"], "runner")
        self.assertEqual(result["targets"][0]["sources"], ["engine/runner.cc"])


if __name__ == "__main__":
    unittest.main()
