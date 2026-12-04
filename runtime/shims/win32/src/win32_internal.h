#pragma once

#include <SDL.h>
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

struct FcaWindow {
    SDL_Window *sdl = nullptr;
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

std::wstring fca_wide_from_utf8(LPCSTR text, size_t length);
