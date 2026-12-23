import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


CLANGXX = shutil.which("clang++")
WIN32_DIR = Path(__file__).resolve().parents[1] / "runtime" / "shims" / "win32"


class Win32LoaderTests(unittest.TestCase):
    def test_loader_and_winmm(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "libloadprobe.so.cpp").write_text(r'''#include "windows.h"
extern "C" void observe_constructor(int);
extern "C" int loaded_value() { return 73; }
__attribute__((constructor)) static void on_load() { observe_constructor(GetModuleHandleA("kernel32.dll") != nullptr); }
__attribute__((destructor)) static void on_unload() { observe_constructor(GetModuleHandleW(L"user32.dll") != nullptr); }
''', encoding="utf-8")
            (root / "loader_test.cpp").write_text(r'''
#include <cassert>
#include <chrono>
#include <thread>
#include "windows.h"
#include "mmsystem.h"
int constructor_calls = 0;
extern "C" void observe_constructor(int valid) { assert(valid); ++constructor_calls; }
extern "C" int host_value() { return 19; }
int main(int argc, char **argv) {
    assert(argc == 2);
    assert(GetModuleHandleA(nullptr) == GetModuleHandleW(nullptr));
    auto main_module = GetModuleHandleA(nullptr);
    assert(reinterpret_cast<int (*)()>(GetProcAddress(main_module, "host_value"))() == 19);
    assert(!LoadLibraryA(nullptr) && !LoadLibraryW(nullptr));
    assert(!LoadLibraryA("") && !GetModuleHandleA(""));
    assert(!LoadLibraryA("missing-fca-module.dll"));
    assert(!GetProcAddress(nullptr, "host_value"));
    assert(!GetProcAddress(main_module, "missing_symbol"));
    for (const char *dll : {"winmm.dll", "kernel32", "user32.dll", "gdi32"}) assert(GetModuleHandleA(dll));
    auto winmm = GetModuleHandleW(L"winmm.dll");
    auto get_time = reinterpret_cast<DWORD (*)()>(GetProcAddress(winmm, "timeGetTime"));
    assert(get_time);
    get_time();
    assert(!GetProcAddress(main_module, reinterpret_cast<const char *>(1)));
    auto module = LoadLibraryA(argv[1]);
    assert(module && constructor_calls == 1 && GetModuleHandleA("loadprobe.dll") == module);
    assert(reinterpret_cast<int (*)()>(GetProcAddress(module, "loaded_value"))() == 73);
    auto wide = LoadLibraryW(L"loadprobe");
    assert(wide == module && FreeLibrary(wide));
    assert(FreeLibrary(module) && constructor_calls == 2 && !GetModuleHandleA("loadprobe.dll"));
    assert(timeEndPeriod(1) == 97);
    assert(timeBeginPeriod(0) == 97);
    assert(timeBeginPeriod(1) == 0 && timeBeginPeriod(2) == 0);
    auto before = timeGetTime();
    std::this_thread::sleep_for(std::chrono::milliseconds(3));
    auto after = timeGetTime();
    assert(after >= before + 3);
    assert(timeEndPeriod(1) == 0 && timeEndPeriod(2) == 0);
    assert(timeEndPeriod(1) == 97);
}
''', encoding="utf-8")
            plugin = subprocess.run([CLANGXX, "-std=c++17", "-U__ANDROID__", "-shared", "-fPIC", "-I", str(WIN32_DIR / "include"), str(root / "libloadprobe.so.cpp"), "-o", str(root / "libloadprobe.so")], capture_output=True, text=True, timeout=30)
            self.assertEqual(plugin.returncode, 0, plugin.stderr)
            executable = root / "loader_test"
            build = subprocess.run([CLANGXX, "-std=c++17", "-U__ANDROID__", "-rdynamic", "-I", str(WIN32_DIR / "include"), str(root / "loader_test.cpp"), str(WIN32_DIR / "src" / "win32_loader.cpp"), str(WIN32_DIR / "src" / "win32_text.cpp"), str(WIN32_DIR / "src" / "win32_error.cpp"), str(WIN32_DIR / "src" / "win32_winmm.cpp"), "-ldl", "-o", str(executable)], capture_output=True, text=True, timeout=40)
            self.assertEqual(build.returncode, 0, build.stderr)
            run = subprocess.run([str(executable), "loadprobe"], env={**os.environ, "LD_LIBRARY_PATH": directory}, capture_output=True, text=True, timeout=15)
            self.assertEqual(run.returncode, 0, run.stderr)
