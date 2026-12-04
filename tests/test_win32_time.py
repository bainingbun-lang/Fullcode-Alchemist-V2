import subprocess
import tempfile
import unittest
from pathlib import Path


WIN32_DIR = Path(__file__).resolve().parents[1] / "runtime" / "shims" / "win32"

TIME_TEST = r'''
#include <cassert>
#include <chrono>
#include <cstdint>
#include <thread>

#include "windows.h"

void test_clock_and_sleep() {
    LARGE_INTEGER frequency{};
    assert(QueryPerformanceFrequency(&frequency));
    assert(frequency.QuadPart == 1'000'000'000);
    assert(!QueryPerformanceFrequency(nullptr));

    const auto sleep_started = std::chrono::steady_clock::now();
    const uint64_t extended_before = GetTickCount64();
    const DWORD native_before = GetTickCount();
    LARGE_INTEGER counter_before{};
    assert(QueryPerformanceCounter(&counter_before));
    Sleep(25);
    LARGE_INTEGER counter_after{};
    assert(QueryPerformanceCounter(&counter_after));
    const DWORD native_after = GetTickCount();
    const uint64_t extended_after = GetTickCount64();
    const auto sleep_finished = std::chrono::steady_clock::now();

    const auto slept = std::chrono::duration_cast<std::chrono::milliseconds>(
        sleep_finished - sleep_started).count();
    assert(slept >= 25);
    assert(extended_after >= extended_before);
    assert(extended_after - extended_before >= 25);
    assert(native_after - native_before >= 25);
    assert(counter_after.QuadPart > counter_before.QuadPart);
    assert(counter_after.QuadPart - counter_before.QuadPart >= 25'000'000);
    assert(!QueryPerformanceCounter(nullptr));
}

void test_recursive_critical_section_between_threads() {
    CRITICAL_SECTION section{};
    InitializeCriticalSection(&section);
    int counter = 0;
    auto increment = [&] {
        for (int index = 0; index < 1000; ++index) {
            EnterCriticalSection(&section);
            EnterCriticalSection(&section);
            const int previous = counter;
            std::this_thread::yield();
            counter = previous + 1;
            LeaveCriticalSection(&section);
            LeaveCriticalSection(&section);
        }
    };
    std::thread first(increment);
    std::thread second(increment);
    first.join();
    second.join();
    assert(counter == 2000);
    DeleteCriticalSection(&section);
}

int main() {
    test_clock_and_sleep();
    test_recursive_critical_section_between_threads();
}
'''


class Win32TimeTests(unittest.TestCase):
    def test_clock_sleep_and_recursive_critical_sections(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "time_test.cpp"
            executable = Path(directory) / "time_test"
            source.write_text(TIME_TEST, encoding="utf-8")
            build = subprocess.run(
                [
                    "clang++",
                    "-std=c++17",
                    "-U__ANDROID__",
                    "-pthread",
                    "-I",
                    str(WIN32_DIR / "include"),
                    str(source),
                    str(WIN32_DIR / "src" / "win32_time.cpp"),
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
                capture_output=True,
                text=True,
                timeout=15,
            )
            self.assertEqual(run.returncode, 0, run.stderr)


if __name__ == "__main__":
    unittest.main()
