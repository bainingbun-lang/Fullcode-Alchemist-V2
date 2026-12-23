#include "win32_internal.h"

#include <algorithm>
#include <deque>
#include <iterator>
#include <map>
#include <memory>
#include <mutex>
#include <vector>

namespace {

struct RegisteredClass {
    WNDPROC procedure;
    bool unicode;
    ATOM atom;
};

struct Timer {
    HWND window;
    SDL_threadID owner;
    UINT_PTR id;
    UINT interval;
    TIMERPROC callback;
    Uint64 deadline;
};

struct KeyMapping {
    SDL_Keycode sdl;
    INT vk;
};

constexpr KeyMapping special_keys[] = {
    {SDLK_BACKSPACE, VK_BACK}, {SDLK_TAB, VK_TAB},
    {SDLK_CAPSLOCK, VK_CAPITAL}, {SDLK_LGUI, VK_LWIN}, {SDLK_RGUI, VK_RWIN},
    {SDLK_RETURN, VK_RETURN}, {SDLK_KP_ENTER, VK_RETURN},
    {SDLK_LSHIFT, VK_SHIFT}, {SDLK_RSHIFT, VK_SHIFT},
    {SDLK_LCTRL, VK_CONTROL}, {SDLK_RCTRL, VK_CONTROL},
    {SDLK_LALT, VK_MENU}, {SDLK_RALT, VK_MENU},
    {SDLK_ESCAPE, VK_ESCAPE}, {SDLK_SPACE, VK_SPACE},
    {SDLK_PAGEUP, VK_PRIOR}, {SDLK_PAGEDOWN, VK_NEXT},
    {SDLK_END, VK_END}, {SDLK_HOME, VK_HOME},
    {SDLK_LEFT, VK_LEFT}, {SDLK_UP, VK_UP},
    {SDLK_RIGHT, VK_RIGHT}, {SDLK_DOWN, VK_DOWN},
    {SDLK_INSERT, VK_INSERT}, {SDLK_DELETE, VK_DELETE},
    {SDLK_KP_0, VK_NUMPAD0},
    {SDLK_KP_MULTIPLY, VK_MULTIPLY}, {SDLK_KP_PLUS, VK_ADD},
    {SDLK_KP_COMMA, VK_SEPARATOR}, {SDLK_KP_MINUS, VK_SUBTRACT},
    {SDLK_KP_PERIOD, VK_DECIMAL}, {SDLK_KP_DIVIDE, VK_DIVIDE},
};

std::map<std::wstring, RegisteredClass> classes;
std::vector<std::shared_ptr<FcaWindow>> windows;
struct QueuedMessage : MSG {
    SDL_threadID timer_thread = 0;
};

std::deque<QueuedMessage> messages;
std::vector<Timer> timers;
std::mutex queue_mutex;
UINT_PTR next_thread_timer_id = 1;
ATOM next_atom = 1;
HWND capture = nullptr;
HCURSOR cursor = nullptr;
int cursor_display_count = 0;
Uint32 mouse_buttons = 0;
Uint16 keyboard_modifiers = KMOD_NONE;
POINT mouse_position{};

bool init_video() {
    constexpr Uint32 subsystems = SDL_INIT_VIDEO | SDL_INIT_EVENTS;
    if (SDL_WasInit(subsystems) == subsystems) {
        return true;
    }
    if (SDL_InitSubSystem(subsystems) != 0) {
        return false;
    }
    keyboard_modifiers = SDL_GetModState();
    mouse_buttons = SDL_GetMouseState(nullptr, nullptr);
    return true;
}

HWND handle(FcaWindow *window) {
    return reinterpret_cast<HWND>(window);
}

auto find_window(HWND window) {
    return std::find_if(windows.begin(), windows.end(), [window](const auto &entry) {
        return handle(entry.get()) == window;
    });
}

HWND event_window(Uint32 id) {
    return id ? handle(fca_window_from_sdl(SDL_GetWindowFromID(id))) : nullptr;
}

#ifdef __ANDROID__
bool resize_client(FcaWindow &window, int width, int height) {
    auto *surface = SDL_CreateRGBSurfaceWithFormat(0, width, height, 32, SDL_PIXELFORMAT_RGB888);
    if (!surface) {
        return false;
    }
    window.client_surface.reset(surface);
    window.client_width = width;
    window.client_height = height;
    return true;
}

SDL_Rect window_viewport(const FcaWindow &window) {
    int width, height;
    SDL_GetWindowSize(window.sdl, &width, &height);
    return client_viewport(width, height, window.client_width, window.client_height);
}
#endif

std::string to_utf8(const std::wstring &text) {
    const INT size = WideCharToMultiByte(CP_UTF8, 0, text.c_str(), -1, nullptr, 0, nullptr, nullptr);
    if (size <= 0) {
        return {};
    }
    std::string converted(static_cast<size_t>(size), '\0');
    if (!WideCharToMultiByte(CP_UTF8, 0, text.c_str(), -1, converted.data(), size, nullptr, nullptr)) {
        return {};
    }
    converted.pop_back();
    return converted;
}

QueuedMessage make_message(HWND window, UINT message, WPARAM wparam, LPARAM lparam,
                            SDL_threadID timer_thread = 0) {
    return {{window, message, wparam, lparam, SDL_GetTicks(), mouse_position, 0}, timer_thread};
}

bool read_message(LPMSG result, HWND window, UINT min, UINT max, bool remove) {
    std::lock_guard<std::mutex> lock(queue_mutex);
    const HWND thread_only = reinterpret_cast<HWND>(-1);
    const SDL_threadID current_thread = SDL_ThreadID();
    const auto matches = [=](const QueuedMessage &message) {
        return message.message == WM_QUIT ||
               ((!message.timer_thread || message.timer_thread == current_thread) &&
                (!window || (window == thread_only ? !message.hwnd : window == message.hwnd)) &&
                ((!min && !max) || (message.message >= min && message.message <= max)));
    };
    auto entry = std::find_if(messages.begin(), messages.end(), matches);
    if (entry == messages.end()) {
        const Uint64 now = SDL_GetTicks64();
        auto timer = timers.end();
        const bool message_matches = (!min && !max) || (WM_TIMER >= min && WM_TIMER <= max);
        for (auto candidate = timers.begin(); candidate != timers.end(); ++candidate) {
            const bool window_matches = !window ||
                (window == thread_only ? !candidate->window : window == candidate->window);
            if (candidate->owner == current_thread && candidate->deadline <= now &&
                window_matches && message_matches &&
                (timer == timers.end() || candidate->deadline < timer->deadline)) {
                timer = candidate;
            }
        }
        if (timer != timers.end()) {
            timer->deadline = now + timer->interval;
            messages.push_back(make_message(timer->window, WM_TIMER, timer->id,
                                            reinterpret_cast<LPARAM>(timer->callback), timer->owner));
            entry = std::prev(messages.end());
        }
    }
    if (entry == messages.end()) {
        return false;
    }
    *result = *entry;
    if (remove) {
        messages.erase(entry);
    }
    return true;
}

void clear_paint(HWND window) {
    std::lock_guard<std::mutex> lock(queue_mutex);
    messages.erase(std::remove_if(messages.begin(), messages.end(), [window](const MSG &message) {
        return message.hwnd == window && message.message == WM_PAINT;
    }), messages.end());
}

INT virtual_key(SDL_Keycode key) {
    if (key >= SDLK_a && key <= SDLK_z) {
        return VK_A + key - SDLK_a;
    }
    if (key >= SDLK_0 && key <= SDLK_9) {
        return VK_0 + key - SDLK_0;
    }
    if (key >= SDLK_F1 && key <= SDLK_F12) {
        return VK_F1 + key - SDLK_F1;
    }
    if (key >= SDLK_KP_1 && key <= SDLK_KP_9) {
        return VK_NUMPAD1 + key - SDLK_KP_1;
    }
    const auto entry = std::find_if(std::begin(special_keys), std::end(special_keys),
                                    [key](const KeyMapping &mapping) { return mapping.sdl == key; });
    return entry == std::end(special_keys) ? 0 : entry->vk;
}

WPARAM mouse_keys() {
    WPARAM keys = 0;
    if (mouse_buttons & SDL_BUTTON_LMASK) keys |= MK_LBUTTON;
    if (mouse_buttons & SDL_BUTTON_RMASK) keys |= MK_RBUTTON;
    if (mouse_buttons & SDL_BUTTON_MMASK) keys |= MK_MBUTTON;
    if (keyboard_modifiers & KMOD_SHIFT) keys |= MK_SHIFT;
    if (keyboard_modifiers & KMOD_CTRL) keys |= MK_CONTROL;
    return keys;
}

void post_mouse(Uint32 id, UINT message, int x, int y, int wheel_delta = 0) {
    const HWND source = event_window(id);
    const HWND target = capture ? capture : source;
    if (!target) {
        return;
    }
    POINT point{x, y};
#ifdef __ANDROID__
    const auto *entry = fca_window(source ? source : target);
    if (!entry) {
        return;
    }
    int left, top;
    SDL_GetWindowPosition(entry->sdl, &left, &top);
    const POINT screen{x + left, y + top};
    point = screen;
    if (message != WM_MOUSEWHEEL && !ScreenToClient(target, &point)) {
        return;
    }
#else
    if (source && source != target && ClientToScreen(source, &point)) {
        ScreenToClient(target, &point);
    }
    const POINT screen = point;
#endif
    {
        std::lock_guard<std::mutex> lock(queue_mutex);
        mouse_position = screen;
    }
    PostMessageW(target, message, static_cast<DWORD>(MAKELONG(mouse_keys(), wheel_delta)),
                 MAKELONG(point.x, point.y));
}

void handle_mouse_button(const SDL_MouseButtonEvent &event, bool down) {
    UINT message;
    switch (event.button) {
        case SDL_BUTTON_LEFT: message = down ? WM_LBUTTONDOWN : WM_LBUTTONUP; break;
        case SDL_BUTTON_RIGHT: message = down ? WM_RBUTTONDOWN : WM_RBUTTONUP; break;
        case SDL_BUTTON_MIDDLE: message = down ? WM_MBUTTONDOWN : WM_MBUTTONUP; break;
        default: return;
    }
    const Uint32 mask = SDL_BUTTON(event.button);
    if (down) {
        mouse_buttons |= mask;
    } else {
        mouse_buttons &= ~mask;
    }
    post_mouse(event.windowID, message, event.x, event.y);
}

void handle_mouse_wheel(const SDL_MouseWheelEvent &event) {
    const auto ticks = event.direction == SDL_MOUSEWHEEL_FLIPPED
        ? -static_cast<int64_t>(event.y) : event.y;
    const int delta = static_cast<int>(std::clamp<int64_t>(ticks * WHEEL_DELTA, -32768, 32767));
    if (delta == 0) {
        return;
    }
#if SDL_VERSION_ATLEAST(2, 26, 0)
    post_mouse(event.windowID, WM_MOUSEWHEEL, event.mouseX, event.mouseY, delta);
#else
    int x, y;
    SDL_GetMouseState(&x, &y);
    post_mouse(event.windowID, WM_MOUSEWHEEL, x, y, delta);
#endif
}

void post_text(const SDL_TextInputEvent &event) {
    const HWND window = event_window(event.windowID);
    const auto *entry = fca_window(window);
    if (!entry) {
        return;
    }
    if (!entry->unicode) {
        for (const unsigned char *byte = reinterpret_cast<const unsigned char *>(event.text); *byte; ++byte) {
            PostMessageA(window, WM_CHAR, *byte, 0);
        }
        return;
    }
    for (WCHAR character : fca_wide_from_utf8(event.text, std::char_traits<char>::length(event.text))) {
        PostMessageW(window, WM_CHAR, static_cast<WPARAM>(character), 0);
    }
}

void handle_window_event(const SDL_WindowEvent &event) {
    const HWND window = event_window(event.windowID);
    auto *entry = fca_window(window);
    if (!entry) {
        return;
    }

    switch (event.event) {
        case SDL_WINDOWEVENT_CLOSE:
            PostMessageW(window, WM_CLOSE, 0, 0);
            break;
#ifdef __ANDROID__
        case SDL_WINDOWEVENT_RESIZED:
        case SDL_WINDOWEVENT_SIZE_CHANGED:
        case SDL_WINDOWEVENT_EXPOSED:
            if (!fca_present_window(*entry)) {
                SDL_LogError(SDL_LOG_CATEGORY_VIDEO, "%s", SDL_GetError());
            }
            InvalidateRect(window, nullptr, FALSE);
            break;
#else
        case SDL_WINDOWEVENT_RESIZED:
        case SDL_WINDOWEVENT_SIZE_CHANGED: {
            const bool changed = entry->client_width != event.data1 || entry->client_height != event.data2;
            entry->client_width = event.data1;
            entry->client_height = event.data2;
            if (changed) {
                PostMessageW(window, WM_SIZE, SIZE_RESTORED, MAKELONG(event.data1, event.data2));
            }
            break;
        }
        case SDL_WINDOWEVENT_EXPOSED:
            InvalidateRect(window, nullptr, FALSE);
            break;
#endif
        case SDL_WINDOWEVENT_FOCUS_GAINED:
            PostMessageW(window, WM_SETFOCUS, 0, 0);
            PostMessageW(window, WM_ACTIVATE, WA_ACTIVE, 0);
            break;
        case SDL_WINDOWEVENT_FOCUS_LOST:
            PostMessageW(window, WM_KILLFOCUS, 0, 0);
            PostMessageW(window, WM_ACTIVATE, WA_INACTIVE, 0);
            break;
        case SDL_WINDOWEVENT_SHOWN:
        case SDL_WINDOWEVENT_HIDDEN:
            entry->visible = (SDL_GetWindowFlags(entry->sdl) & SDL_WINDOW_SHOWN) != 0;
            break;
        default:
            break;
    }
}

void handle_event(const SDL_Event &event) {
    switch (event.type) {
        case SDL_QUIT: {
            std::lock_guard<std::mutex> lock(queue_mutex);
            for (const auto &window : windows) {
                messages.push_back(make_message(handle(window.get()), WM_CLOSE, 0, 0));
            }
            if (windows.empty()) {
                messages.push_back(make_message(nullptr, WM_QUIT, 0, 0));
            }
            break;
        }
        case SDL_WINDOWEVENT:
            handle_window_event(event.window);
            break;
        case SDL_MOUSEMOTION:
            mouse_buttons = event.motion.state;
            post_mouse(event.motion.windowID, WM_MOUSEMOVE, event.motion.x, event.motion.y);
            break;
        case SDL_MOUSEBUTTONDOWN:
        case SDL_MOUSEBUTTONUP:
            handle_mouse_button(event.button, event.type == SDL_MOUSEBUTTONDOWN);
            break;
        case SDL_MOUSEWHEEL:
            handle_mouse_wheel(event.wheel);
            break;
        case SDL_KEYDOWN:
        case SDL_KEYUP: {
            const HWND window = event_window(event.key.windowID);
            keyboard_modifiers = event.key.keysym.mod;
            const INT key = virtual_key(event.key.keysym.sym);
            if (window && key) {
                const bool up = event.type == SDL_KEYUP;
                const LPARAM flags = up ? static_cast<LPARAM>(0xc0000001u)
                                        : (event.key.repeat ? 0x40000001 : 1);
                PostMessageW(window, up ? WM_KEYUP : WM_KEYDOWN, key, flags);
            }
            break;
        }
        case SDL_TEXTINPUT:
            post_text(event.text);
            break;
        default:
            break;
    }
}

void pump_events() {
    if (!init_video()) {
        return;
    }
    SDL_Event event;
    while (SDL_PollEvent(&event)) {
        handle_event(event);
    }
}

bool key_pressed(INT key) {
    switch (key) {
        case VK_LBUTTON: return SDL_GetMouseState(nullptr, nullptr) & SDL_BUTTON_LMASK;
        case VK_RBUTTON: return SDL_GetMouseState(nullptr, nullptr) & SDL_BUTTON_RMASK;
        case VK_MBUTTON: return SDL_GetMouseState(nullptr, nullptr) & SDL_BUTTON_MMASK;
    }

    int count;
    const Uint8 *state = SDL_GetKeyboardState(&count);
    for (int index = SDL_SCANCODE_UNKNOWN + 1; index < count; ++index) {
        if (state[index] && virtual_key(SDL_GetKeyFromScancode(static_cast<SDL_Scancode>(index))) == key) {
            return true;
        }
    }
    return false;
}

}

