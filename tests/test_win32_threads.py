import subprocess
import tempfile
import unittest
from pathlib import Path


WIN32_DIR = Path(__file__).resolve().parents[1] / "runtime" / "shims" / "win32"

THREADS_TEST = r'''
struct ThreadResult {
    DWORD id = 0;
    DWORD error = 0;
};

DWORD check_thread(LPVOID argument) {
    auto *result = static_cast<ThreadResult *>(argument);
    SetLastError(73);
    result->id = GetCurrentThreadId();
    result->error = GetLastError();
    return 73;
}

DWORD slow_thread(LPVOID argument) {
    auto *result = static_cast<ThreadResult *>(argument);
    result->id = GetCurrentThreadId();
    std::this_thread::sleep_for(std::chrono::milliseconds(100));
    return 19;
}

int main() {
    SetLastError(1234);
    assert(GetLastError() == 1234);
    const DWORD main_id = GetCurrentThreadId();
    assert(main_id != 0);

    ThreadResult result;
    DWORD worker_id = 0;
    HANDLE worker = CreateThread(nullptr, 0, check_thread, &result, 0, &worker_id);
    assert(worker && worker_id != 0 && worker_id != main_id);
    assert(WaitForSingleObject(worker, INFINITE) == WAIT_OBJECT_0);
    assert(result.id == worker_id && result.error == 73);
    assert(GetLastError() == 1234);
    assert(WaitForSingleObject(worker, 0) == WAIT_OBJECT_0);
    assert(CloseHandle(worker));

    ThreadResult slow_result;
    HANDLE slow = CreateThread(nullptr, 0, slow_thread, &slow_result, 0, nullptr);
    assert(slow);
    assert(WaitForSingleObject(slow, 1) == WAIT_TIMEOUT);
    assert(WaitForSingleObject(slow, INFINITE) == WAIT_OBJECT_0);
    assert(slow_result.id != 0 && slow_result.id != main_id);
    assert(CloseHandle(slow));

    assert(!CreateThread(nullptr, 0, nullptr, nullptr, 0, nullptr));
    assert(GetLastError() == 87);
    assert(WaitForSingleObject(nullptr, 0) == 0xFFFFFFFFu);
    assert(GetLastError() == 6);
    assert(!CloseHandle(nullptr));
    assert(GetLastError() == 6);
    OutputDebugStringA("win32-debug-output\n");
}
'''


class Win32ThreadTests(unittest.TestCase):
    def test_threads_waits_errors_and_debug_output(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "threads_test.cpp"
            executable = Path(directory) / "threads_test"
            source.write_text(THREADS_TEST, encoding="utf-8")
            build = subprocess.run(
                [
                    "clang++",
                    "-std=c++17",
                    "-U__ANDROID__",
                    "-I",
                    str(WIN32_DIR / "include"),
                    "-include",
                    "windows.h",
                    "-include",
                    "cassert",
                    "-include",
                    "chrono",
                    "-include",
                    "thread",
                    str(source),
                    str(WIN32_DIR / "src" / "win32_error.cpp"),
                    "-pthread",
                    "-o",
                    str(executable),
                ],
                capture_output=True,
                text=True,
                timeout=60,
            )
            self.assertEqual(build.returncode, 0, build.stderr)
            run = subprocess.run(
                [str(executable)], capture_output=True, text=True, timeout=15
            )
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertIn("win32-debug-output", run.stderr)
