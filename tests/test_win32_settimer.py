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
TIMER_TEST = (
    "std::vector<UINT> seen;\n"
    "LRESULT procedure(HWND, UINT message, WPARAM, LPARAM) { seen.push_back(message); return 0; }\n"
    "int callbacks;\n"
    "void timer_callback(HWND window, UINT message, UINT_PTR id, DWORD tick) {\n"
    "    assert(window && message == WM_TIMER && id == 7 && SDL_GetTicks() - tick < 1000);\n"
    "    ++callbacks;\n"
    "}\n"
    "int main() {\n"
    "    SDL_SetMainReady();\n"
    "    auto thread_id = SetTimer(nullptr, 0, 10, nullptr);\n"
    "    assert(thread_id && SetTimer(nullptr, thread_id, 10, nullptr) == thread_id);\n"
    "    auto generated_id = SetTimer(nullptr, 5000, 10, nullptr);\n"
    "    assert(generated_id && generated_id != 5000);\n"
    "    assert(KillTimer(nullptr, generated_id));\n"
    "    SDL_Delay(20);\n"
    "    MSG message{};\n"
    "    assert(PeekMessageW(&message, nullptr, WM_TIMER, WM_TIMER, PM_NOREMOVE));\n"
    "    bool stolen = true;\n"
    "    std::thread reader([&] { MSG other{}; stolen = PeekMessageW(&other, nullptr, WM_TIMER, WM_TIMER, PM_REMOVE); });\n"
    "    reader.join();\n"
    "    assert(!stolen);\n"
    "    assert(PeekMessageW(&message, nullptr, WM_TIMER, WM_TIMER, PM_REMOVE));\n"
    "    assert(KillTimer(nullptr, thread_id));\n"
    "    assert(!KillTimer(nullptr, thread_id));\n"
    "    WNDCLASSW klass{}; klass.lpfnWndProc = procedure; klass.lpszClassName = L\"Timer window\";\n"
    "    assert(RegisterClassW(&klass));\n"
    "    HWND window = CreateWindowExW(0, L\"Timer window\", L\"\", 0, 0, 0, 80, 60, nullptr, nullptr, nullptr, nullptr);\n"
    "    assert(window);\n"
    "    bool cross_thread_set = true;\n"
    "    std::thread set_reader([&] { cross_thread_set = SetTimer(window, 8, 100, nullptr) != 0; });\n"
    "    set_reader.join();\n"
    "    assert(!cross_thread_set);\n"
    "    assert(SetTimer(window, 8, 100, nullptr) == 8);\n"
    "    bool cross_thread_kill = true;\n"
    "    std::thread kill_reader([&] { cross_thread_kill = KillTimer(window, 8) != 0; });\n"
    "    kill_reader.join();\n"
    "    assert(!cross_thread_kill && KillTimer(window, 8));\n"
    "    assert(SetTimer(window, 7, 1, timer_callback) == 7);\n"
    "    SDL_Delay(20);\n"
    "    assert(PeekMessageW(&message, window, WM_TIMER, WM_TIMER, PM_NOREMOVE));\n"
    "    assert(message.wParam == 7 && message.lParam != 0);\n"
    "    assert(KillTimer(window, 7));\n"
    "    assert(PeekMessageW(&message, window, WM_TIMER, WM_TIMER, PM_REMOVE));\n"
    "    DispatchMessageW(&message);\n"
    "    assert(callbacks == 1 && !KillTimer(window, 7));\n"
    "    assert(SetTimer(window, 9, 10, nullptr) == 9);\n"
    "    SDL_Delay(20);\n"
    "    assert(PeekMessageW(&message, window, WM_TIMER, WM_TIMER, PM_REMOVE));\n"
    "    assert(message.wParam == 9 && message.lParam == 0);\n"
    "    DispatchMessageW(&message);\n"
    "    assert(!seen.empty() && seen.back() == WM_TIMER);\n"
    "    assert(KillTimer(window, 9));\n"
    "    assert(SetTimer(window, 11, 10, nullptr) == 11);\n"
    "    SDL_Delay(20);\n"
    "    assert(!PeekMessageW(&message, window, WM_USER, WM_USER, PM_REMOVE));\n"
    "    assert(KillTimer(window, 11));\n"
    "    assert(!PeekMessageW(&message, window, WM_TIMER, WM_TIMER, PM_REMOVE));\n"
    "    assert(SetTimer(window, 12, 10, nullptr) == 12);\n"
    "    assert(GetMessageW(&message, window, WM_TIMER, WM_TIMER));\n"
    "    assert(message.wParam == 12);\n"
    "    DispatchMessageW(&message);\n"
    "    assert(KillTimer(window, 12));\n"
    "    assert(SetTimer(window, 13, 10, nullptr) == 13);\n"
    "    SDL_Delay(20);\n"
    "    assert(SetTimer(window, 13, 200, nullptr) == 13);\n"
    "    assert(!PeekMessageW(&message, window, WM_TIMER, WM_TIMER, PM_REMOVE));\n"
    "    assert(KillTimer(window, 13));\n"
    "    assert(DestroyWindow(window));\n"
    "    assert(!PeekMessageW(&message, window, WM_TIMER, WM_TIMER, PM_REMOVE));\n"
    "    SDL_Quit();\n"
    "}\n"
)


class Win32SetTimerTests(unittest.TestCase):
    def test_thread_and_window_timers(self):
        flags = shlex.split(subprocess.check_output([SDL_CONFIG, "--cflags", "--libs"], text=True))
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "timer_test.cpp"
            executable = Path(directory) / "timer_test"
            source.write_text(TIMER_TEST, encoding="utf-8")
            build = subprocess.run(
                [
                    CLANGXX,
                    "-std=c++17",
                    "-U__ANDROID__",
                    "-include",
                    "cassert",
                    "-include",
                    "vector",
                    "-include",
                    "thread",
                    "-include",
                    str(WIN32_DIR / "src" / "win32_internal.h"),
                    "-I",
                    str(WIN32_DIR / "include"),
                    "-I",
                    str(WIN32_DIR / "src"),
                    str(source),
                    str(WIN32_DIR / "src" / "win32_window.cpp"),
                    str(WIN32_DIR / "src" / "win32_text.cpp"),
                    str(WIN32_DIR / "src" / "win32_error.cpp"),
                    str(WIN32_DIR / "src" / "win32_loader.cpp"),
                    *flags,
                    "-ldl",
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


if __name__ == "__main__":
    unittest.main()
