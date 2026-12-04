import subprocess
import tempfile
import unittest
from pathlib import Path


WIN32_DIR = Path(__file__).resolve().parents[1] / "runtime" / "shims" / "win32"

TEXT_TEST = r'''
#include <cassert>
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

#include "windows.h"

void test_wide_conversion() {
    const char utf8[] = u8"Aé 😀";
    const WCHAR expected[] = u"Aé 😀";
    constexpr INT wideCount = 6;
    assert(MultiByteToWideChar(CP_UTF8, 0, utf8, -1, nullptr, 0) == wideCount);
    WCHAR wide[wideCount]{};
    assert(MultiByteToWideChar(CP_UTF8, 0, utf8, -1, wide, wideCount) == wideCount);
    assert(std::char_traits<WCHAR>::compare(wide, expected, wideCount) == 0);
    assert(wide[3] == 0xd83d && wide[4] == 0xde00 && wide[5] == 0);
    assert(MultiByteToWideChar(CP_ACP, 0, utf8, -1, wide, 0) == wideCount);

    WCHAR small[2]{};
    SetLastError(0);
    assert(MultiByteToWideChar(CP_UTF8, 0, utf8, -1, small, 2) == 0);
    assert(GetLastError() == 122);
    const char malformed[] = {'\xc3', '('};
    WCHAR replacement[2]{};
    assert(MultiByteToWideChar(CP_UTF8, 0, malformed, 2, replacement, 2) == 2);
    assert(replacement[0] == 0xfffd && replacement[1] == u'(');
}

void test_narrow_conversion() {
    const char utf8[] = u8"Aé 😀";
    const WCHAR wide[] = u"Aé 😀";
    constexpr INT byteCount = 9;
    assert(WideCharToMultiByte(CP_UTF8, 0, wide, -1, nullptr, 0, nullptr, nullptr) == byteCount);
    char narrow[byteCount]{};
    assert(WideCharToMultiByte(CP_UTF8, 0, wide, -1, narrow, byteCount,
                              nullptr, nullptr) == byteCount);
    assert(std::strcmp(narrow, utf8) == 0);
    assert(WideCharToMultiByte(CP_ACP, 0, wide, -1, narrow, 0,
                              nullptr, nullptr) == byteCount);
    char exact[byteCount - 1]{};
    assert(WideCharToMultiByte(CP_UTF8, 0, wide, 5, exact, sizeof(exact),
                              nullptr, nullptr) == byteCount - 1);
    assert(std::memcmp(exact, utf8, sizeof(exact)) == 0);

    char small[4]{};
    SetLastError(0);
    assert(WideCharToMultiByte(CP_UTF8, 0, wide, -1, small, sizeof(small),
                              nullptr, nullptr) == 0);
    assert(GetLastError() == 122);
    const WCHAR unpaired[] = {0xd800};
    char replacement[3]{};
    assert(WideCharToMultiByte(CP_UTF8, 0, unpaired, 1, replacement, 3,
                              nullptr, nullptr) == 3);
    assert(std::memcmp(replacement, "\xef\xbf\xbd", 3) == 0);
}

void test_unicode_files(const char *directory) {
    const std::string nativePath = std::string(directory) + u8"/á-😀.txt";
    const INT pathSize = MultiByteToWideChar(CP_UTF8, 0, nativePath.c_str(), -1, nullptr, 0);
    std::vector<WCHAR> path(pathSize);
    assert(MultiByteToWideChar(CP_UTF8, 0, nativePath.c_str(), -1,
                              path.data(), pathSize) == pathSize);
    const char payload[] = "contenido";
    FILE *output = _wfopen(path.data(), u"wb");
    assert(output && std::fwrite(payload, 1, sizeof(payload) - 1, output) == sizeof(payload) - 1);
    assert(std::fclose(output) == 0);
    FILE *input = _wfopen(path.data(), u"rb");
    char readback[sizeof(payload)]{};
    assert(input && std::fread(readback, 1, sizeof(payload) - 1, input) == sizeof(payload) - 1);
    assert(std::strcmp(readback, payload) == 0);
    assert(std::fclose(input) == 0);
    assert(DeleteFileW(path.data()));
    assert(!DeleteFileW(path.data()));
}

int main(int argc, char **argv) {
    assert(argc == 2);
    test_wide_conversion();
    test_narrow_conversion();
    test_unicode_files(argv[1]);
}
'''


class Win32TextTests(unittest.TestCase):
    def test_utf_conversions_and_unicode_files(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "text_test.cpp"
            executable = Path(directory) / "text_test"
            source.write_text(TEXT_TEST, encoding="utf-8")
            build = subprocess.run(
                [
                    "clang++", "-std=c++17", "-U__ANDROID__", "-pthread",
                    "-I", str(WIN32_DIR / "include"), str(source),
                    str(WIN32_DIR / "src" / "win32_text.cpp"),
                    str(WIN32_DIR / "src" / "win32_error.cpp"),
                    "-o", str(executable),
                ],
                capture_output=True, text=True, timeout=60,
            )
            self.assertEqual(build.returncode, 0, build.stderr)
            run = subprocess.run(
                [str(executable), directory], capture_output=True, text=True, timeout=15
            )
            self.assertEqual(run.returncode, 0, run.stderr)
