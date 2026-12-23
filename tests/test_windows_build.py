import json
import shutil
import tempfile
import unittest
from pathlib import Path

from fca.build.windows import _import_libraries, _pragma_libraries, build_windows

HAS_COMPILER = shutil.which("x86_64-w64-mingw32-gcc") is not None and shutil.which("x86_64-w64-mingw32-g++") is not None

CONSOLE = "#include <windows.h>\nint main(void) { Sleep(1); return 0; }\n"
GUI = "#include <windows.h>\nint WINAPI WinMain(HINSTANCE a, HINSTANCE b, LPSTR c, int d) { return 0; }\n"


WIDE = "#include <windows.h>\nint WINAPI wWinMain(HINSTANCE a, HINSTANCE b, PWSTR c, int d) { return 0; }\n"


def make_project(root: Path, files: dict[str, str]) -> Path:
    project = root / "project"
    for name, content in files.items():
        path = project / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
    return project


class WindowsBuildGateTests(unittest.TestCase):
    def attempt(self, files, **options) -> str:
        with tempfile.TemporaryDirectory() as temp:
            project = make_project(Path(temp), files)
            output = options.pop("output", Path(temp) / "out")
            try:
                build_windows(project, output=output, **options)
            except ValueError as error:
                return str(error)
        return ""

    def test_rejects_unknown_architecture_and_subsystem(self):
        self.assertIn("Unsupported Windows architecture", self.attempt({"a.c": CONSOLE}, arch="mips"))
        self.assertIn("Invalid subsystem", self.attempt({"a.c": CONSOLE}, subsystem="native"))

    def test_rejects_invalid_defines(self):
        self.assertIn("Invalid define", self.attempt({"a.c": CONSOLE}, defines=("bad define",)))

    def test_output_cannot_be_inside_the_project(self):
        with tempfile.TemporaryDirectory() as temp:
            project = make_project(Path(temp), {"a.c": CONSOLE})
            with self.assertRaises(ValueError):
                build_windows(project, output=project / "out", sources=("a.c",))

    @unittest.skipUnless(HAS_COMPILER, "falta el compilador cruzado de Windows")
    def test_needs_a_program_or_explicit_sources(self):
        message = self.attempt({"readme.txt": "nada"})
        self.assertIn("exactly one executable", message)

    @unittest.skipUnless(HAS_COMPILER, "falta el compilador cruzado de Windows")
    def test_explicit_sources_must_be_inside_the_project(self):
        message = self.attempt({"a.c": CONSOLE}, sources=("missing.c",))
        self.assertIn("Source must be an existing C or C++ file", message)
        message = self.attempt({"a.c": CONSOLE}, sources=("../outside.c",))
        self.assertIn("Source must be an existing C or C++ file", message)


@unittest.skipUnless(HAS_COMPILER, "falta el compilador cruzado de Windows")
class WindowsBuildTests(unittest.TestCase):
    def build(self, files, **options):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        project = make_project(Path(temp.name), files)
        output = Path(temp.name) / "out"
        exe = build_windows(project, output=output, **options)
        return exe, json.loads((output / "build.json").read_text())

    def test_builds_a_windows_executable_from_explicit_sources(self):
        exe, info = self.build({"a.c": CONSOLE}, sources=("a.c",))
        self.assertEqual(exe.name, "a.exe")
        self.assertEqual(exe.read_bytes()[:2], b"MZ")
        self.assertEqual(info["subsystem"], "console")
        self.assertEqual(info["arch"], "x86_64")

    def test_winmain_selects_the_windows_subsystem(self):
        _, info = self.build({"g.c": GUI}, sources=("g.c",))
        self.assertEqual(info["subsystem"], "windows")

    def test_subsystem_can_be_forced(self):
        _, info = self.build({"a.c": CONSOLE}, sources=("a.c",), subsystem="windows")
        self.assertEqual(info["subsystem"], "windows")

    def test_builds_a_make_project_by_program_name(self):
        files = {"Makefile": "app: main.o\n\tcc -o $@ main.o\n", "main.c": CONSOLE}
        exe, _ = self.build(files, program="app")
        self.assertEqual(exe.name, "app.exe")

    def test_builds_a_cmake_project_whose_target_has_no_definitions(self):
        files = {"CMakeLists.txt": "project(app)\nadd_executable(app main.c)\n", "main.c": CONSOLE}
        exe, _ = self.build(files)
        self.assertEqual(exe.name, "app.exe")

    def test_c_and_cxx_sources_link_together(self):
        files = {"m.cpp": 'extern "C" int helper(void);\nint main() { return helper(); }\n', "h.c": "int helper(void) { return 0; }\n"}
        exe, info = self.build(files, sources=("m.cpp", "h.c"))
        self.assertEqual(exe.name, "m.exe")
        self.assertEqual(info["sources"], ["m.cpp", "h.c"])

    def test_defines_reach_the_compiler(self):
        source = "#ifndef MARK\n#error falta MARK\n#endif\nint main(void) { return 0; }\n"
        exe, _ = self.build({"d.c": source}, sources=("d.c",), defines=("MARK=1",))
        self.assertTrue(exe.is_file())

    def test_compile_errors_are_reported_with_the_log(self):
        with tempfile.TemporaryDirectory() as temp:
            project = make_project(Path(temp), {"bad.c": "int main( {\n"})
            with self.assertRaises(ValueError) as caught:
                build_windows(project, output=Path(temp) / "out", sources=("bad.c",))
        self.assertIn("compile-000 failed", str(caught.exception))


