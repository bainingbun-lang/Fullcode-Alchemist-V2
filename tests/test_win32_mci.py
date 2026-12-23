import os
import shlex
import subprocess
import tempfile
import unittest
import wave
from pathlib import Path


WIN32 = Path(__file__).resolve().parents[1] / "runtime/shims/win32"

PROGRAM = r'''
#include "mmsystem.h"
#include <SDL.h>
#include <cassert>
#include <string>

int main() {
    WNDCLASSW window_class{};
    window_class.lpfnWndProc = DefWindowProcW;
    window_class.lpszClassName = L"MCI test";
    assert(RegisterClassW(&window_class));
    auto window = CreateWindowW(L"MCI test", L"", 0, 0, 0, 64, 64, nullptr, nullptr, nullptr, nullptr);
    assert(window);
    auto send = [window](LPCWSTR command) { return mciSendStringW(command, nullptr, 0, window); };
    auto mode = [](LPCWSTR expected) {
        WCHAR result[16];
        assert(!mciSendStringW(L"status BgM MODE", result, 16, nullptr));
        assert(std::wstring(result) == expected);
    };
    auto notification = [window](WPARAM status, LPARAM id) {
        MSG msg{};
        for (int attempt = 0; attempt < 300; ++attempt) {
            if (PeekMessageW(&msg, window, MM_MCINOTIFY, MM_MCINOTIFY, PM_REMOVE)) {
                assert(msg.wParam == status && msg.lParam == id);
                return;
            }
            SDL_Delay(5);
        }
        assert(false);
    };
    assert(send(L"open missing.wav type waveaudio alias bad") == MCIERR_FILE_NOT_FOUND);
    assert(send(L"open broken.wav type waveaudio alias bad") == MCIERR_INVALID_FILE);
    assert(send(L"open test.mid type sequencer alias seq") == MCIERR_DEVICE_NOT_INSTALLED);
    assert(!send(L"OPEN \"Mixed Ñ File.WAV\" TYPE WaveAudio ALIAS BGM"));
    assert(send(L"play BGM from -1") == MCIERR_BAD_INTEGER);
    assert(send(L"play BGM from 2000") == MCIERR_OUTOFRANGE);
    assert(!send(L"set bgm time format samples"));
    assert(!send(L"play bgm from 7000 notify"));
    mode(L"playing");
    notification(MCI_NOTIFY_SUCCESSFUL, 1);
    mode(L"stopped");
    assert(!send(L"seek bgm to start"));
    assert(!send(L"play bgm from 7000 repeat notify"));
    assert(!send(L"play bgm from 7000 repeat notify"));
    notification(MCI_NOTIFY_SUPERSEDED, 1);
    SDL_Delay(350);
    mode(L"playing");
    assert(!send(L"stop bgm"));
    notification(MCI_NOTIFY_ABORTED, 1);
    assert(!send(L"close bgm"));
    assert(send(L"stop bgm") == MCIERR_INVALID_DEVICE_NAME);
    assert(DestroyWindow(window));
}
'''


class Win32MCITest(unittest.TestCase):
    def test_wav_playback_and_notifications(self):
        flags = shlex.split(subprocess.check_output(["pkg-config", "--cflags", "--libs", "sdl2"], text=True))
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with wave.open(str(root / "Mixed Ñ File.WAV"), "wb") as wav:
                wav.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
                wav.writeframes(b"\x20\x00" * 8000)
            (root / "broken.wav").write_bytes(b"invalid WAV")
            program = root / "test.cpp"
            program.write_text(PROGRAM)
            sources = [WIN32 / "src" / f"win32_{name}.cpp" for name in ("mci", "window", "text", "error", "loader")]
            binary = root / "test"
            subprocess.run(["clang++", "-std=c++17", "-pthread", "-I", WIN32 / "include",
                            program, *sources, *flags, "-o", binary], check=True)
            subprocess.run([binary], cwd=root, check=True, timeout=15,
                           env={**os.environ, "SDL_AUDIODRIVER": "dummy", "SDL_VIDEODRIVER": "dummy"})
