import shlex
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


WIN32_DIR = Path(__file__).resolve().parents[1] / "runtime" / "shims" / "win32"

SCALE_TEST = r'''
#include <cassert>
#include "win32_internal.h"

void expect_viewport(SDL_Rect rect, int x, int y, int width, int height) {
    assert(rect.x == x && rect.y == y && rect.w == width && rect.h == height);
}

void expect_client(SDL_Rect rect, POINT screen, int x, int y) {
    const POINT client = window_to_client(rect, 640, 480, screen);
    assert(client.x == x && client.y == y);
}

int main() {
    const SDL_Rect wide = client_viewport(2340, 1080, 640, 480);
    expect_viewport(wide, 450, 0, 1440, 1080);
    expect_client(wide, {1170, 540}, 320, 240);
    expect_client(wide, {0, 540}, 0, 240);
    expect_client(wide, {2339, 1079}, 639, 479);

    const SDL_Rect tall = client_viewport(1080, 2340, 640, 480);
    expect_viewport(tall, 0, 765, 1080, 810);
    expect_client(tall, {540, 1170}, 320, 240);
    expect_client(tall, {540, 764}, 320, 0);
    expect_client(tall, {540, 1575}, 320, 479);

    const SDL_Rect same = client_viewport(640, 480, 640, 480);
    expect_viewport(same, 0, 0, 640, 480);
    expect_client(same, {639, 479}, 639, 479);
    expect_viewport(client_viewport(1280, 960, 640, 480), 0, 0, 1280, 960);
    expect_viewport(client_viewport(1, 480, 640, 480), 0, 239, 1, 1);
    expect_viewport(client_viewport(0, 480, 640, 480), 0, 0, 0, 0);

    const SDL_Rect small = client_viewport(400, 240, 640, 480);
    expect_viewport(small, 40, 0, 320, 240);
    expect_client(small, {200, 120}, 320, 240);
    expect_client(small, {360, 240}, 639, 479);

    const POINT screen = client_to_window(wide, 640, 480, {1, 1});
    assert(screen.x == 453 && screen.y == 3);
    expect_client(wide, screen, 1, 1);
    const POINT outside = client_to_window(wide, 640, 480, {-1, -1});
    assert(outside.x == 448 && outside.y == -2);
}
'''


class Win32ScaleTests(unittest.TestCase):
    def test_letterbox_and_inverse_mapping(self):
        clang = shutil.which("clang++")
        sdl_config = shutil.which("sdl2-config")
        self.assertIsNotNone(clang, "clang++ is required")
        self.assertIsNotNone(sdl_config, "sdl2-config is required")
        flags = shlex.split(subprocess.check_output([sdl_config, "--cflags"], text=True))
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "scale_test.cpp"
            executable = Path(directory) / "scale_test"
            source.write_text(SCALE_TEST, encoding="utf-8")
            build = subprocess.run(
                [
                    clang, "-std=c++17", "-U__ANDROID__",
                    "-I", str(WIN32_DIR / "include"),
                    "-I", str(WIN32_DIR / "src"),
                    *flags, str(source), "-o", str(executable),
                ],
                capture_output=True,
                text=True,
                timeout=30,
            )
            self.assertEqual(build.returncode, 0, build.stderr)
            run = subprocess.run([str(executable)], capture_output=True, text=True, timeout=15)
            self.assertEqual(run.returncode, 0, run.stderr)
