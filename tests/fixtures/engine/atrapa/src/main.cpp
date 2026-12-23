#include <Windows.h>
#include <stdio.h>
#include "Game\\board.h"

#pragma comment(lib, "winmm.lib")

static Board board;
static bool loaded;

static void paint(HWND window) {
    PAINTSTRUCT paint_info;
    HDC dc = BeginPaint(window, &paint_info);
    __try {
        RECT area;
        GetClientRect(window, &area);
        HBRUSH background = CreateSolidBrush(RGB(16, 24, 48));
        FillRect(dc, &area, background);
        DeleteObject(background);
        SetBkMode(dc, TRANSPARENT);
        SetTextColor(dc, RGB(255, 255, 255));
        if (!loaded) {
            TextOutA(dc, 20, 20, "SIN NIVEL", 9);
        } else {
            char text[64];
            sprintf_s(text, sizeof(text), "Casilla %d,%d", board.column, board.row);
            TextOutA(dc, 20, 20, text, lstrlenA(text));
            HBRUSH cursor = CreateSolidBrush(RGB(240, 180, 40));
            HGDIOBJ old = SelectObject(dc, cursor);
            for (int y = 0; y < board.height; y++)
                for (int x = 0; x < board.width; x++) {
                    int left = 20 + x * 90, top = 60 + y * 70;
                    if (x == board.column && y == board.row) Ellipse(dc, left, top, left + 80, top + 60);
                    else Rectangle(dc, left, top, left + 80, top + 60);
                }
            SelectObject(dc, old);
            DeleteObject(cursor);
        }
    } __finally {
        EndPaint(window, &paint_info);
    }
}

static LRESULT CALLBACK proc(HWND window, UINT message, WPARAM wparam, LPARAM lparam) {
    switch (message) {
    case WM_PAINT:
        paint(window);
        return 0;
    case WM_KEYDOWN:
        if (wparam == VK_LEFT) move_cursor(board, -1, 0);
        if (wparam == VK_RIGHT) move_cursor(board, 1, 0);
        if (wparam == VK_UP) move_cursor(board, 0, -1);
        if (wparam == VK_DOWN) move_cursor(board, 0, 1);
        InvalidateRect(window, NULL, TRUE);
        return 0;
    case WM_DESTROY:
        PostQuitMessage(0);
        return 0;
    }
    return DefWindowProcA(window, message, wparam, lparam);
}

int WINAPI WinMain(HINSTANCE instance, HINSTANCE, LPSTR, int show) {
    loaded = load_board(board);
    WNDCLASSA type = {};
    type.lpfnWndProc = proc;
    type.hInstance = instance;
    type.lpszClassName = "atrapa";
    RegisterClassA(&type);
    HWND window = CreateWindowExA(0, "atrapa", "Atrapa", WS_OVERLAPPEDWINDOW, 0, 0, 640, 360, NULL, NULL, instance, NULL);
    ShowWindow(window, show);
    MSG message;
    while (GetMessageA(&message, NULL, 0, 0)) {
        TranslateMessage(&message);
        DispatchMessageA(&message);
    }
    return 0;
}
