import subprocess
import tempfile
import unittest
from pathlib import Path


WIN32_DIR = Path(__file__).resolve().parents[1] / "runtime" / "shims" / "win32"

NUMPAD_TEST = r'''
#include "windows.h"

static_assert(VK_MULTIPLY == 0x6A, "multiply");
static_assert(VK_ADD == 0x6B, "add");
static_assert(VK_SEPARATOR == 0x6C, "separator");
static_assert(VK_SUBTRACT == 0x6D, "subtract");
static_assert(VK_DECIMAL == 0x6E, "decimal");
static_assert(VK_DIVIDE == 0x6F, "divide");
static_assert(VK_NUMPAD9 + 1 == VK_MULTIPLY, "contiguous");

int main() {
    return 0;
}
'''


class Win32VkNumpadTests(unittest.TestCase):
    def test_numeric_keypad_operator_keys(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "numpad_test.cpp"
            executable = Path(directory) / "numpad_test"
            source.write_text(NUMPAD_TEST, encoding="utf-8")
            build = subprocess.run(
                ["clang++", "-std=c++17", "-U__ANDROID__", "-I", str(WIN32_DIR / "include"), str(source), "-o", str(executable)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(build.returncode, 0, build.stderr)
            run = subprocess.run([str(executable)], capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)


if __name__ == "__main__":
    unittest.main()
