import shutil
import subprocess
import unittest
from pathlib import Path


CLANGXX = shutil.which("clang++")
INCLUDE_DIR = Path(__file__).resolve().parents[1] / "runtime" / "shims" / "win32" / "include"


@unittest.skipUnless(CLANGXX, "clang++ no está disponible")
class Win32HeaderTests(unittest.TestCase):
    def assert_compiles(self, source):
        result = subprocess.run(
            [
                CLANGXX,
                "-std=c++17",
                "-fsyntax-only",
                "-U__ANDROID__",
                "-I",
                str(INCLUDE_DIR),
                "-x",
                "c++",
                "-",
            ],
            input=source,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_windows_x64_layout(self):
        self.assert_compiles(
            '#include "windows.h"\n'
            'static_assert(sizeof(DWORD) == 4);\n'
            'static_assert(sizeof(LONG) == 4);\n'
            'static_assert(sizeof(UINT) == 4);\n'
            'static_assert(sizeof(WCHAR) == 4);\n'
            'static_assert(sizeof(POINT) == 8);\n'
            'static_assert(sizeof(SIZE) == 8);\n'
            'static_assert(sizeof(RECT) == 16);\n'
            'static_assert(sizeof(BITMAPINFOHEADER) == 40);\n'
            'static_assert(sizeof(WAVEFORMATEX) == 18);\n'
            'static_assert(alignof(WAVEFORMATEX) == 2);\n'
            'static_assert(sizeof(WAVEHDR) == 48);\n'
            'static_assert(sizeof(MSG) == 48);\n'
            'static_assert(offsetof(MSG, wParam) == 16);\n'
            'static_assert(offsetof(MSG, lPrivate) == 44);\n'
            'static_assert(sizeof(WNDCLASSW) == 72);\n'
            'static_assert(sizeof(WNDCLASSEXW) == 80);\n'
            'static_assert(sizeof(PAINTSTRUCT) == 72);\n'
            'static_assert(sizeof(BITMAP) == 32);\n'
            'static_assert(sizeof(LOGFONTW) == 156);\n'
            'static_assert(sizeof(TEXTMETRICW) == 68);\n'
            'static_assert(sizeof(GUID) == 16);\n'
            'static_assert(sizeof(LARGE_INTEGER) == 8);\n'
            'static_assert(sizeof(HWND) == 8);\n'
            'static_assert(sizeof(LPARAM) == 8);\n'
        )

    def test_windows_macros(self):
        self.assert_compiles(
            '#define UNICODE\n'
            '#include "windows.h"\n'
            '#include <type_traits>\n'
            'static_assert(std::is_same_v<WCHAR, wchar_t>);\n'
            'static_assert(std::is_same_v<decltype(TEXT("literal")[0]), const wchar_t &>);\n'
            'static_assert(std::is_same_v<decltype(_T("literal")[0]), const wchar_t &>);\n'
            'static_assert(std::is_same_v<decltype(IDC_ARROW), LPWSTR>);\n'
            'static_assert(std::is_same_v<decltype(LOWORD(IDC_ARROW)), WORD>);\n'
            'static_assert(std::is_same_v<decltype(NULL), decltype(nullptr)>);\n'
            'static_assert(RGB(0x12, 0x34, 0x56) == 0x00563412u);\n'
            'static_assert(GetRValue(0x00563412u) == 0x12);\n'
            'static_assert(GetGValue(0x00563412u) == 0x34);\n'
            'static_assert(GetBValue(0x00563412u) == 0x56);\n'
            'static_assert(MAKEWORD(0x12, 0x34) == 0x3412);\n'
            'static_assert(GET_X_LPARAM(MAKELONG(-7, -9)) == -7);\n'
            'static_assert(GET_Y_LPARAM(MAKELONG(-7, -9)) == -9);\n'
        )

    def test_mmsystem_includes_windows_and_declares_winmm(self):
        self.assert_compiles(
            '#include "mmsystem.h"\n'
            '#include "windows.h"\n'
            '#include "mmsystem.h"\n'
            '#include <type_traits>\n'
            'static_assert(sizeof(WNDCLASSW) == 72);\n'
            'using WaveOpen = MMRESULT (*)(LPHWAVEOUT, UINT, LPCWAVEFORMATEX, DWORD_PTR, DWORD_PTR, DWORD);\n'
            'using SetTimer = MMRESULT (*)(UINT, UINT, LPTIMECALLBACK, DWORD_PTR, UINT);\n'
            'using MciSend = MCIERROR (*)(LPCWSTR, LPWSTR, UINT, HWND);\n'
            'static_assert(std::is_same_v<decltype(&waveOutOpen), WaveOpen>);\n'
            'static_assert(std::is_same_v<decltype(&timeSetEvent), SetTimer>);\n'
            'static_assert(std::is_same_v<decltype(&mciSendStringW), MciSend>);\n'
        )


if __name__ == "__main__":
    unittest.main()
