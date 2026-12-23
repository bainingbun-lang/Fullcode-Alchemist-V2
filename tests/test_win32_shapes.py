import os
import shlex
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.test_win32_gdi import CLANGXX, SDL_CONFIG, WIN32_DIR

PROGRAM = r'''
#include <cassert>
#include <windowsx.h>
#include <windows.h>

int main() {
    SDL_SetMainReady();
    BITMAPINFO info{};
    info.bmiHeader.biSize = sizeof(BITMAPINFOHEADER);
    info.bmiHeader.biWidth = 16;
    info.bmiHeader.biHeight = -16;
    info.bmiHeader.biPlanes = 1;
    info.bmiHeader.biBitCount = 32;
    info.bmiHeader.biCompression = BI_RGB;
    void *bits = nullptr;
    HDC dc = CreateCompatibleDC(nullptr);
    HBITMAP bitmap = CreateDIBSection(nullptr, &info, DIB_RGB_COLORS, &bits, nullptr, 0);
    SelectObject(dc, bitmap);
    const auto red = RGB(255, 0, 0), green = RGB(0, 255, 0), black = RGB(0, 0, 0);
    HBRUSH brush = CreateSolidBrush(green);
    HPEN pen = CreatePen(PS_SOLID, 1, red);
    SelectObject(dc, brush);
    HGDIOBJ previous = SelectObject(dc, pen);
    assert(Rectangle(dc, 1, 1, 6, 6));
    assert(GetPixel(dc, 1, 1) == red && GetPixel(dc, 3, 3) == green && GetPixel(dc, 6, 6) == black);
    assert(Ellipse(dc, 8, 8, 16, 16));
    assert(GetPixel(dc, 8, 8) == black && GetPixel(dc, 12, 12) == green);
    assert(MoveToEx(dc, 0, 7, nullptr) && LineTo(dc, 4, 7));
    assert(GetPixel(dc, 0, 7) == red && GetPixel(dc, 3, 7) == red && GetPixel(dc, 4, 7) == black);
    assert(DeleteObject(pen));
    assert(MoveToEx(dc, 0, 15, nullptr) && LineTo(dc, 4, 15));
    assert(GetPixel(dc, 1, 15) == black);
    assert(previous == GetStockObject(BLACK_PEN));
    char text[1024];
    assert(wsprintfA(text, "%d-%s", 7, "a") == 3);
    SelectPen(dc, GetStockPen(NULL_PEN));
    SelectBrush(dc, GetStockBrush(DC_BRUSH));
    SetDCBrushColor(dc, red);
    RECT area = {0, 0, 16, 16};
    FillRect(dc, &area, GetStockBrush(DC_BRUSH));
    assert(GetPixel(dc, 5, 5) == red);
    HDC veil = CreateCompatibleDC(dc);
    HBITMAP layer = CreateCompatibleBitmap(dc, 16, 16);
    SelectBitmap(veil, layer);
    HBRUSH blue = CreateSolidBrush(RGB(0, 0, 255));
    FillRect(veil, &area, blue);
    BLENDFUNCTION blend = {AC_SRC_OVER, 0, 128, 0};
    assert(AlphaBlend(dc, 0, 0, 16, 16, veil, 0, 0, 16, 16, blend));
    assert(GetPixel(dc, 5, 5) == RGB(127, 0, 128));
    assert(DrawTextW(dc, L"&Ok", -1, &area, DT_CALCRECT) == 16);
    assert(area.right == 16 && area.bottom == 16);
    assert(DrawTextA(dc, "a\nb", -1, &area, DT_LEFT) == 32);
    POINT inside = {0, 0};
    assert(PtInRect(&area, inside) && SetRect(&area, 1, 1, 2, 2) && !PtInRect(&area, inside));
    DeleteDC(veil);
    DeleteObject(layer);
    DeleteObject(blue);
    DeleteDC(dc);
}
'''


ENTRY = r'''
#include <windows.h>

extern "C" int SDL_main(int, char **);

int WINAPI WinMain(HINSTANCE instance, HINSTANCE, LPSTR commandLine, int show) {
    return instance && commandLine && !*commandLine && show == SW_SHOWDEFAULT ? 0 : 2;
}

int main() {
    return SDL_main(0, nullptr);
}
'''


@unittest.skipUnless(CLANGXX and SDL_CONFIG, "Se requieren clang++ y sdl2-config")
class Win32ShapeTests(unittest.TestCase):
    def test_pens_shapes_and_lines(self):
        flags = shlex.split(subprocess.check_output([SDL_CONFIG, "--cflags", "--libs"], text=True))
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "shapes.cpp"
            source.write_text(PROGRAM, encoding="utf-8")
            sources = [WIN32_DIR / "src" / f"win32_{name}.cpp" for name in ("window", "text", "error", "gdi")]
            build = subprocess.run(
                [CLANGXX, "-std=c++17", "-U__ANDROID__", f"-I{WIN32_DIR / 'include'}",
                 f"-I{WIN32_DIR / 'src'}", "-include", "cassert", "-include", "win32_internal.h", str(source),
                 *map(str, sources), *flags, "-o", str(Path(directory) / "shapes")],
                capture_output=True, text=True, timeout=120)
            self.assertEqual(build.returncode, 0, build.stderr[-2000:])
            run = subprocess.run([str(Path(directory) / "shapes")], capture_output=True, text=True, timeout=20,
                                 env={**os.environ, "SDL_VIDEODRIVER": "dummy"})
            self.assertEqual(run.returncode, 0, run.stderr)

    def test_winmain_is_the_entry_point(self):
        flags = shlex.split(subprocess.check_output([SDL_CONFIG, "--cflags", "--libs"], text=True))
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "entry.cpp"
            source.write_text(ENTRY, encoding="utf-8")
            build = subprocess.run(
                [CLANGXX, "-std=c++17", "-U__ANDROID__", f"-I{WIN32_DIR / 'include'}", str(source),
                 *map(str, sorted((WIN32_DIR / "src").glob("*.cpp"))), *flags, "-o", str(Path(directory) / "entry")],
                capture_output=True, text=True, timeout=180)
            self.assertEqual(build.returncode, 0, build.stderr[-2000:])
            run = subprocess.run([str(Path(directory) / "entry")], capture_output=True, text=True, timeout=20)
            self.assertEqual(run.returncode, 0, run.stderr)


if __name__ == "__main__":
    unittest.main()
