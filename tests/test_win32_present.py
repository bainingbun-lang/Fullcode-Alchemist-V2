import os
import shlex
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


CLANGXX = shutil.which("clang++")
SDL_CONFIG = shutil.which("sdl2-config")
WIN32_DIR = Path(__file__).resolve().parents[1] / "runtime" / "shims" / "win32"

PRESENT_TEST = r'''
#include <cassert>
#include "win32_internal.h"

int present_calls;
void *frame_bits;
BITMAPINFO frame_info{};
extern "C" int __real_SDL_UpdateWindowSurface(SDL_Window *window);
extern "C" int __wrap_SDL_UpdateWindowSurface(SDL_Window *window) {
    ++present_calls;
    return __real_SDL_UpdateWindowSurface(window);
}

LRESULT paint_window(HWND window, UINT message, WPARAM wparam, LPARAM lparam) {
    if (message == WM_PAINT) {
        PAINTSTRUCT paint{};
        HDC dc = BeginPaint(window, &paint);
        assert(dc);
        assert(StretchDIBits(dc, 0, 0, 2, 2, 0, 0, 2, 2, frame_bits,
                            &frame_info, DIB_RGB_COLORS, SRCCOPY) == 2);
        assert(EndPaint(window, &paint));
        return 0;
    }
    return DefWindowProcW(window, message, wparam, lparam);
}

COLORREF surface_pixel(HWND window) {
    SDL_Surface *surface = SDL_GetWindowSurface(fca_window(window)->sdl);
    assert(surface && surface->format->BytesPerPixel == 4);
    assert(SDL_LockSurface(surface) == 0);
    Uint32 value;
    SDL_memcpy(&value, surface->pixels, sizeof(value));
    Uint8 red, green, blue;
    SDL_GetRGB(value, surface->format, &red, &green, &blue);
    SDL_UnlockSurface(surface);
    return RGB(red, green, blue);
}

void pump_messages() {
    MSG message{};
    while (PeekMessageW(&message, nullptr, 0, 0, PM_REMOVE)) {
        TranslateMessage(&message);
        DispatchMessageW(&message);
    }
}

int main() {
    SDL_SetMainReady();
    HDC memory = CreateCompatibleDC(nullptr);
    assert(memory);
    frame_info.bmiHeader.biSize = sizeof(BITMAPINFOHEADER);
    frame_info.bmiHeader.biWidth = 2;
    frame_info.bmiHeader.biHeight = -2;
    frame_info.bmiHeader.biPlanes = 1;
    frame_info.bmiHeader.biBitCount = 32;
    frame_info.bmiHeader.biCompression = BI_RGB;
    HBITMAP bitmap = CreateDIBSection(memory, &frame_info, DIB_RGB_COLORS,
                                      &frame_bits, nullptr, 0);
    assert(bitmap && frame_bits);
    HGDIOBJ initial = SelectObject(memory, bitmap);
    assert(initial && initial != bitmap);
    BITMAP initial_description{};
    assert(GetObjectW(initial, sizeof(initial_description), &initial_description)
           == sizeof(initial_description));
    assert(initial_description.bmWidth == 1 && initial_description.bmHeight == 1
           && initial_description.bmBitsPixel == 1);

    WNDCLASSW definition{};
    definition.lpfnWndProc = paint_window;
    definition.lpszClassName = L"Present";
    assert(RegisterClassW(&definition));
    HWND window = CreateWindowExW(0, L"Present", L"Present", 0,
                                  0, 0, 8, 8, nullptr, nullptr, nullptr, nullptr);
    assert(window);
    HDC window_dc = GetDC(window);
    auto *pixels = static_cast<Uint8 *>(frame_bits);
    for (int offset = 0; offset < 16; offset += 4) {
        pixels[offset] = 0;
        pixels[offset + 1] = 0;
        pixels[offset + 2] = 255;
        pixels[offset + 3] = 255;
    }
    int calls_before = present_calls;
    assert(BitBlt(window_dc, 0, 0, 2, 2, memory, 0, 0, SRCCOPY));
    assert(present_calls > calls_before && surface_pixel(window) == RGB(255, 0, 0));

    for (int offset = 0; offset < 16; offset += 4) {
        pixels[offset] = 0;
        pixels[offset + 1] = 255;
        pixels[offset + 2] = 0;
        pixels[offset + 3] = 255;
    }
    calls_before = present_calls;
    assert(ShowWindow(window, SW_SHOW) == FALSE);
    assert(InvalidateRect(window, nullptr, FALSE));
    assert(UpdateWindow(window));
    pump_messages();
    assert(present_calls > calls_before && surface_pixel(window) == RGB(0, 255, 0));

    assert(SelectObject(memory, initial) == bitmap);
    assert(DeleteObject(bitmap));
    assert(DeleteDC(memory));
    assert(DestroyWindow(window));
    assert(UnregisterClassW(L"Present", nullptr));
    SDL_Quit();
}
'''


class Win32PresentTests(unittest.TestCase):
    def test_initial_bitmap_and_sdl_presentation_paths(self):
        self.assertIsNotNone(CLANGXX, "clang++ is required")
        self.assertIsNotNone(SDL_CONFIG, "sdl2-config is required")
        flags = shlex.split(
            subprocess.check_output([SDL_CONFIG, "--cflags", "--libs"], text=True)
        )
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "present_test.cpp"
            executable = Path(directory) / "present_test"
            source.write_text(PRESENT_TEST, encoding="utf-8")
            build = subprocess.run(
                [
                    CLANGXX, "-std=c++17", "-U__ANDROID__",
                    "-I", str(WIN32_DIR / "include"),
                    "-I", str(WIN32_DIR / "src"),
                    "-include", "cassert", "-include", "win32_internal.h",
                    str(source),
                    str(WIN32_DIR / "src" / "win32_window.cpp"),
                    str(WIN32_DIR / "src" / "win32_text.cpp"),
                    str(WIN32_DIR / "src" / "win32_error.cpp"),
                    str(WIN32_DIR / "src" / "win32_gdi.cpp"),
                    *flags, "-Wl,--wrap=SDL_UpdateWindowSurface", "-o", str(executable),
                ],
                capture_output=True,
                text=True,
                timeout=60,
            )
            self.assertEqual(build.returncode, 0, build.stderr)
            run = subprocess.run(
                [str(executable)],
                env={**os.environ, "SDL_VIDEODRIVER": "dummy"},
                capture_output=True,
                text=True,
                timeout=15,
            )
            self.assertEqual(run.returncode, 0, run.stderr)
