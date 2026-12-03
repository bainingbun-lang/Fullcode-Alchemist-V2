import tempfile
import unittest
from pathlib import Path

from fca.build.android import build_android

MISSING = Path("/nonexistent/fca-tool")


def attempt(files: dict[str, str], **extra) -> str:
    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp) / "project"
        for name, content in files.items():
            path = project / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content)
        try:
            build_android(
                project, output=Path(temp) / "out", sdl_library=MISSING, sdl_include=MISSING,
                gfx_include=MISSING, gfx_library=MISSING, sysroot=MISSING, android_jar=MISSING, sdl_java=MISSING,
                **extra,
            )
        except ValueError as error:
            return str(error)
    return ""


def cmake(sources: str) -> str:
    return f"cmake_minimum_required(VERSION 3.1)\nproject(demo)\nadd_executable(demo {sources})\n"


class AndroidProfileGateTests(unittest.TestCase):
    def test_cxx_project_without_keys_passes_the_profile_gate(self):
        message = attempt({"CMakeLists.txt": cmake("main.cpp"), "main.cpp": "#include <SDL.h>\nint main() { SDL_PollEvent(0); }\n"})
        self.assertTrue(message.startswith("Required Android build input does not exist"), message)

    def test_c_project_still_passes_the_profile_gate(self):
        message = attempt({"CMakeLists.txt": cmake("main.c"), "main.c": "int main(void) { int k = SDLK_LEFT; return k; }\n"})
        self.assertTrue(message.startswith("Required Android build input does not exist"), message)

    def test_unsupported_keys_are_still_rejected(self):
        message = attempt({"CMakeLists.txt": cmake("main.cpp"), "main.cpp": "int main() { int k = SDLK_SPACE; return k; }\n"})
        self.assertIn("touch profile currently supports", message)

    def test_project_without_c_or_cxx_sources_is_rejected(self):
        message = attempt({"CMakeLists.txt": cmake("missing.cpp")})
        self.assertIn("one CMake project written in C or C++", message)


if __name__ == "__main__":
    unittest.main()
