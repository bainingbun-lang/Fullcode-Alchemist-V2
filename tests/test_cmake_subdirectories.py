import tempfile
import unittest
from pathlib import Path

from fca.analysis.detect import analyze_project


def project(files: dict[str, str]) -> dict:
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        for name, content in files.items():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content)
        return analyze_project(root)


TOP = (
    'set(PROJECT_NAME "demo")\n'
    "project(${PROJECT_NAME})\n"
    "add_definitions(-DUNICODE -D_UNICODE)\n"
    "add_subdirectory(src)\n"
)
SRC = (
    "set(SRCS main.cpp util.cpp util.h app.rc)\n"
    "add_executable(${PROJECT_NAME} WIN32 ${SRCS})\n"
    "target_include_directories(${PROJECT_NAME} PRIVATE include)\n"
    "target_link_libraries(${PROJECT_NAME} d2d1.lib dwrite.lib)\n"
)
FILES = {
    "CMakeLists.txt": TOP,
    "src/CMakeLists.txt": SRC,
    "src/main.cpp": "int main() { return 0; }\n",
    "src/util.cpp": "int util() { return 1; }\n",
    "src/util.h": "int util();\n",
    "src/app.rc": "1 ICON \"a.ico\"\n",
    "src/include/x.h": "",
}


class SubdirectoryTests(unittest.TestCase):
    def test_targets_from_subdirectories_use_paths_from_the_project_root(self):
        result = project(FILES)
        target = result["targets"][0]
        self.assertEqual(target["name"], "demo")
        self.assertEqual(target["type"], "executable")
        self.assertEqual(target["sources"], ["src/main.cpp", "src/util.cpp", "src/util.h"])
        self.assertEqual(target["include_dirs"], ["src/include"])
        self.assertEqual(result["link_libraries"], ["d2d1.lib", "dwrite.lib"])

    def test_definitions_are_inherited_by_subdirectory_targets(self):
        self.assertEqual(project(FILES)["targets"][0]["defines"], ["UNICODE", "_UNICODE"])

    def test_target_compile_definitions_are_added(self):
        files = dict(FILES)
        files["src/CMakeLists.txt"] = SRC + "target_compile_definitions(${PROJECT_NAME} PRIVATE MODE=2 PUBLIC EXTRA)\n"
        self.assertEqual(project(files)["targets"][0]["defines"], ["UNICODE", "_UNICODE", "MODE=2", "EXTRA"])

    def test_targets_without_definitions_have_no_defines_key(self):
        files = {"CMakeLists.txt": "project(p)\nadd_executable(p main.c)\n", "main.c": "int main(void) { return 0; }\n"}
        self.assertNotIn("defines", project(files)["targets"][0])

    def test_glob_in_a_subdirectory_is_relative_to_it(self):
        files = {
            "CMakeLists.txt": "project(g)\nadd_subdirectory(code)\n",
            "code/CMakeLists.txt": "file(GLOB SRCS *.c)\nadd_executable(g ${SRCS})\n",
            "code/a.c": "int a(void) { return 0; }\n",
            "code/b.c": "int b(void) { return 0; }\n",
        }
        self.assertEqual(project(files)["targets"][0]["sources"], ["code/a.c", "code/b.c"])

    def test_nested_subdirectories_and_sibling_targets(self):
        files = {
            "CMakeLists.txt": "project(n)\nadd_subdirectory(lib)\nadd_subdirectory(app)\n",
            "lib/CMakeLists.txt": "add_library(core core.c)\n",
            "lib/core.c": "int core(void) { return 0; }\n",
            "app/CMakeLists.txt": "add_executable(app main.c)\nadd_subdirectory(deep)\n",
            "app/main.c": "int main(void) { return 0; }\n",
            "app/deep/CMakeLists.txt": "add_executable(tool t.c)\n",
            "app/deep/t.c": "int main(void) { return 0; }\n",
        }
        found = {item["name"]: item["sources"] for item in project(files)["targets"]}
        self.assertEqual(found, {"core": ["lib/core.c"], "app": ["app/main.c"], "tool": ["app/deep/t.c"]})

    def test_unsafe_or_missing_subdirectories_are_ignored(self):
        files = {
            "CMakeLists.txt": "project(u)\nadd_subdirectory(../out)\nadd_subdirectory(missing)\nadd_subdirectory(/abs)\nadd_executable(u m.c)\n",
            "m.c": "int main(void) { return 0; }\n",
        }
        self.assertEqual([item["name"] for item in project(files)["targets"]], ["u"])

    def test_cyclic_subdirectories_do_not_loop(self):
        files = {
            "CMakeLists.txt": "project(c)\nadd_subdirectory(a)\n",
            "a/CMakeLists.txt": "add_subdirectory(.)\nadd_executable(c m.c)\n",
            "a/m.c": "int main(void) { return 0; }\n",
        }
        self.assertEqual(len(project(files)["targets"]), 1)


if __name__ == "__main__":
    unittest.main()
