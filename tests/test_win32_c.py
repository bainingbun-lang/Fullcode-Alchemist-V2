import os
import shlex
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.test_win32_gdi import CLANGXX, SDL_CONFIG, WIN32_DIR

MSVC = WIN32_DIR.parents[2] / "fca/engine/compat/fca_msvc_crt.h"

PROGRAM = r'''
#include <windows.h>
#include <mmsystem.h>

static LRESULT CALLBACK proc(HWND window, UINT message, WPARAM wparam, LPARAM lparam) {
    return DefWindowProc(window, message, wparam, lparam);
}

int WINAPI WinMain(HINSTANCE instance, HINSTANCE previous, LPSTR line, int show) {
    WNDCLASS type = {0};
    POINT point = {1, 2};
    RECT area = {0, 0, 10, 10};
    MSG message;
    WAVEFORMATEX format = {0};
    LARGE_INTEGER large;
    char text[32];
    type.lpfnWndProc = proc;
    type.hInstance = instance;
    type.lpszClassName = TEXT("c");
    type.hCursor = LoadCursor(NULL, IDC_ARROW);
    large.QuadPart = 0;
    format.wFormatTag = WAVE_FORMAT_PCM;
    if (!RegisterClass(&type)) return 1;
    if (wsprintfA(text, "%ld", (long)point.y) != 1) return 2;
    if (RGB(1, 2, 3) != 0x030201 || GetBValue(RGB(1, 2, 3)) != 3) return 3;
    if (HIWORD(MAKELONG(4, 5)) != 5 || GET_X_LPARAM(MAKELONG(-1, 0)) != -1) return 4;
    if (timeGetTime() == 0xFFFFFFFFu) return 5;
    static const unsigned char wave[] = {'R', 'I', 'F', 'F', 38, 0, 0, 0, 'W', 'A', 'V', 'E',
        'f', 'm', 't', ' ', 16, 0, 0, 0, 1, 0, 1, 0, 0x40, 0x1f, 0, 0, 0x80, 0x3e, 0, 0, 2, 0, 16, 0,
        'd', 'a', 't', 'a', 2, 0, 0, 0, 0, 0};
    SYSTEMTIME now;
    wchar_t wide[16];
    char folder[512];
    GetLocalTime(&now);
    if (now.wYear < 2024) return 6;
    if (!PlaySoundA((LPCSTR)wave, NULL, SND_MEMORY | SND_ASYNC)) return 7;
    if (PlaySoundA("RIFFxxxx no such sound", NULL, SND_FILENAME) || !PlaySoundA(NULL, NULL, 0)) return 8;
    if (!GetEnvironmentVariableA("APPDATA", folder, sizeof(folder))) return 9;
    if (swprintf_s(wide, 16, L"%s-%2c|%%", L"ab", L'c') != 7 || wcscmp(wide, L"ab- c|%")) return 10;
    UNREFERENCED_PARAMETER(area);
    UNREFERENCED_PARAMETER(message);
    return 0;
}
'''


@unittest.skipUnless(CLANGXX and SDL_CONFIG, "Se requieren clang++ y sdl2-config")
class Win32FromCTests(unittest.TestCase):
    def test_a_c_program_compiles_links_and_runs(self):
        flags = shlex.split(subprocess.check_output([SDL_CONFIG, "--cflags", "--libs"], text=True))
        cflags = shlex.split(subprocess.check_output([SDL_CONFIG, "--cflags"], text=True))
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            (work / "program.c").write_text(PROGRAM, encoding="utf-8")
            (work / "driver.cpp").write_text(
                'extern "C" int SDL_main(int, char **);\nint main() { return SDL_main(0, nullptr); }\n')
            include = f"-I{WIN32_DIR / 'include'}"
            compile_c = subprocess.run(
                ["clang", "-std=c17", "-Werror", "-U__ANDROID__", include, *cflags, "-include", str(MSVC), "-c",
                 str(work / "program.c"), "-o", str(work / "program.o")],
                capture_output=True, text=True, timeout=120)
            self.assertEqual(compile_c.returncode, 0, compile_c.stderr[-3000:])
            build = subprocess.run(
                [CLANGXX, "-std=c++17", "-U__ANDROID__", include, str(work / "driver.cpp"), str(work / "program.o"),
                 *map(str, sorted((WIN32_DIR / "src").glob("*.cpp"))), *flags, "-o", str(work / "program")],
                capture_output=True, text=True, timeout=180)
            self.assertEqual(build.returncode, 0, build.stderr[-3000:])
            run = subprocess.run([str(work / "program")], capture_output=True, text=True, timeout=20,
                                 env={**os.environ, "SDL_VIDEODRIVER": "dummy", "SDL_AUDIODRIVER": "dummy"})
            self.assertEqual(run.returncode, 0, run.stderr)


if __name__ == "__main__":
    unittest.main()
