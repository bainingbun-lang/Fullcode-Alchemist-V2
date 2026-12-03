import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from fca.build.android import _stdio_log_source

CLANG = shutil.which("clang")


class StdioLogSourceTests(unittest.TestCase):
    def test_source_redirects_both_streams_to_the_android_log(self):
        source = _stdio_log_source()
        self.assertIn("__attribute__((constructor))", source)
        self.assertIn("dup2(fca_pipe[1], 1)", source)
        self.assertIn("dup2(fca_pipe[1], 2)", source)
        self.assertIn("__android_log_write(ANDROID_LOG_INFO", source)
        self.assertIn('"fca-stdio"', source)

    def test_lines_are_split_on_newlines(self):
        self.assertIn("memchr(start, '\\n'", _stdio_log_source())

    @unittest.skipUnless(CLANG, "falta clang")
    def test_source_compiles_for_android(self):
        sysroot = Path.home() / "android-ndk-r26d/toolchains/llvm/prebuilt/linux-x86_64/sysroot"
        if not sysroot.is_dir():
            self.skipTest("falta el sysroot del NDK")
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "log.c"
            source.write_text(_stdio_log_source())
            result = subprocess.run(
                [CLANG, "--target=aarch64-linux-android24", f"--sysroot={sysroot}", "-Wall", "-Werror", "-c", str(source), "-o", str(Path(temp) / "log.o")],
                capture_output=True, text=True,
            )
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
