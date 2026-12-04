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

GDI_TEST = r'''
constexpr auto red = RGB(255, 0, 0);
constexpr auto green = RGB(0, 255, 0);
constexpr auto blue = RGB(0, 0, 255);
constexpr auto white = RGB(255, 255, 255);

COLORREF surface_pixel(HWND window, int x, int y) {
    auto *surface = SDL_GetWindowSurface(fca_window(window)->sdl);
    assert(surface && surface->format->BytesPerPixel == 4);
    assert(SDL_LockSurface(surface) == 0);
    auto *row = static_cast<Uint8 *>(surface->pixels) + y * surface->pitch;
    Uint32 pixel;
    SDL_memcpy(&pixel, row + 4 * x, sizeof(pixel));
    SDL_UnlockSurface(surface);
    Uint8 r, g, b;
    SDL_GetRGB(pixel, surface->format, &r, &g, &b);
    return RGB(r, g, b);
}

BITMAPINFO dib_info(int width, int height, WORD bits) {
    BITMAPINFO info{};
    info.bmiHeader.biSize = sizeof(BITMAPINFOHEADER);
    info.bmiHeader.biWidth = width;
    info.bmiHeader.biHeight = height;
    info.bmiHeader.biPlanes = 1;
    info.bmiHeader.biBitCount = bits;
    info.bmiHeader.biCompression = BI_RGB;
    return info;
}

void test_blits(HWND window, HDC dc) {
    BITMAPINFO info = dib_info(2, 2, 32);
    void *bits = nullptr;
    HBITMAP bitmap = CreateDIBSection(dc, &info, DIB_RGB_COLORS, &bits, nullptr, 0);
    assert(bitmap && bits);
    const BYTE pixels[]{255, 0, 0, 33, 255, 255, 255, 44, 0, 0, 255, 55, 0, 255, 0, 66};
    SDL_memcpy(bits, pixels, sizeof(pixels));
    BITMAP description{};
    assert(GetObjectW(bitmap, sizeof(description), &description) == sizeof(description));
    assert(description.bmWidth == 2 && description.bmHeight == 2);
    assert(description.bmWidthBytes == 8 && description.bmBitsPixel == 32);
    assert(description.bmBits == bits);
    assert(GetObjectW(bitmap, 1, &description) == 0);

    HDC memory = CreateCompatibleDC(dc);
    assert(memory);
    HGDIOBJ initial_bitmap = SelectObject(memory, bitmap);
    assert(initial_bitmap);
    assert(GetPixel(memory, 0, 0) == red && GetPixel(memory, 0, 1) == blue);

    assert(StretchDIBits(dc, 0, 0, 4, 4, 0, 0, 2, 2, bits, &info,
                         DIB_RGB_COLORS, SRCCOPY) > 0);
    assert(surface_pixel(window, 1, 1) == red && surface_pixel(window, 2, 1) == green);
    assert(surface_pixel(window, 1, 2) == blue && surface_pixel(window, 2, 2) == white);

    assert(BitBlt(dc, 4, 0, 2, 2, memory, 0, 0, SRCCOPY));
    assert(surface_pixel(window, 4, 0) == red && surface_pixel(window, 5, 1) == white);
    assert(BitBlt(dc, -1, 4, 2, 2, memory, 0, 0, SRCCOPY));
    assert(surface_pixel(window, 0, 4) == green);

    assert(SetStretchBltMode(dc, HALFTONE) != 0);
    assert(SetStretchBltMode(dc, COLORONCOLOR) == HALFTONE);
    assert(StretchBlt(dc, 10, 0, -4, 2, memory, 0, 0, 2, 2, SRCCOPY));
    assert(surface_pixel(window, 6, 0) == green && surface_pixel(window, 9, 0) == red);
    assert(StretchBlt(dc, 10, 4, 2, -2, memory, 0, 0, 2, 2, SRCCOPY));
    assert(surface_pixel(window, 10, 2) == blue && surface_pixel(window, 10, 3) == red);

    BITMAPINFO padded = dib_info(1, -2, 24);
    const BYTE padded_pixels[]{0, 0, 255, 12, 255, 0, 0, 34};
    assert(SetDIBitsToDevice(dc, 12, 0, 1, 2, 0, 0, 0, 2, padded_pixels, &padded,
                             DIB_RGB_COLORS) == 2);
    assert(surface_pixel(window, 12, 0) == red && surface_pixel(window, 12, 1) == blue);
    assert(SetDIBitsToDevice(dc, 13, 0, 1, 2, 0, 0, 1, 1, padded_pixels + 4, &padded,
                             DIB_RGB_COLORS) == 1);
    assert(surface_pixel(window, 13, 1) == blue);
    assert(StretchDIBits(dc, 14, 0, 1, 1, 0, 0, 1, 1, bits, &info,
                         DIB_RGB_COLORS, SRCCOPY) == 1);
    assert(surface_pixel(window, 14, 0) == blue);

    assert(StretchBlt(memory, 2, 0, -2, 2, memory, 0, 0, 2, 2, SRCCOPY));
    assert(GetPixel(memory, 0, 0) == green && GetPixel(memory, 1, 0) == red);
    assert(static_cast<BYTE *>(bits)[15] == 55);

    void *padded_bits = nullptr;
    HBITMAP padded_bitmap = CreateDIBSection(dc, &padded, DIB_RGB_COLORS, &padded_bits, nullptr, 0);
    assert(padded_bitmap && padded_bits && SelectObject(memory, padded_bitmap) == bitmap);
    assert(GetObjectW(padded_bitmap, sizeof(description), &description) == sizeof(description));
    assert(description.bmWidthBytes == 4 && description.bmBitsPixel == 24);
    assert(SetPixel(memory, 0, 1, blue) == blue && static_cast<BYTE *>(padded_bits)[4] == 255);
    assert(SelectObject(memory, bitmap) == padded_bitmap);
    assert(DeleteObject(padded_bitmap));
    assert(SelectObject(memory, initial_bitmap) == bitmap);
    assert(DeleteObject(bitmap));
    assert(GetPixel(memory, 0, 0) == RGB(0, 0, 0));
    assert(DeleteDC(memory));
}

void test_brushes_and_text(HWND window, HDC dc) {
    const RECT rect{0, 6, 32, 24};
    const HBRUSH brush = CreateSolidBrush(blue);
    assert(brush && FillRect(dc, &rect, brush));
    assert(surface_pixel(window, 0, 6) == blue);
    auto hollow = static_cast<HBRUSH>(GetStockObject(5));
    assert(hollow && FillRect(dc, &rect, hollow));
    assert(surface_pixel(window, 0, 6) == blue);
    assert(SetPixel(dc, 0, 6, green) == green && GetPixel(dc, 0, 6) == green);
    assert(surface_pixel(window, 0, 6) == green);
    assert(GetPixel(dc, -1, 0) == static_cast<COLORREF>(-1));
    assert(SelectObject(dc, brush) == GetStockObject(0));
    assert(DeleteObject(brush));
    assert(SelectObject(dc, hollow) == GetStockObject(0));

    HFONT font = CreateFontW(-12, 0, 0, 0, FW_BOLD, 0, 0, 0, 0, 0, 0, 0, 0, L"Test");
    assert(font && SelectObject(dc, font) == GetStockObject(13));
    assert(GetStockObject(13) == GetStockObject(17));
    SIZE extent{};
    assert(GetTextExtentPoint32W(dc, L"Aé", 2, &extent) && extent.cx == 12 && extent.cy == 12);
    assert(SetBkMode(dc, TRANSPARENT) == OPAQUE);
    assert(SetTextColor(dc, red) == RGB(0, 0, 0));
    assert(TextOutW(dc, 1, 7, L"Aé", 2));
    for (int left : {1, 7}) {
        int ink = 0;
        for (int y = 7; y < 19; ++y) {
            for (int x = left; x < left + 6; ++x) {
                const auto pixel = surface_pixel(window, x, y);
                assert(pixel == red || pixel == blue);
                ink += pixel == red;
            }
        }
        assert(ink > 0 && ink < 72);
    }
    assert(SetBkMode(dc, OPAQUE) == TRANSPARENT);
    assert(TextOutW(dc, 13, 7, L" ", 1));
    assert(surface_pixel(window, 13, 7) == RGB(192, 192, 192));
    assert(DeleteObject(font));
    assert(GetTextExtentPoint32W(dc, L"A", 1, &extent) && extent.cx == 8 && extent.cy == 16);
}

int main() {
    SDL_SetMainReady();
    WNDCLASSW definition{};
    definition.lpfnWndProc = DefWindowProcW;
    definition.lpszClassName = L"GDI";
    assert(RegisterClassW(&definition));
    HWND window = CreateWindowExW(0, L"GDI", L"GDI", 0, 0, 0, 32, 24,
                                  nullptr, nullptr, nullptr, nullptr);
    assert(window);
    assert(!GetDC(nullptr));
    HDC dc = GetDC(window);
    PAINTSTRUCT paint{};
    assert(dc && BeginPaint(window, &paint) == dc);
    test_blits(window, dc);
    test_brushes_and_text(window, dc);
    assert(GdiFlush());
    assert(EndPaint(window, &paint));
    assert(ReleaseDC(window, dc) == 1);
    assert(DestroyWindow(window));
    assert(GdiFlush());
    assert(UnregisterClassW(L"GDI", nullptr));
    SDL_Quit();
}
'''


