import subprocess
import tempfile
import unittest
from pathlib import Path


WIN32_DIR = Path(__file__).resolve().parents[1] / "runtime" / "shims" / "win32"

MEMORY_TEST = r'''
#include <cassert>

#include "windows.h"

void test_zeroed_global_memory() {
    constexpr SIZE_T allocation_size = 64;
    HGLOBAL memory = GlobalAlloc(0x0040u, allocation_size);
    assert(memory);
    BYTE *bytes = static_cast<BYTE *>(GlobalLock(memory));
    assert(bytes == memory);
    for (SIZE_T index = 0; index < allocation_size; ++index) {
        assert(bytes[index] == 0);
    }
    bytes[0] = 37;
    bytes[allocation_size - 1] = 91;
    assert(GlobalUnlock(memory));
    assert(bytes[0] == 37 && bytes[allocation_size - 1] == 91);
    assert(!GlobalFree(memory));
}

void test_global_memory_handle_access() {
    HGLOBAL memory = GlobalAlloc(0, 4);
    assert(memory);
    BYTE *bytes = static_cast<BYTE *>(GlobalLock(memory));
    assert(bytes == memory);
    for (SIZE_T index = 0; index < 4; ++index) {
        bytes[index] = static_cast<BYTE>(index + 1);
    }
    for (SIZE_T index = 0; index < 4; ++index) {
        assert(bytes[index] == index + 1);
    }
    assert(GlobalUnlock(memory));
    assert(!GlobalFree(memory));
    assert(!GlobalLock(nullptr));
    assert(!GlobalUnlock(nullptr));
    assert(!GlobalFree(nullptr));
}

int main() {
    test_zeroed_global_memory();
    test_global_memory_handle_access();
}
'''


class Win32MemoryTests(unittest.TestCase):
    def test_global_allocation_lock_unlock_and_free(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "memory_test.cpp"
            executable = Path(directory) / "memory_test"
            source.write_text(MEMORY_TEST, encoding="utf-8")
            build = subprocess.run(
                [
                    "clang++",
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
