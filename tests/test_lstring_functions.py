import subprocess
import tempfile
import unittest
from pathlib import Path


WIN32_DIR = Path(__file__).resolve().parents[1] / "runtime" / "shims" / "win32"

LSTRING_TEST = r'''
#include <cassert>
#include <cstring>
#include <cwchar>

#include "windows.h"

int main() {
    const char narrow[] = "Alquimia";
    char narrowCopy[sizeof(narrow)]{};
    assert(lstrlenA(narrow) == 8);
    assert(lstrlenA("") == 0);
    assert(lstrlenA(nullptr) == 0);
    assert(lstrcpyA(narrowCopy, narrow) == narrowCopy);
    assert(std::strcmp(narrowCopy, narrow) == 0);
    assert(lstrcpyA(nullptr, narrow) == nullptr);
    assert(lstrcpyA(narrowCopy, nullptr) == nullptr);

    const WCHAR wide[] = L"Transmuta";
    WCHAR wideCopy[sizeof(wide) / sizeof(wide[0])]{};
    assert(lstrlenW(wide) == 9);
    assert(lstrlenW(L"") == 0);
    assert(lstrlenW(nullptr) == 0);
    assert(lstrcpyW(wideCopy, wide) == wideCopy);
    assert(std::wcscmp(wideCopy, wide) == 0);
    assert(lstrcpyW(nullptr, wide) == nullptr);
    assert(lstrcpyW(wideCopy, nullptr) == nullptr);

    char genericCopy[sizeof(narrow)]{};
    assert(lstrlen(narrow) == 8);
    assert(lstrcpy(genericCopy, narrow) == genericCopy);
    assert(std::strcmp(genericCopy, narrow) == 0);
}
'''


class LStringFunctionTests(unittest.TestCase):
    def test_narrow_wide_and_generic_string_functions(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "lstring_test.cpp"
            executable = Path(directory) / "lstring_test"
            source.write_text(LSTRING_TEST, encoding="utf-8")
            build = subprocess.run(
                [
                    "clang++", "-std=c++17", "-U__ANDROID__",
                    "-I", str(WIN32_DIR / "include"), str(source),
                    str(WIN32_DIR / "src" / "win32_text.cpp"),
                    str(WIN32_DIR / "src" / "win32_error.cpp"),
                    "-o", str(executable),
                ],
                capture_output=True, text=True, timeout=60,
            )
            self.assertEqual(build.returncode, 0, build.stderr)
            run = subprocess.run(
                [str(executable)], capture_output=True, text=True, timeout=15
            )
            self.assertEqual(run.returncode, 0, run.stderr)
