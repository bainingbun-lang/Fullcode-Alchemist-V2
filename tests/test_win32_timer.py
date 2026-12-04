import subprocess
import tempfile
import unittest
from pathlib import Path
WIN32 = Path(__file__).resolve().parents[1] / "runtime" / "shims" / "win32"
class Win32TimerTests(unittest.TestCase):
    def test_callbacks_cancellation_and_event(self):
        source = r'''
#include <atomic>
#include <cassert>
#include <chrono>
#include <thread>
#include "mmsystem.h"
std::atomic<unsigned> calls{0};
std::atomic<bool> entered{false}, release_callback{false};
void callback(UINT id, UINT, DWORD_PTR user, DWORD_PTR, DWORD_PTR) {
    assert(id && (user == 17 || user == 18));
    ++calls;
    if (user == 18) { entered = true; while (!release_callback) std::this_thread::yield(); }
}
int main() {
    auto once = timeSetEvent(10, 0, callback, 17, TIME_ONESHOT); assert(once && timeSetEvent(0, 0, callback, 17, TIME_ONESHOT) == 0);
    assert(timeSetEvent(5, 0, nullptr, 17, TIME_ONESHOT) == 0);
    for (int i = 0; i < 100 && !calls.load(); ++i) std::this_thread::sleep_for(std::chrono::milliseconds(2));
    assert(calls == 1);
    auto periodic = timeSetEvent(5, 0, callback, 17, TIME_PERIODIC | TIME_KILL_SYNCHRONOUS);
    assert(periodic);
    for (int i = 0; i < 100 && calls < 4; ++i) std::this_thread::sleep_for(std::chrono::milliseconds(2));
    assert(calls >= 4 && timeKillEvent(periodic) == TIMERR_NOERROR);
    auto count = calls.load();
    std::this_thread::sleep_for(std::chrono::milliseconds(20));
    assert(calls == count && timeKillEvent(periodic) == MMSYSERR_INVALPARAM);
    auto active = timeSetEvent(5, 0, callback, 18, TIME_PERIODIC);
    while (!entered) std::this_thread::yield();
    std::thread unblock([] { std::this_thread::sleep_for(std::chrono::milliseconds(20)); release_callback = true; });
    assert(timeKillEvent(active) == TIMERR_NOERROR);
    unblock.join();
    HANDLE event = CreateEventW(nullptr, FALSE, FALSE, nullptr);
    auto event_timer = timeSetEvent(5, 0, reinterpret_cast<LPTIMECALLBACK>(event), 0, TIME_CALLBACK_EVENT_SET | TIME_PERIODIC);
    assert(event_timer && WaitForSingleObject(event, 500) == WAIT_OBJECT_0);
    assert(timeKillEvent(event_timer) == TIMERR_NOERROR);
    CloseHandle(event);
}
'''
        with tempfile.TemporaryDirectory() as directory:
            cpp, exe = Path(directory) / "timer.cpp", Path(directory) / "timer"; cpp.write_text(source, encoding="utf-8")
            build = subprocess.run(["clang++", "-std=c++17", "-U__ANDROID__", "-pthread", "-I", str(WIN32 / "include"), str(cpp), str(WIN32 / "src" / "win32_timer.cpp"), str(WIN32 / "src" / "win32_error.cpp"), "-o", str(exe)], capture_output=True, text=True, timeout=40)
            self.assertEqual(build.returncode, 0, build.stderr)
            run = subprocess.run([str(exe)], capture_output=True, text=True, timeout=5)
            self.assertEqual(run.returncode, 0, run.stderr)
if __name__ == "__main__":
    unittest.main()
