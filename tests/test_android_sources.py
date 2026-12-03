import tempfile
import unittest
from pathlib import Path

from test_android_profile import attempt

MAIN = {"main.cpp": "#include <SDL.h>\nint main() { return 0; }\n"}
READY = "Required Android build input does not exist"


class ExplicitSourcesTests(unittest.TestCase):
    def test_explicit_sources_need_no_build_file(self):
        self.assertTrue(attempt(MAIN, sources=("main.cpp",)).startswith(READY))

    def test_without_sources_or_build_files_the_project_is_rejected(self):
        self.assertIn("one CMake or Make project", attempt(MAIN))

    def test_sources_must_exist_inside_the_project(self):
        self.assertIn("Source must be an existing C or C++ file", attempt(MAIN, sources=("missing.cpp",)))
        self.assertIn("Source must be an existing C or C++ file", attempt(MAIN, sources=("../main.cpp",)))
        self.assertIn("Source must be an existing C or C++ file", attempt({**MAIN, "notes.txt": "x"}, sources=("notes.txt",)))

    def test_program_names_the_explicit_target(self):
        self.assertTrue(attempt(MAIN, sources=("main.cpp",), program="demo").startswith(READY))


class Win32ShimTests(unittest.TestCase):
    def shim(self, temp: str, *, header: bool = True, source: bool = True) -> Path:
        root = Path(temp) / f"shim-{header}-{source}"
        (root / "include").mkdir(parents=True, exist_ok=True)
        (root / "src").mkdir(exist_ok=True)
        if header:
            (root / "include/windows.h").write_text("")
        if source:
            (root / "src/a.cpp").write_text("")
        return root

    def test_missing_layer_is_reported(self):
        with tempfile.TemporaryDirectory() as temp:
            for options in ({"header": False}, {"source": False}):
                message = attempt(MAIN, sources=("main.cpp",), win32_shim=self.shim(temp, **options))
                self.assertIn("Win32 compatibility layer not found", message)
            message = attempt(MAIN, sources=("main.cpp",), win32_shim=Path(temp) / "absent")
            self.assertIn("Win32 compatibility layer not found", message)

    def test_complete_layer_passes_the_gate(self):
        with tempfile.TemporaryDirectory() as temp:
            message = attempt(MAIN, sources=("main.cpp",), win32_shim=self.shim(temp))
        self.assertTrue(message.startswith(READY), message)


if __name__ == "__main__":
    unittest.main()