@unittest.skipUnless(CLANGXX and SDL_CONFIG, "Se requieren clang++ y sdl2-config")
class Win32GdiTests(unittest.TestCase):
    def test_software_drawing_on_sdl_window_surface(self):
        flags = shlex.split(
            subprocess.check_output([SDL_CONFIG, "--cflags", "--libs"], text=True)
        )
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "gdi_test.cpp"
            executable = Path(directory) / "gdi_test"
            source.write_text(GDI_TEST, encoding="utf-8")
            build = subprocess.run(
                [
                    CLANGXX,
                    "-std=c++17",
                    "-U__ANDROID__",
                    "-I",
                    str(WIN32_DIR / "include"),
                    "-I",
                    str(WIN32_DIR / "src"),
                    "-include",
                    "cassert",
                    "-include",
                    "win32_internal.h",
                    str(source),
                    str(WIN32_DIR / "src" / "win32_window.cpp"),
                    str(WIN32_DIR / "src" / "win32_text.cpp"),
                    str(WIN32_DIR / "src" / "win32_error.cpp"),
                    str(WIN32_DIR / "src" / "win32_gdi.cpp"),
                    *flags,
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
                env={**os.environ, "SDL_VIDEODRIVER": "dummy"},
                capture_output=True,
                text=True,
                timeout=15,
            )
            self.assertEqual(run.returncode, 0, run.stderr)
