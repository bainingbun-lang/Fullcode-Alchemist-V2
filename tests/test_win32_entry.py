import subprocess
import tempfile
import unittest
from pathlib import Path


WIN32_DIR = Path(__file__).resolve().parents[1] / "runtime" / "shims" / "win32"

DRIVER = r'''
extern "C" int SDL_main(int, char **);

int main(int argc, char **argv) {
    return SDL_main(argc, argv);
}
'''

NO_ARGUMENTS = r'''
int SDL_main() {
    return 7;
}
'''

WITH_ARGUMENTS = r'''
extern "C" int SDL_main(int, char **) {
    return 9;
}
'''


class Win32EntryTests(unittest.TestCase):
    def run_program(self, user_source):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            driver = root / "driver.cpp"
            user = root / "user.cpp"
            executable = root / "program"
            driver.write_text(DRIVER)
            user.write_text(user_source)
            build = subprocess.run(
                [
                    "clang++",
                    "-std=c++17",
                    str(driver),
                    str(user),
                    str(WIN32_DIR / "src" / "win32_entry.cpp"),
                    "-o",
                    str(executable),
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(build.returncode, 0, build.stderr)
            return subprocess.run([str(executable)]).returncode

    def test_entry_without_arguments_is_reached(self):
        self.assertEqual(self.run_program(NO_ARGUMENTS), 7)

    def test_entry_with_arguments_overrides_the_bridge(self):
        self.assertEqual(self.run_program(WITH_ARGUMENTS), 9)


if __name__ == "__main__":
    unittest.main()
