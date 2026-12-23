import tempfile
import unittest
from pathlib import Path

from fca.analysis.detect import analyze_project
from fca.analysis.make_project import analyze_make_project
from test_android_profile import attempt

MAKEFILE = (
    'CPPFLAGS = -Ishare -DNAME=\\"x\\" -DENABLE=1\n'
    "LIBS = -lm -lpng\n"
    "OBJS = main.o share/util.o\n"
    "ifeq ($(GLES),1)\n"
    "CPPFLAGS += -DGLES=1\n"
    "endif\n"
    "app: $(OBJS)\n"
    "\t$(CC) -o $@ $(OBJS) $(LIBS)\n"
)
FILES = {"main.c", "share/util.c", "share/util.h"}


class AnalyzeMakeProjectTests(unittest.TestCase):
    def test_reads_program_sources_defines_includes_and_libraries(self):
        result = analyze_make_project(MAKEFILE, FILES)
        target = result["targets"][0]
        self.assertEqual(target["name"], "app")
        self.assertEqual(target["type"], "executable")
        self.assertEqual(target["sources"], ["main.c", "share/util.c"])
        self.assertEqual(target["missing_objects"], [])
        self.assertEqual(target["include_dirs"], ["share"])
        self.assertEqual(target["defines"], ['NAME="x"', "ENABLE=1"])
        self.assertEqual(result["link_libraries"], ["m", "png"])

    def test_overrides_change_the_flags(self):
        defines = analyze_make_project(MAKEFILE, FILES, {"GLES": "1"})["targets"][0]["defines"]
        self.assertIn("GLES=1", defines)
        self.assertNotIn("GLES=1", analyze_make_project(MAKEFILE, FILES)["targets"][0]["defines"])

    def test_missing_sources_are_reported(self):
        target = analyze_make_project(MAKEFILE, {"main.c"})["targets"][0]
        self.assertEqual(target["sources"], ["main.c"])
        self.assertEqual(target["missing_objects"], ["share/util.o"])

    def test_text_without_programs_gives_no_targets(self):
        self.assertEqual(analyze_make_project("A = 1\n", set()), {"targets": [], "link_libraries": []})


class AnalyzeProjectMakeTests(unittest.TestCase):
    def build(self, root: Path, makefile: str = MAKEFILE) -> None:
        (root / "share").mkdir()
        (root / "Makefile").write_text(makefile)
        (root / "main.c").write_text("int main(void) { return 0; }\n")
        (root / "share/util.c").write_text("int util(void) { return 1; }\n")

    def test_make_project_reports_targets_and_existing_include_dirs(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.build(root)
            result = analyze_project(root)
        self.assertEqual(result["build_systems"], ["Make"])
        self.assertEqual(result["targets"][0]["sources"], ["main.c", "share/util.c"])
        self.assertEqual(result["targets"][0]["include_dirs"], ["share"])
        self.assertEqual(result["link_libraries"], ["m", "png"])

    def test_missing_include_directories_are_dropped(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.build(root, MAKEFILE.replace("-Ishare", "-Inothing"))
            result = analyze_project(root)
        self.assertEqual(result["targets"][0]["include_dirs"], [])

    def test_make_vars_reach_the_analysis(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.build(root)
            result = analyze_project(root, {"GLES": "1"})
        self.assertIn("GLES=1", result["targets"][0]["defines"])

    def test_cmake_projects_are_unchanged(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.build(root)
            (root / "CMakeLists.txt").write_text("project(p)\nadd_executable(p main.c)\n")
            result = analyze_project(root)
        self.assertEqual([item["name"] for item in result["targets"]], ["p"])


class AndroidMakeGateTests(unittest.TestCase):
    TWO = MAKEFILE + "tool: $(OBJS)\n\t$(CC) -o $@ $(OBJS)\n"

    def files(self, makefile: str) -> dict[str, str]:
        return {"Makefile": makefile, "main.c": "int main(void) { return 0; }\n", "share/util.c": "int util(void) { return 1; }\n"}

    def test_single_program_passes_the_gate(self):
        message = attempt(self.files(MAKEFILE))
        self.assertTrue(message.startswith("Required Android build input does not exist"), message)

    def test_several_programs_need_a_choice(self):
        message = attempt(self.files(self.TWO))
        self.assertIn("choose with --program", message)
        self.assertIn("app, tool", message)

    def test_chosen_program_passes_and_unknown_one_fails(self):
        passed = attempt(self.files(self.TWO), program="tool")
        self.assertTrue(passed.startswith("Required Android build input does not exist"), passed)
        self.assertIn("choose with --program", attempt(self.files(self.TWO), program="nope"))

    def test_orientation_is_validated(self):
        message = attempt(self.files(MAKEFILE), orientation="diagonal")
        self.assertIn("Invalid orientation", message)


if __name__ == "__main__":
    unittest.main()
