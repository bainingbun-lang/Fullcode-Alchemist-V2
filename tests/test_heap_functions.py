import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


CLANGXX = shutil.which("clang++")
WIN32_DIR = Path(__file__).resolve().parents[1] / "runtime" / "shims" / "win32"

HEAP_TEST = r'''
#include <cassert>

#include "windows.h"

void test_zeroed_allocation_and_free() {
    constexpr SIZE_T allocation_size = 48;
    auto *bytes = static_cast<BYTE *>(HeapAlloc(nullptr, HEAP_ZERO_MEMORY, allocation_size));
    assert(bytes);
    for (SIZE_T index = 0; index < allocation_size; ++index) {
        assert(bytes[index] == 0);
        bytes[index] = static_cast<BYTE>(index + 1);
    }
    assert(HeapFree(nullptr, 0, bytes));
    assert(HeapFree(nullptr, 0, nullptr));
}

void test_reallocation_preserves_and_zeroes_memory() {
    constexpr SIZE_T initial_size = 24;
    constexpr SIZE_T grown_size = 80;
    auto *bytes = static_cast<BYTE *>(HeapAlloc(nullptr, 0, initial_size));
    assert(bytes);
    for (SIZE_T index = 0; index < initial_size; ++index) {
        bytes[index] = static_cast<BYTE>(index + 1);
    }
    bytes = static_cast<BYTE *>(HeapReAlloc(nullptr, HEAP_ZERO_MEMORY, bytes, grown_size));
    assert(bytes);
    for (SIZE_T index = 0; index < initial_size; ++index) {
        assert(bytes[index] == index + 1);
    }
    for (SIZE_T index = initial_size; index < grown_size; ++index) {
        assert(bytes[index] == 0);
    }
    bytes[grown_size - 1] = 211;
    bytes = static_cast<BYTE *>(HeapReAlloc(nullptr, 0, bytes, 12));
    assert(bytes);
    for (SIZE_T index = 0; index < 12; ++index) {
        assert(bytes[index] == index + 1);
    }
    assert(HeapFree(nullptr, 0, bytes));
}

void test_null_reallocation_and_size_overflow() {
    auto *bytes = static_cast<BYTE *>(
        HeapReAlloc(nullptr, HEAP_ZERO_MEMORY, nullptr, 16));
    assert(bytes);
    for (SIZE_T index = 0; index < 16; ++index) {
        assert(bytes[index] == 0);
    }
    bytes[0] = 73;
    assert(!HeapAlloc(nullptr, 0, SIZE_MAX));
    assert(!HeapReAlloc(nullptr, 0, bytes, SIZE_MAX));
    assert(bytes[0] == 73);
    assert(HeapFree(nullptr, 0, bytes));
}

int main() {
    test_zeroed_allocation_and_free();
    test_reallocation_preserves_and_zeroes_memory();
    test_null_reallocation_and_size_overflow();
}
'''


class HeapFunctionTests(unittest.TestCase):
    def test_allocation_reallocation_and_free(self):
        self.assertIsNotNone(CLANGXX, "Se requiere clang++")
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "heap_test.cpp"
            executable = Path(directory) / "heap_test"
            source.write_text(HEAP_TEST, encoding="utf-8")
            build = subprocess.run(
                [
                    CLANGXX,
                    "-std=c++17",
                    "-U__ANDROID__",
                    "-I",
                    str(WIN32_DIR / "include"),
                    str(source),
                    str(WIN32_DIR / "src" / "win32_memory.cpp"),
                    "-o",
                    str(executable),
                ],
                capture_output=True,
                text=True,
                timeout=60,
            )
            self.assertEqual(build.returncode, 0, build.stderr)
            run = subprocess.run(
                [str(executable)],
                capture_output=True,
                text=True,
                timeout=15,
            )
            self.assertEqual(run.returncode, 0, run.stderr)


if __name__ == "__main__":
    unittest.main()
