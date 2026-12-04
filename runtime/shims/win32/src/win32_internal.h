#pragma once

#include <SDL.h>
#include <algorithm>
#include <memory>
#include <string>

#include "windows.h"

inline constexpr UINT SIZE_RESTORED = 0;
inline constexpr WPARAM WA_INACTIVE = 0;
inline constexpr WPARAM WA_ACTIVE = 1;
inline constexpr WPARAM MK_LBUTTON = 0x0001;
inline constexpr WPARAM MK_RBUTTON = 0x0002;
inline constexpr WPARAM MK_SHIFT = 0x0004;
inline constexpr WPARAM MK_CONTROL = 0x0008;
inline constexpr WPARAM MK_MBUTTON = 0x0010;
inline constexpr UINT SWP_NOSIZE = 0x0001;
inline constexpr UINT SWP_NOMOVE = 0x0002;
inline constexpr UINT SWP_NOREDRAW = 0x0008;
inline constexpr UINT SWP_NOACTIVATE = 0x0010;
inline constexpr UINT SWP_SHOWWINDOW = 0x0040;
inline constexpr UINT SWP_HIDEWINDOW = 0x0080;
inline constexpr INT VK_MULTIPLY = 0x6A;
inline constexpr INT VK_ADD = 0x6B;
inline constexpr INT VK_SEPARATOR = 0x6C;
inline constexpr INT VK_SUBTRACT = 0x6D;
inline constexpr INT VK_DECIMAL = 0x6E;
inline constexpr INT VK_DIVIDE = 0x6F;
inline constexpr INT WHEEL_DELTA = 120;

inline SDL_Rect client_viewport(int screen_width, int screen_height, int width, int height) {
    if (screen_width <= 0 || screen_height <= 0 || width <= 0 || height <= 0) {
        return {};
    }
    int scaled_width = screen_width;
    int scaled_height = screen_height;
    if (int64_t{screen_width} * height > int64_t{screen_height} * width) {
        scaled_width = std::max<int64_t>(1, int64_t{screen_height} * width / height);
    } else {
        scaled_height = std::max<int64_t>(1, int64_t{screen_width} * height / width);
    }
    return {(screen_width - scaled_width) / 2, (screen_height - scaled_height) / 2,
            scaled_width, scaled_height};
}

inline POINT window_to_client(SDL_Rect viewport, int width, int height, POINT point) {
    const auto x = (int64_t{point.x} - viewport.x) * width / viewport.w;
    const auto y = (int64_t{point.y} - viewport.y) * height / viewport.h;
    return {static_cast<LONG>(std::clamp<int64_t>(x, 0, width - 1)),
            static_cast<LONG>(std::clamp<int64_t>(y, 0, height - 1))};
}

inline POINT client_to_window(SDL_Rect viewport, int width, int height, POINT point) {
    const auto x = int64_t{point.x} * viewport.w;
    const auto y = int64_t{point.y} * viewport.h;
    return {static_cast<LONG>(viewport.x + x / width + (x % width > 0)),
            static_cast<LONG>(viewport.y + y / height + (y % height > 0))};
}

struct FcaWindow {
    SDL_Window *sdl = nullptr;
#ifdef __ANDROID__
    std::unique_ptr<SDL_Surface, decltype(&SDL_FreeSurface)> client_surface{nullptr, SDL_FreeSurface};
#endif
    WNDPROC procedure = nullptr;
    std::wstring class_name;
    std::wstring title;
    int client_width = 0;
    int client_height = 0;
    bool unicode = true;
    bool visible = false;
    DWORD style = 0;
    INT_PTR userdata = 0;
    bool destroying = false;
    bool painting = false;
};

FcaWindow *fca_window(HWND window);
FcaWindow *fca_window_from_sdl(SDL_Window *window);

#ifdef __ANDROID__
bool fca_present_window(FcaWindow &window);
#endif

std::wstring fca_wide_from_utf8(LPCSTR text, size_t length);