FcaWindow *fca_window(HWND window) {
    std::lock_guard<std::mutex> lock(queue_mutex);
    const auto entry = find_window(window);
    return entry == windows.end() ? nullptr : entry->get();
}

FcaWindow *fca_window_from_sdl(SDL_Window *sdl) {
    std::lock_guard<std::mutex> lock(queue_mutex);
    const auto entry = std::find_if(windows.begin(), windows.end(), [sdl](const auto &window) {
        return window->sdl == sdl;
    });
    return entry == windows.end() ? nullptr : entry->get();
}

#ifdef __ANDROID__
bool fca_present_window(FcaWindow &window) {
    auto *screen = SDL_GetWindowSurface(window.sdl);
    if (!screen) {
        return false;
    }
    auto viewport = client_viewport(screen->w, screen->h, window.client_width, window.client_height);
    return SDL_FillRect(screen, nullptr, SDL_MapRGB(screen->format, 0, 0, 0)) == 0
        && SDL_BlitScaled(window.client_surface.get(), nullptr, screen, &viewport) == 0
        && SDL_UpdateWindowSurface(window.sdl) == 0;
}
#endif

extern "C" {

static ATOM register_class(const std::wstring &name, WNDPROC procedure, bool unicode) {
    if (name.empty() || !procedure || next_atom == 0) {
        return 0;
    }
    if (!classes.try_emplace(name, RegisteredClass{procedure, unicode, next_atom}).second) {
        return 0;
    }
    return next_atom++;
}

static std::wstring wide_text(LPCSTR text) {
    return text ? fca_wide_from_utf8(text, std::char_traits<char>::length(text)) : std::wstring{};
}

ATOM RegisterClassW(const WNDCLASSW *wnd_class) {
    return wnd_class && reinterpret_cast<ULONG_PTR>(wnd_class->lpszClassName) > 0xffff
        ? register_class(wnd_class->lpszClassName, wnd_class->lpfnWndProc, true) : 0;
}

ATOM RegisterClassA(const WNDCLASSA *wnd_class) {
    return wnd_class && reinterpret_cast<ULONG_PTR>(wnd_class->lpszClassName) > 0xffff
        ? register_class(wide_text(wnd_class->lpszClassName), wnd_class->lpfnWndProc, false) : 0;
}

ATOM RegisterClassExW(const WNDCLASSEXW *wnd_class) {
    return wnd_class && wnd_class->cbSize == sizeof(*wnd_class) &&
           reinterpret_cast<ULONG_PTR>(wnd_class->lpszClassName) > 0xffff
        ? register_class(wnd_class->lpszClassName, wnd_class->lpfnWndProc, true) : 0;
}

ATOM RegisterClassExA(const WNDCLASSEXA *wnd_class) {
    return wnd_class && wnd_class->cbSize == sizeof(*wnd_class) &&
           reinterpret_cast<ULONG_PTR>(wnd_class->lpszClassName) > 0xffff
        ? register_class(wide_text(wnd_class->lpszClassName), wnd_class->lpfnWndProc, false) : 0;
}

BOOL UnregisterClassW(LPCWSTR class_name, HINSTANCE) {
    if (reinterpret_cast<ULONG_PTR>(class_name) <= 0xffff) {
        return FALSE;
    }
    std::lock_guard<std::mutex> lock(queue_mutex);
    const bool in_use = std::any_of(windows.begin(), windows.end(), [class_name](const auto &window) {
        return window->class_name == class_name;
    });
    return !in_use && classes.erase(class_name) != 0;
}

BOOL UnregisterClassA(LPCSTR class_name, HINSTANCE instance) {
    return reinterpret_cast<ULONG_PTR>(class_name) > 0xffff
        ? UnregisterClassW(wide_text(class_name).c_str(), instance) : FALSE;
}

HWND CreateWindowExW(DWORD ex_style, LPCWSTR class_name, LPCWSTR window_name, DWORD style,
                     INT x, INT y, INT width, INT height, HWND parent, HMENU menu,
                     HINSTANCE instance, LPVOID param) {
    if (reinterpret_cast<ULONG_PTR>(class_name) <= 0xffff) {
        return nullptr;
    }
    const auto registered = classes.find(class_name);
    if (registered == classes.end() || !init_video()) {
        return nullptr;
    }

    auto entry = std::make_shared<FcaWindow>();
    entry->class_name = class_name;
    entry->owner = SDL_ThreadID();
    entry->title = window_name ? window_name : L"";
    entry->style = style;
    entry->procedure = registered->second.procedure;
    entry->unicode = registered->second.unicode;
    CREATESTRUCTW creation{param, instance, menu, parent, height, width, y, x,
                           static_cast<LONG>(style), window_name, class_name, ex_style};

    if (width == CW_USEDEFAULT || height == CW_USEDEFAULT) {
        SDL_Rect display{};
        if (SDL_GetDisplayUsableBounds(0, &display) != 0) {
            return nullptr;
        }
        if (width == CW_USEDEFAULT) width = display.w;
        if (height == CW_USEDEFAULT) height = display.h;
    }
    if (x == CW_USEDEFAULT) x = SDL_WINDOWPOS_UNDEFINED;
    if (y == CW_USEDEFAULT) y = SDL_WINDOWPOS_UNDEFINED;
    Uint32 flags = SDL_WINDOW_HIDDEN;
    if (style & (WS_THICKFRAME | WS_MAXIMIZEBOX)) {
        flags |= SDL_WINDOW_RESIZABLE;
    }
    entry->sdl = SDL_CreateWindow(to_utf8(entry->title).c_str(), x, y, width, height, flags);
    if (!entry->sdl) {
        return nullptr;
    }
#ifdef __ANDROID__
    if (!resize_client(*entry, std::max(1, width), std::max(1, height))
        || SDL_SetWindowFullscreen(entry->sdl, SDL_WINDOW_FULLSCREEN_DESKTOP) != 0) {
        SDL_DestroyWindow(entry->sdl);
        return nullptr;
    }
#else
    SDL_GetWindowSize(entry->sdl, &entry->client_width, &entry->client_height);
#endif

    const HWND window = handle(entry.get());
    {
        std::lock_guard<std::mutex> lock(queue_mutex);
        windows.push_back(entry);
    }
    LRESULT created;
    if (entry->unicode) {
        created = SendMessageW(window, WM_CREATE, 0, reinterpret_cast<LPARAM>(&creation));
    } else {
        const auto title = to_utf8(entry->title);
        const auto name = to_utf8(entry->class_name);
        CREATESTRUCTA ansi_creation{param, instance, menu, parent, creation.cy, creation.cx, creation.y,
                                    creation.x, creation.style, window_name ? title.c_str() : nullptr,
                                    name.c_str(), ex_style};
        created = SendMessageA(window, WM_CREATE, 0, reinterpret_cast<LPARAM>(&ansi_creation));
    }
    if (created == -1) {
        DestroyWindow(window);
        return nullptr;
    }
    return IsWindow(window) ? window : nullptr;
}

HWND CreateWindowExA(DWORD ex_style, LPCSTR class_name, LPCSTR window_name, DWORD style,
                     INT x, INT y, INT width, INT height, HWND parent, HMENU menu,
                     HINSTANCE instance, LPVOID param) {
    if (reinterpret_cast<ULONG_PTR>(class_name) <= 0xffff) {
        return nullptr;
    }
    const auto title = wide_text(window_name);
    return CreateWindowExW(ex_style, wide_text(class_name).c_str(), window_name ? title.c_str() : nullptr,
                           style, x, y, width, height, parent, menu, instance, param);
}

LRESULT DefWindowProcW(HWND window, UINT message, WPARAM, LPARAM) {
    if (message == WM_CLOSE && DestroyWindow(window) && windows.empty()) {
        PostQuitMessage(0);
    }
    return 0;
}

BOOL ShowWindow(HWND window, INT command_show) {
    auto *entry = fca_window(window);
    if (!entry) {
        return FALSE;
    }

    const bool was_visible = entry->visible;
    switch (command_show) {
        case SW_HIDE:
            SDL_HideWindow(entry->sdl);
            entry->visible = false;
            return was_visible;
        case SW_MAXIMIZE:
            SDL_MaximizeWindow(entry->sdl);
            break;
        case SW_SHOWMINIMIZED:
        case SW_MINIMIZE:
        case SW_SHOWMINNOACTIVE:
        case SW_FORCEMINIMIZE:
            SDL_MinimizeWindow(entry->sdl);
            break;
        case SW_RESTORE:
        case SW_SHOWNORMAL:
            SDL_RestoreWindow(entry->sdl);
            break;
        case SW_SHOW:
        case SW_SHOWNOACTIVATE:
        case SW_SHOWNA:
        case SW_SHOWDEFAULT:
            break;
        default:
            return was_visible;
    }
    SDL_ShowWindow(entry->sdl);
    entry->visible = true;
    return was_visible;
}

BOOL UpdateWindow(HWND window) {
    if (!IsWindow(window)) {
        return FALSE;
    }
    clear_paint(window);
    SendMessageW(window, WM_PAINT, 0, 0);
    return TRUE;
}

BOOL DestroyWindow(HWND window) {
    auto *entry = fca_window(window);
    if (!entry || entry->destroying) {
        return FALSE;
    }
    entry->destroying = true;
    SendMessageW(window, WM_DESTROY, 0, 0);
    if (capture == window) {
        ReleaseCapture();
    }
    SDL_DestroyWindow(entry->sdl);
    std::lock_guard<std::mutex> lock(queue_mutex);
    windows.erase(find_window(window));
    messages.erase(std::remove_if(messages.begin(), messages.end(), [window](const MSG &message) {
        return message.hwnd == window;
    }), messages.end());
    timers.erase(std::remove_if(timers.begin(), timers.end(), [window](const Timer &timer) {
        return timer.window == window;
    }), timers.end());
    return TRUE;
}

void PostQuitMessage(INT exit_code) {
    PostMessageW(nullptr, WM_QUIT, static_cast<WPARAM>(exit_code), 0);
}

BOOL PeekMessageW(LPMSG message, HWND window, UINT min_filter, UINT max_filter, UINT remove) {
    if (!message) {
        return FALSE;
    }
    pump_events();
    return read_message(message, window, min_filter, max_filter, remove & PM_REMOVE);
}

BOOL GetMessageW(LPMSG message, HWND window, UINT min_filter, UINT max_filter) {
    if (!message || (window && window != reinterpret_cast<HWND>(-1) && !IsWindow(window))) {
        return -1;
    }
    pump_events();
    while (!read_message(message, window, min_filter, max_filter, true)) {
        if (!init_video()) {
            return -1;
        }
        SDL_Event event;
        if (SDL_WaitEventTimeout(&event, 16)) {
            handle_event(event);
            pump_events();
        }
    }
    return message->message != WM_QUIT;
}

BOOL TranslateMessage(const MSG *) {
    return FALSE;
}

LRESULT DispatchMessageW(const MSG *message) {
    if (!message || message->message == WM_QUIT) {
        return 0;
    }
    if (message->message == WM_TIMER && message->lParam) {
        auto callback = reinterpret_cast<TIMERPROC>(message->lParam);
        callback(message->hwnd, WM_TIMER, static_cast<UINT_PTR>(message->wParam), SDL_GetTicks());
        return 0;
    }
    return SendMessageW(message->hwnd, message->message, message->wParam, message->lParam);
}


namespace fca_win32 {
UINT_PTR (SetTimer)(HWND window, UINT_PTR id, UINT interval, TIMERPROC callback) {
    std::lock_guard<std::mutex> lock(queue_mutex);
    const SDL_threadID owner = SDL_ThreadID();
    const auto window_entry = window ? find_window(window) : windows.end();
    if (window && (window_entry == windows.end() || (*window_entry)->owner != owner)) {
        return 0;
    }
    if (window && id == 0) {
        return 0;
    }
    auto existing = std::find_if(timers.begin(), timers.end(), [=](const Timer &timer) {
        return timer.owner == owner && timer.window == window && timer.id == id;
    });
    if (!window && existing == timers.end()) {
        const UINT_PTR first_id = next_thread_timer_id;
        do {
            id = next_thread_timer_id++;
            if (!next_thread_timer_id) {
                next_thread_timer_id = 1;
            }
            existing = std::find_if(timers.begin(), timers.end(), [=](const Timer &timer) {
                return timer.owner == owner && !timer.window && timer.id == id;
            });
        } while (existing != timers.end() && next_thread_timer_id != first_id);
        if (existing != timers.end()) {
            return 0;
        }
    }
    const auto bounded_interval = std::clamp<uint64_t>(interval, 10, 0x7fffffff);
    Timer timer{window, owner, id, static_cast<UINT>(bounded_interval), callback,
                SDL_GetTicks64() + bounded_interval};
    if (existing == timers.end()) {
        timers.push_back(timer);
    } else {
        *existing = timer;
    }
    return id;
}

}

BOOL KillTimer(HWND window, UINT_PTR id) {
    std::lock_guard<std::mutex> lock(queue_mutex);
    const SDL_threadID owner = SDL_ThreadID();
    const auto timer = std::find_if(timers.begin(), timers.end(), [=](const Timer &item) {
        return item.owner == owner && item.window == window && item.id == id;
    });
    if (timer == timers.end()) {
        return FALSE;
    }
    timers.erase(timer);
    return TRUE;
}

BOOL PostMessageW(HWND window, UINT message, WPARAM wparam, LPARAM lparam) {
    std::lock_guard<std::mutex> lock(queue_mutex);
    if (window && find_window(window) == windows.end()) {
        return FALSE;
    }
    messages.push_back(make_message(window, message, wparam, lparam));
    return TRUE;
}

LRESULT SendMessageW(HWND window, UINT message, WPARAM wparam, LPARAM lparam) {
    auto *entry = fca_window(window);
    return entry ? entry->procedure(window, message, wparam, lparam) : 0;
}

BOOL SetWindowTextW(HWND window, LPCWSTR text) {
    auto *entry = fca_window(window);
    if (!entry) {
        return FALSE;
    }
    entry->title = text ? text : L"";
    SDL_SetWindowTitle(entry->sdl, to_utf8(entry->title).c_str());
    return TRUE;
}

BOOL GetClientRect(HWND window, LPRECT rect) {
    auto *entry = fca_window(window);
    if (!entry || !rect) {
        return FALSE;
    }
    *rect = {0, 0, entry->client_width, entry->client_height};
    return TRUE;
}

BOOL GetWindowRect(HWND window, LPRECT rect) {
    auto *entry = fca_window(window);
    if (!entry || !rect) {
        return FALSE;
    }
    int x, y;
    SDL_GetWindowPosition(entry->sdl, &x, &y);
#ifdef __ANDROID__
    const auto viewport = window_viewport(*entry);
    x += viewport.x;
    y += viewport.y;
    *rect = {x, y, x + viewport.w, y + viewport.h};
#else
    *rect = {x, y, x + entry->client_width, y + entry->client_height};
#endif
    return TRUE;
}

BOOL AdjustWindowRect(LPRECT rect, DWORD, BOOL) {
    return rect != nullptr;
}

BOOL AdjustWindowRectEx(LPRECT rect, DWORD style, BOOL has_menu, DWORD) {
    return AdjustWindowRect(rect, style, has_menu);
}

BOOL SetWindowPos(HWND window, HWND, INT x, INT y, INT width, INT height, UINT flags) {
    auto *entry = fca_window(window);
    if (!entry || (!(flags & SWP_NOSIZE) && (width <= 0 || height <= 0))) {
        return FALSE;
    }
#ifdef __ANDROID__
    (void)x;
    (void)y;
#else
    if (!(flags & SWP_NOMOVE)) {
        SDL_SetWindowPosition(entry->sdl, x, y);
    }
#endif
    if (!(flags & SWP_NOSIZE)) {
#ifndef __ANDROID__
        SDL_SetWindowSize(entry->sdl, width, height);
        SDL_GetWindowSize(entry->sdl, &width, &height);
#endif
        if (entry->client_width != width || entry->client_height != height) {
#ifdef __ANDROID__
            if (!resize_client(*entry, width, height)) {
                return FALSE;
            }
#else
            entry->client_width = width;
            entry->client_height = height;
#endif
            PostMessageW(window, WM_SIZE, SIZE_RESTORED, MAKELONG(width, height));
        }
    }
    if (flags & SWP_HIDEWINDOW) {
        ShowWindow(window, SW_HIDE);
    } else if (flags & SWP_SHOWWINDOW) {
        ShowWindow(window, SW_SHOW);
    }
    if (!(flags & SWP_NOACTIVATE) && entry->visible) {
        SDL_RaiseWindow(entry->sdl);
    }
    if (!(flags & SWP_NOREDRAW) && entry->visible) {
        InvalidateRect(window, nullptr, FALSE);
    }
    return TRUE;
}

BOOL MoveWindow(HWND window, INT x, INT y, INT width, INT height, BOOL repaint) {
    if (!SetWindowPos(window, nullptr, x, y, width, height, SWP_NOACTIVATE | SWP_NOREDRAW)) {
        return FALSE;
    }
    if (repaint) {
        UpdateWindow(window);
    }
    return TRUE;
}

INT GetSystemMetrics(INT index) {
    if ((index != SM_CXSCREEN && index != SM_CYSCREEN) || !init_video()) {
        return 0;
    }
    SDL_Rect display{};
    if (SDL_GetDisplayBounds(0, &display) != 0) {
        return 0;
    }
    return index == SM_CXSCREEN ? display.w : display.h;
}

HCURSOR SetCursor(HCURSOR selected) {
    const HCURSOR previous = cursor;
    if (init_video() && SDL_ShowCursor(selected && cursor_display_count >= 0 ? SDL_ENABLE : SDL_DISABLE) >= 0) {
        if (selected) {
            SDL_SetCursor(SDL_GetDefaultCursor());
        }
        cursor = selected;
    }
    return previous;
}

HCURSOR LoadCursorW(HINSTANCE instance, LPCWSTR name) {
    return !instance && name == MAKEINTRESOURCEW(32512)
        ? reinterpret_cast<HCURSOR>(const_cast<LPWSTR>(name)) : nullptr;
}

HCURSOR LoadCursorA(HINSTANCE instance, LPCSTR name) {
    return LoadCursorW(instance, reinterpret_cast<LPCWSTR>(name));
}

HICON LoadIconW(HINSTANCE instance, LPCWSTR name) {
    return !instance && name == MAKEINTRESOURCEW(32512)
        ? reinterpret_cast<HICON>(const_cast<LPWSTR>(name)) : nullptr;
}

HICON LoadIconA(HINSTANCE instance, LPCSTR name) {
    return LoadIconW(instance, reinterpret_cast<LPCWSTR>(name));
}

INT ShowCursor(BOOL show) {
    cursor_display_count += show ? 1 : -1;
    if (init_video()) {
        SDL_ShowCursor(cursor_display_count >= 0 ? SDL_ENABLE : SDL_DISABLE);
    }
    return cursor_display_count;
}

BOOL GetCursorPos(LPPOINT point) {
    if (!point || !init_video()) {
        return FALSE;
    }
    int x, y;
#ifdef __ANDROID__
    SDL_GetMouseState(&x, &y);
    if (auto *focus = SDL_GetMouseFocus()) {
        int left, top;
        SDL_GetWindowPosition(focus, &left, &top);
        x += left;
        y += top;
    }
#else
    SDL_GetGlobalMouseState(&x, &y);
#endif
    *point = {x, y};
    return TRUE;
}

BOOL SetCursorPos(INT x, INT y) {
    if (!init_video()) {
        return FALSE;
    }
    if (SDL_WarpMouseGlobal(x, y) == 0) {
        return TRUE;
    }
    SDL_Window *target = SDL_GetMouseFocus();
    if (!target) {
        return FALSE;
    }
    int left, top;
    SDL_GetWindowPosition(target, &left, &top);
    SDL_WarpMouseInWindow(target, x - left, y - top);
    return TRUE;
}

BOOL ScreenToClient(HWND window, LPPOINT point) {
    RECT rect;
    if (!point || !GetWindowRect(window, &rect)) {
        return FALSE;
    }
#ifdef __ANDROID__
    const auto *entry = fca_window(window);
    const SDL_Rect viewport{rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top};
    if (!entry || viewport.w <= 0 || viewport.h <= 0) {
        return FALSE;
    }
    *point = window_to_client(viewport, entry->client_width, entry->client_height, *point);
#else
    point->x -= rect.left;
    point->y -= rect.top;
#endif
    return TRUE;
}

BOOL ClientToScreen(HWND window, LPPOINT point) {
    RECT rect;
    if (!point || !GetWindowRect(window, &rect)) {
        return FALSE;
    }
#ifdef __ANDROID__
    const auto *entry = fca_window(window);
    const SDL_Rect viewport{rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top};
    if (!entry || viewport.w <= 0 || viewport.h <= 0) {
        return FALSE;
    }
    *point = client_to_window(viewport, entry->client_width, entry->client_height, *point);
#else
    point->x += rect.left;
    point->y += rect.top;
#endif
    return TRUE;
}

HWND SetCapture(HWND window) {
    if (!IsWindow(window)) {
        return nullptr;
    }
    const HWND previous = capture;
    capture = window;
    SDL_CaptureMouse(SDL_TRUE);
    return previous;
}

BOOL ReleaseCapture() {
    if (!capture) {
        return FALSE;
    }
    capture = nullptr;
    SDL_CaptureMouse(SDL_FALSE);
    return TRUE;
}

int16_t GetAsyncKeyState(INT key) {
    if (key <= 0 || !init_video()) {
        return 0;
    }
    SDL_PumpEvents();
    return key_pressed(key) ? INT16_MIN : 0;
}

int16_t GetKeyState(INT key) {
    return GetAsyncKeyState(key);
}

INT MessageBoxW(HWND window, LPCWSTR text, LPCWSTR caption, UINT type) {
    const auto message = to_utf8(text ? text : L"");
    const auto title = to_utf8(caption ? caption : L"");
    return MessageBoxA(window, message.c_str(), title.c_str(), type);
}

INT MessageBoxA(HWND window, LPCSTR text, LPCSTR caption, UINT type) {
    if (!init_video()) {
        return 0;
    }
    auto *entry = fca_window(window);
    auto *parent = entry ? entry->sdl : nullptr;
    LPCSTR message = text ? text : "";
    LPCSTR title = caption ? caption : "";
    Uint32 flags = SDL_MESSAGEBOX_INFORMATION;
    switch (type & 0xf0) {
        case MB_ICONERROR: flags = SDL_MESSAGEBOX_ERROR; break;
        case MB_ICONWARNING: flags = SDL_MESSAGEBOX_WARNING; break;
    }
    if ((type & 0xf) != MB_YESNO) {
        return SDL_ShowSimpleMessageBox(flags, title, message, parent) == 0 ? IDOK : 0;
    }

    const SDL_MessageBoxButtonData buttons[] = {
        {SDL_MESSAGEBOX_BUTTON_RETURNKEY_DEFAULT, IDYES, "Yes"},
        {SDL_MESSAGEBOX_BUTTON_ESCAPEKEY_DEFAULT, IDNO, "No"},
    };
    const SDL_MessageBoxData dialog{flags, parent, title, message, 2, buttons, nullptr};
    int selected = -1;
    if (SDL_ShowMessageBox(&dialog, &selected) != 0) {
        return 0;
    }
    return selected == IDYES ? IDYES : IDNO;
}

BOOL InvalidateRect(HWND window, LPCRECT, BOOL) {
    std::lock_guard<std::mutex> lock(queue_mutex);
    if (!window || find_window(window) == windows.end()) {
        return FALSE;
    }
    const bool pending = std::any_of(messages.begin(), messages.end(), [window](const MSG &message) {
        return message.hwnd == window && message.message == WM_PAINT;
    });
    if (!pending) {
        messages.push_back(make_message(window, WM_PAINT, 0, 0));
    }
    return TRUE;
}

HDC BeginPaint(HWND window, LPPAINTSTRUCT paint) {
    auto *entry = fca_window(window);
    if (!paint || !entry || entry->painting) {
        return nullptr;
    }
    *paint = {};
    paint->hdc = reinterpret_cast<HDC>(window);
    GetClientRect(window, &paint->rcPaint);
    clear_paint(window);
    entry->painting = true;
    return paint->hdc;
}

BOOL EndPaint(HWND window, const PAINTSTRUCT *paint) {
    auto *entry = fca_window(window);
    if (!entry || !entry->painting || !paint || paint->hdc != reinterpret_cast<HDC>(window)) {
        return FALSE;
    }
    entry->painting = false;
    return TRUE;
}

INT_PTR SetWindowLongPtrW(HWND window, INT index, INT_PTR value) {
    auto *entry = fca_window(window);
    if (!entry) {
        return 0;
    }
    const INT_PTR previous = GetWindowLongPtrW(window, index);
    if (index == GWLP_USERDATA) {
        entry->userdata = value;
    } else if (index == GWLP_WNDPROC && value) {
        entry->procedure = reinterpret_cast<WNDPROC>(value);
    }
    return previous;
}

INT_PTR GetWindowLongPtrW(HWND window, INT index) {
    auto *entry = fca_window(window);
    if (!entry) {
        return 0;
    }
    switch (index) {
        case GWLP_USERDATA: return entry->userdata;
        case GWLP_WNDPROC: return reinterpret_cast<INT_PTR>(entry->procedure);
        default: return 0;
    }
}

BOOL IsIconic(HWND window) {
    auto *entry = fca_window(window);
    return entry && (SDL_GetWindowFlags(entry->sdl) & SDL_WINDOW_MINIMIZED);
}

BOOL IsZoomed(HWND window) {
    auto *entry = fca_window(window);
    return entry && (SDL_GetWindowFlags(entry->sdl) & SDL_WINDOW_MAXIMIZED);
}

BOOL IsWindow(HWND window) {
    return fca_window(window) != nullptr;
}

HWND GetForegroundWindow() {
    return GetFocus();
}

BOOL SetForegroundWindow(HWND window) {
    auto *entry = fca_window(window);
    if (!entry || !entry->visible) {
        return FALSE;
    }
    SDL_RaiseWindow(entry->sdl);
    return GetFocus() == window || SDL_SetWindowInputFocus(entry->sdl) == 0;
}

HWND SetFocus(HWND window) {
    const HWND previous = GetFocus();
    auto *entry = fca_window(window);
    if (!entry) {
        return nullptr;
    }
    if (window == previous || SDL_SetWindowInputFocus(entry->sdl) == 0) {
        return previous;
    }
    return nullptr;
}

HWND GetFocus() {
    if (!init_video()) {
        return nullptr;
    }
    auto *focused = SDL_GetKeyboardFocus();
    return focused ? event_window(SDL_GetWindowID(focused)) : nullptr;
}

LRESULT DefWindowProcA(HWND window, UINT message, WPARAM wparam, LPARAM lparam) {
    return DefWindowProcW(window, message, wparam, lparam);
}

BOOL PeekMessageA(LPMSG message, HWND window, UINT min, UINT max, UINT remove) {
    return PeekMessageW(message, window, min, max, remove);
}

BOOL GetMessageA(LPMSG message, HWND window, UINT min, UINT max) {
    return GetMessageW(message, window, min, max);
}

LRESULT DispatchMessageA(const MSG *message) {
    return DispatchMessageW(message);
}

BOOL PostMessageA(HWND window, UINT message, WPARAM wparam, LPARAM lparam) {
    return PostMessageW(window, message, wparam, lparam);
}

LRESULT SendMessageA(HWND window, UINT message, WPARAM wparam, LPARAM lparam) {
    return SendMessageW(window, message, wparam, lparam);
}

BOOL SetWindowTextA(HWND window, LPCSTR text) {
    return SetWindowTextW(window, wide_text(text).c_str());
}

INT_PTR SetWindowLongPtrA(HWND window, INT index, INT_PTR value) {
    return SetWindowLongPtrW(window, index, value);
}

INT_PTR GetWindowLongPtrA(HWND window, INT index) {
    return GetWindowLongPtrW(window, index);
}

}
