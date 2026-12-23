import tempfile
import unittest
from pathlib import Path

from fca.analysis.detect import analyze_project


class CMakeGeneratedHeadersTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def test_renders_declarative_header_and_preserves_existing_inventory(self):
        (self.root / "CMakeLists.txt").write_text('''project(sample C)
set(NAME 0 CACHE BOOL "ayuda")
set(ENABLED ON CACHE BOOL "activo")
set(MESSAGE "hola" CACHE STRING "texto")
configure_file(input.h.in "${CMAKE_BINARY_DIR}/generated/output.h")
add_executable(sample main.c)
''')
        (self.root / "input.h.in").write_text('''#pragma once
#cmakedefine01 NAME
#cmakedefine01 ENABLED
#define MESSAGE "@MESSAGE@"
''')
        (self.root / "main.c").write_text("int main(void) { return 0; }\n")

        result = analyze_project(self.root)

        self.assertEqual(result["generated_headers"], {
            "generated/output.h": '''#pragma once
#define NAME 0
#define ENABLED 1
#define MESSAGE "hola"
'''
        })
        self.assertEqual(result["schema_version"], 1)
        self.assertEqual(result["build_systems"], ["CMake"])
        self.assertEqual(result["languages"], ["C"])
        self.assertEqual(result["targets"], [{
            "name": "sample", "type": "executable", "sources": ["main.c"], "include_dirs": []
        }])
        self.assertEqual(result["source_files"], ["main.c"])
        self.assertEqual(result["input"], {"events": [], "keys": []})

    def test_rejects_absolute_traversal_and_unresolved_paths(self):
        (self.root / "CMakeLists.txt").write_text('''set(NAME 0 CACHE BOOL "ayuda")
configure_file(input.h.in "${CMAKE_BINARY_DIR}/safe.h")
configure_file(input.h.in "/tmp/absolute.h")
configure_file(input.h.in "${CMAKE_BINARY_DIR}/../escape.h")
configure_file(input.h.in "generated/../traversal.h")
configure_file(input.h.in "${UNRESOLVED}/unknown.h")
configure_file("${UNRESOLVED}/input.h.in" "${CMAKE_BINARY_DIR}/missing.h")
configure_file("../outside.h.in" "${CMAKE_BINARY_DIR}/outside.h")
''')
        (self.root / "input.h.in").write_text("#cmakedefine01 NAME\n")

        result = analyze_project(self.root)

        self.assertEqual(result["generated_headers"], {"safe.h": "#define NAME 0\n"})

    def test_projects_without_configure_file_keep_an_empty_header_map(self):
        (self.root / "main.c").write_text("int main(void) { return 0; }\n")

        result = analyze_project(self.root)

        self.assertEqual(result["generated_headers"], {})
        self.assertEqual(result["source_files"], ["main.c"])


if __name__ == "__main__":
    unittest.main()
