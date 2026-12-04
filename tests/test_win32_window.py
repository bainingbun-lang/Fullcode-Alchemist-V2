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

WINDOW_TEST = r'''
#include <cassert>
#include <string>
#include <vector>

#include "win32_internal.h"

struct Received {
    UINT message;
    WPARAM wparam;
    LPARAM lparam;
};

std::vector<Received> received;
int creation_parameter;

LRESULT procedure(HWND window, UINT message, WPARAM wparam, LPARAM lparam) {
    received.push_back({message, wparam, lparam});
    if (message == WM_CREATE) {
        const auto *creation = reinterpret_cast<LPCREATESTRUCTW>(lparam);
        assert(creation && creation->lpszClass);
        if (std::wstring(creation->lpszClass) == L"Window class") {
            assert(creation->lpCreateParams == &creation_parameter);
            assert(creation->lpszName && std::wstring(creation->lpszName) == L"Prueba ñ");
        } else {
            assert(std::wstring(creation->lpszClass) == L"Extended");
            assert(!creation->lpCreateParams && !creation->lpszName);
        }
    }
    if (message == WM_PAINT) {
        PAINTSTRUCT paint;
        assert(BeginPaint(window, &paint));
        assert(paint.rcPaint.right > 0 && paint.rcPaint.bottom > 0);
        assert(EndPaint(window, &paint));
    }
    if (message == WM_DESTROY) {
        assert(IsWindow(window));
        assert(!DestroyWindow(window));
    }
    return DefWindowProcW(window, message, wparam, lparam);
}

void push(SDL_Event event) {
    assert(SDL_PushEvent(&event) == 1);
}

void window_event(Uint32 id, Uint8 type, int x = 0, int y = 0) {
    SDL_Event event{};
    event.type = SDL_WINDOWEVENT;
    event.window.windowID = id;
    event.window.event = type;
    event.window.data1 = x;
    event.window.data2 = y;
    push(event);
}

void key_event(Uint32 id, Uint32 type, SDL_Keycode key, Uint16 modifiers = KMOD_NONE) {
    SDL_Event event{};
    event.type = type;
    event.key.windowID = id;
    event.key.keysym.sym = key;
    event.key.keysym.mod = modifiers;
    push(event);
}

void button_event(Uint32 id, Uint32 type, Uint8 button) {
    SDL_Event event{};
    event.type = type;
    event.button.windowID = id;
    event.button.button = button;
    event.button.x = 12;
    event.button.y = 34;
    push(event);
}

int main() {
    SDL_SetMainReady();
    assert(GetModuleHandleA(nullptr) == GetModuleHandleW(nullptr));
    assert(GetModuleHandleW(nullptr));
    assert(!CreateWindowExW(0, L"Missing", nullptr, 0, 0, 0, 10, 10,
                            nullptr, nullptr, nullptr, nullptr));

    std::wstring class_name = L"Window class";
    WNDCLASSW definition{};
    definition.lpfnWndProc = procedure;
    definition.lpszClassName = class_name.c_str();
    assert(RegisterClassW(&definition));
    assert(!RegisterClassW(&definition));
    class_name[0] = u'D';

    HWND window = CreateWindowExW(0, L"Window class", L"Prueba ñ", WS_VISIBLE | WS_THICKFRAME,
                                  CW_USEDEFAULT, CW_USEDEFAULT, 320, 240,
                                  nullptr, nullptr, nullptr, &creation_parameter);
    assert(IsWindow(window));
    assert(received.size() == 1 && received[0].message == WM_CREATE);
    auto *record = fca_window(window);
    assert(record && record->sdl);
    const auto id = SDL_GetWindowID(record->sdl);
    assert(SDL_GetWindowFlags(record->sdl) & SDL_WINDOW_HIDDEN);
    assert(SDL_GetWindowFlags(record->sdl) & SDL_WINDOW_RESIZABLE);
    assert(std::string(SDL_GetWindowTitle(record->sdl)) == u8"Prueba ñ");
    assert(SetWindowTextW(window, L"Nuevo 🍊"));
    assert(std::string(SDL_GetWindowTitle(record->sdl)) == u8"Nuevo 🍊");

    RECT rect{};
    assert(GetClientRect(window, &rect) && rect.right == 320 && rect.bottom == 240);
    assert(AdjustWindowRectEx(&rect, WS_THICKFRAME, FALSE, 0) && rect.right == 320);
    assert(MoveWindow(window, 20, 30, 320, 240, FALSE));
    assert(GetWindowRect(window, &rect) && rect.right - rect.left == 320);
    POINT point{12, 34};
    assert(ClientToScreen(window, &point) && point.x == rect.left + 12 && point.y == rect.top + 34);
    assert(ScreenToClient(window, &point) && point.x == 12 && point.y == 34);
    assert(SetWindowLongPtrW(window, GWLP_USERDATA, 27) == 0);
    assert(GetWindowLongPtrW(window, GWLP_USERDATA) == 27);
    assert(GetWindowLongPtrW(window, GWLP_WNDPROC) == reinterpret_cast<INT_PTR>(procedure));
    assert(!UnregisterClassW(L"Window class", nullptr));

    assert(!ShowWindow(window, SW_SHOW));
    assert(ShowWindow(window, SW_HIDE));
    SDL_FlushEvents(SDL_FIRSTEVENT, SDL_LASTEVENT);

    MSG message{};
    assert(InvalidateRect(window, nullptr, FALSE));
    assert(InvalidateRect(window, nullptr, FALSE));
    assert(PeekMessageW(&message, window, WM_PAINT, WM_PAINT, PM_NOREMOVE));
    assert(PeekMessageW(&message, window, WM_PAINT, WM_PAINT, PM_REMOVE));
    assert(!PeekMessageW(&message, window, WM_PAINT, WM_PAINT, PM_REMOVE));
    DispatchMessageW(&message);
    assert(UpdateWindow(window));

    SDL_Event motion{};
    motion.type = SDL_MOUSEMOTION;
    motion.motion.windowID = id;
    motion.motion.x = -7;
    motion.motion.y = 34;
    motion.motion.state = SDL_BUTTON_RMASK;
    push(motion);
    button_event(id, SDL_MOUSEBUTTONDOWN, SDL_BUTTON_LEFT);
    button_event(id, SDL_MOUSEBUTTONUP, SDL_BUTTON_LEFT);
    button_event(id, SDL_MOUSEBUTTONUP, SDL_BUTTON_RIGHT);
    button_event(id, SDL_MOUSEBUTTONDOWN, SDL_BUTTON_MIDDLE);
    button_event(id, SDL_MOUSEBUTTONUP, SDL_BUTTON_MIDDLE);

    key_event(id, SDL_KEYDOWN, SDLK_a, KMOD_LSHIFT);
    SDL_Event wheel{};
    wheel.type = SDL_MOUSEWHEEL;
    wheel.wheel.windowID = id;
    wheel.wheel.y = 2;
    wheel.wheel.direction = SDL_MOUSEWHEEL_FLIPPED;
#if SDL_VERSION_ATLEAST(2, 26, 0)
    wheel.wheel.mouseX = 40;
    wheel.wheel.mouseY = 50;
#endif
    push(wheel);
    key_event(id, SDL_KEYUP, SDLK_a);
    key_event(id, SDL_KEYDOWN, SDLK_KP_0);
    key_event(id, SDL_KEYUP, SDLK_KP_0);
    key_event(id, SDL_KEYDOWN, SDLK_F12);

    SDL_Event text{};
    text.type = SDL_TEXTINPUT;
    text.text.windowID = id;
    SDL_strlcpy(text.text.text, u8"é🍊", sizeof(text.text.text));
    push(text);

    window_event(id, SDL_WINDOWEVENT_SIZE_CHANGED, 400, 300);
    window_event(id, SDL_WINDOWEVENT_FOCUS_GAINED);
    window_event(id, SDL_WINDOWEVENT_FOCUS_LOST);
    window_event(id, SDL_WINDOWEVENT_EXPOSED);
    window_event(id, SDL_WINDOWEVENT_CLOSE);

    assert(PeekMessageW(&message, window, WM_KEYDOWN, WM_KEYDOWN, PM_NOREMOVE));
    assert(message.message == WM_KEYDOWN && message.wParam == VK_A);
    assert(PeekMessageW(&message, window, 0, 0, PM_NOREMOVE));
    assert(message.message == WM_MOUSEMOVE);
    assert(received.size() == 3);

    const std::vector<UINT> expected{
        WM_MOUSEMOVE, WM_LBUTTONDOWN, WM_LBUTTONUP, WM_RBUTTONUP, WM_MBUTTONDOWN,
        WM_MBUTTONUP, WM_KEYDOWN, WM_MOUSEWHEEL, WM_KEYUP, WM_KEYDOWN, WM_KEYUP,
        WM_KEYDOWN, WM_CHAR, WM_CHAR, WM_SIZE, WM_SETFOCUS, WM_ACTIVATE,
        WM_KILLFOCUS, WM_ACTIVATE, WM_PAINT, WM_CLOSE, WM_QUIT,
    };
    for (auto next : expected) {
        const BOOL result = GetMessageW(&message, nullptr, 0, 0);
        assert(message.message == next);
        assert(result == (next != WM_QUIT));
        assert(!TranslateMessage(&message));
        if (next == WM_QUIT) {
            assert(!message.hwnd && message.wParam == 0);
        }
        DispatchMessageW(&message);
    }

    std::vector<UINT> dispatched{WM_CREATE, WM_PAINT, WM_PAINT};
    dispatched.insert(dispatched.end(), expected.begin(), expected.end() - 1);
    dispatched.push_back(WM_DESTROY);
    assert(received.size() == dispatched.size());
    for (size_t index = 0; index < dispatched.size(); ++index) {
        assert(received[index].message == dispatched[index]);
    }
    assert(GET_X_LPARAM(received[3].lparam) == -7 && GET_Y_LPARAM(received[3].lparam) == 34);
    assert(received[3].wparam == MK_RBUTTON);
    assert(received[4].wparam == (MK_LBUTTON | MK_RBUTTON));
    assert(received[5].wparam == MK_RBUTTON && received[6].wparam == 0);
    assert(received[7].wparam == MK_MBUTTON && received[8].wparam == 0);
    assert(received[9].wparam == VK_A && received[11].wparam == VK_A);
    assert(LOWORD(received[10].wparam) == MK_SHIFT);
    assert(static_cast<int16_t>(HIWORD(received[10].wparam)) == -2 * WHEEL_DELTA);
#if SDL_VERSION_ATLEAST(2, 26, 0)
    assert(received[10].lparam == MAKELONG(40, 50));
#endif
    assert(received[12].wparam == VK_NUMPAD0 && received[13].wparam == VK_NUMPAD0);
    assert(received[14].wparam == VK_F12);
    assert(received[15].wparam == L'é' && received[16].wparam == 0x1f34a);
    assert(received[17].wparam == SIZE_RESTORED && received[17].lparam == MAKELONG(400, 300));
    assert(received[19].wparam == WA_ACTIVE && received[21].wparam == WA_INACTIVE);
    assert(!IsWindow(window) && !PostMessageW(window, WM_PAINT, 0, 0));
    assert(UnregisterClassW(L"Window class", nullptr));

    WNDCLASSEXW extended{};
    extended.cbSize = sizeof(extended);
    extended.lpfnWndProc = procedure;
    extended.lpszClassName = L"Extended";
    assert(RegisterClassExW(&extended));
    HWND first = CreateWindowExW(0, L"Extended", nullptr, 0, 0, 0, 100, 100,
                                 nullptr, nullptr, nullptr, nullptr);
    HWND second = CreateWindowExW(0, L"Extended", nullptr, 0, 0, 0, 100, 100,
                                  nullptr, nullptr, nullptr, nullptr);
    assert(IsWindow(first) && IsWindow(second));
    assert(PostMessageW(nullptr, WM_USER, 4, 7));
    assert(GetMessageW(&message, reinterpret_cast<HWND>(-1), 0, 0) == TRUE);
    assert(!message.hwnd && message.message == WM_USER && message.wParam == 4 && message.lParam == 7);
    DispatchMessageW(&message);

    SDL_Event quit{};
    quit.type = SDL_QUIT;
    push(quit);
    assert(GetMessageW(&message, nullptr, 0, 0) == TRUE && message.hwnd == first);
    assert(message.message == WM_CLOSE);
    DispatchMessageW(&message);
    assert(!IsWindow(first) && IsWindow(second));
    assert(GetMessageW(&message, nullptr, 0, 0) == TRUE && message.hwnd == second);
    assert(message.message == WM_CLOSE);
    DispatchMessageW(&message);
    assert(GetMessageW(&message, nullptr, 0, 0) == FALSE && message.message == WM_QUIT);

    PostQuitMessage(42);
    assert(PeekMessageW(&message, nullptr, WM_USER, WM_USER, PM_NOREMOVE));
    assert(message.message == WM_QUIT && message.wParam == 42);
    assert(GetMessageW(&message, nullptr, WM_USER, WM_USER) == FALSE);
    assert(!PeekMessageW(&message, nullptr, 0, 0, PM_REMOVE));
    assert(UnregisterClassW(L"Extended", nullptr));
    SDL_Quit();
}
'''


@unittest.skipUnless(CLANGXX and SDL_CONFIG, "Se requieren clang++ y sdl2-config")
class Win32WindowTests(unittest.TestCase):
    def test_window_message_loop_with_sdl_dummy(self):
        flags = shlex.split(
            subprocess.check_output([SDL_CONFIG, "--cflags", "--libs"], text=True)
        )
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "window_test.cpp"
            executable = Path(directory) / "window_test"
            source.write_text(WINDOW_TEST, encoding="utf-8")
            build = subprocess.run(
                [
                    CLANGXX,
                    "-std=c++17",
                    "-U__ANDROID__",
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