class ImportLibraryTests(unittest.TestCase):
    def test_lib_names_become_link_options(self):
        report = {"link_libraries": ["Shlwapi.lib", "d2d1.lib", "m", "SDL2::SDL2", "DWRITE.LIB"]}
        self.assertEqual(_import_libraries(report), ["-ld2d1", "-ldwrite", "-lshlwapi"])


@unittest.skipUnless(HAS_COMPILER, "falta el compilador cruzado de Windows")
class WideEntryTests(unittest.TestCase):
    def test_wide_winmain_links_with_municode(self):
        with tempfile.TemporaryDirectory() as temp:
            project = make_project(Path(temp), {"w.c": WIDE})
            exe = build_windows(project, output=Path(temp) / "out", sources=("w.c",))
            self.assertEqual(exe.read_bytes()[:2], b"MZ")
            info = json.loads((Path(temp) / "out" / "build.json").read_text())
        self.assertEqual(info["subsystem"], "windows")


@unittest.skipUnless(HAS_COMPILER, "falta el compilador cruzado de Windows")
class IncludeCaseTests(unittest.TestCase):
    def build(self, source: str, **files):
        with tempfile.TemporaryDirectory() as temp:
            project = make_project(Path(temp), {"a.c": source, **files})
            exe = build_windows(project, output=Path(temp) / "out", sources=("a.c",))
            aliases = sorted(path.relative_to(Path(temp) / "out" / "include-aliases").as_posix()
                             for path in (Path(temp) / "out" / "include-aliases").rglob("*") if path.is_file())
            return exe.is_file(), aliases

    def test_headers_with_different_case_get_an_alias(self):
        built, aliases = self.build("#include <Windows.h>\n#include <Shellapi.h>\nint main(void) { return 0; }\n")
        self.assertTrue(built)
        self.assertEqual(aliases, ["Shellapi.h", "Windows.h"])

    def test_exact_names_need_no_alias(self):
        source = "#include <windows.h>\nint main(void) { return 0; }\n"
        with tempfile.TemporaryDirectory() as temp:
            project = make_project(Path(temp), {"a.c": source})
            build_windows(project, output=Path(temp) / "out", sources=("a.c",))
            self.assertFalse((Path(temp) / "out" / "include-aliases").exists())

    def test_project_headers_are_never_aliased(self):
        built, aliases = self.build('#include "Util.h"\nint main(void) { return util(); }\n', **{"Util.h": "static int util(void) { return 0; }\n"})
        self.assertTrue(built)
        self.assertEqual(aliases, [])


@unittest.skipUnless(HAS_COMPILER, "falta el compilador cruzado de Windows")
class MsvcCompatTests(unittest.TestCase):
    def test_cxx_code_can_use_min_and_max_after_windows_h(self):
        source = "#include <windows.h>\nint main() { return min(1, 2) + max(0, 0) - 1; }\n"
        with tempfile.TemporaryDirectory() as temp:
            project = make_project(Path(temp), {"m.cpp": source})
            exe = build_windows(project, output=Path(temp) / "out", sources=("m.cpp",))
            self.assertTrue(exe.is_file())

    def test_c_sources_are_not_given_the_cxx_header(self):
        with tempfile.TemporaryDirectory() as temp:
            project = make_project(Path(temp), {"c.c": CONSOLE})
            exe = build_windows(project, output=Path(temp) / "out", sources=("c.c",))
            self.assertTrue(exe.is_file())


class PragmaLibraryTests(unittest.TestCase):
    def test_pragma_comment_libraries_become_link_options(self):
        with tempfile.TemporaryDirectory() as temp:
            root = make_project(Path(temp), {
                "a.cpp": '#pragma comment(lib, "d2d1")\n#pragma comment ( lib , "Ws2_32.lib" )\nint main() { return 0; }\n',
                "b.h": '  #  pragma comment(lib,"dwrite")\n',
                "c.cpp": '#pragma comment(linker, "/subsystem:windows")\n// #pragma comment(lib, "nope")\n',
            })
            self.assertEqual(_pragma_libraries(root), ["-ld2d1", "-ldwrite", "-lws2_32"])

    def test_no_pragmas_gives_no_libraries(self):
        with tempfile.TemporaryDirectory() as temp:
            self.assertEqual(_pragma_libraries(make_project(Path(temp), {"a.c": CONSOLE})), [])


if __name__ == "__main__":
    unittest.main()
