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


MAIN = "int main() { return 0; }\n"


class RecursiveGlobTests(unittest.TestCase):
    def test_glob_recurse_with_the_list_directory_variable(self):
        files = {
            "CMakeLists.txt": "project(g)\nfile(GLOB_RECURSE SRCS ${CMAKE_CURRENT_LIST_DIR}/src/*.cpp)\nadd_executable(g ${SRCS})\n",
            "src/main.cpp": MAIN,
            "src/deep/a.cpp": "int a() { return 0; }\n",
            "src/deep/more/b.cpp": "int b() { return 0; }\n",
            "src/readme.txt": "x",
            "other/c.cpp": "int c() { return 0; }\n",
        }
        self.assertEqual(project(files)["targets"][0]["sources"], ["src/deep/a.cpp", "src/deep/more/b.cpp", "src/main.cpp"])

    def test_plain_glob_does_not_descend(self):
        files = {
            "CMakeLists.txt": "project(g)\nfile(GLOB SRCS src/*.cpp)\nadd_executable(g ${SRCS})\n",
            "src/main.cpp": MAIN,
            "src/deep/a.cpp": "int a() { return 0; }\n",
        }
        self.assertEqual(project(files)["targets"][0]["sources"], ["src/main.cpp"])

    def test_recursive_glob_without_a_directory_part(self):
        files = {
            "CMakeLists.txt": "project(g)\nfile(GLOB_RECURSE SRCS *.c)\nadd_executable(g ${SRCS})\n",
            "a.c": MAIN,
            "sub/b.c": "int b(void) { return 0; }\n",
        }
        self.assertEqual(project(files)["targets"][0]["sources"], ["a.c", "sub/b.c"])

    def test_source_directory_variables_work_in_patterns(self):
        files = {
            "CMakeLists.txt": "project(g)\nfile(GLOB_RECURSE SRCS ${PROJECT_SOURCE_DIR}/src/*.c)\nadd_executable(g ${SRCS})\n",
            "src/a.c": MAIN,
        }
        self.assertEqual(project(files)["targets"][0]["sources"], ["src/a.c"])

    def test_recursive_glob_in_a_subdirectory_is_relative_to_it(self):
        files = {
            "CMakeLists.txt": "project(g)\nadd_subdirectory(code)\n",
            "code/CMakeLists.txt": "file(GLOB_RECURSE SRCS ${CMAKE_CURRENT_LIST_DIR}/src/*.c)\nadd_executable(g ${SRCS})\n",
            "code/src/a.c": MAIN,
            "code/src/x/b.c": "int b(void) { return 0; }\n",
        }
        self.assertEqual(project(files)["targets"][0]["sources"], ["code/src/a.c", "code/src/x/b.c"])

    def test_patterns_that_leave_the_project_are_ignored(self):
        files = {
            "CMakeLists.txt": "project(g)\nfile(GLOB_RECURSE SRCS ../*.c /abs/*.c ${UNKNOWN}/*.c)\nadd_executable(g ${SRCS} real.c)\n",
            "real.c": MAIN,
        }
        self.assertEqual(project(files)["targets"][0]["sources"], ["real.c"])


class RepeatedTargetTests(unittest.TestCase):
    def test_if_else_branches_give_one_target(self):
        files = {
            "CMakeLists.txt": "project(t)\nfile(GLOB SRCS *.c)\nif(WIN32)\nadd_executable(t WIN32 ${SRCS})\nelse()\nadd_executable(t ${SRCS})\nendif()\n",
            "a.c": MAIN,
            "b.c": "int b(void) { return 0; }\n",
        }
        targets = project(files)["targets"]
        self.assertEqual(len(targets), 1)
        self.assertEqual(targets[0]["sources"], ["a.c", "b.c"])

    def test_branches_with_different_sources_are_merged(self):
        files = {
            "CMakeLists.txt": "project(t)\nif(WIN32)\nadd_executable(t a.c w.c)\nelse()\nadd_executable(t a.c u.c)\nendif()\n",
            "a.c": MAIN,
            "w.c": "int w(void) { return 0; }\n",
            "u.c": "int u(void) { return 0; }\n",
        }
        self.assertEqual(project(files)["targets"][0]["sources"], ["a.c", "u.c", "w.c"])


if __name__ == "__main__":
    unittest.main()
