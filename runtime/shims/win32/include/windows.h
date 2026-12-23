#ifndef FCA_SHIMS_WIN32_WINDOWS_H
#define FCA_SHIMS_WIN32_WINDOWS_H

#include <stdarg.h>
#include <stdio.h>
#include <stdint.h>
#include <stddef.h>
#include <wchar.h>
#include <string.h>
#include <stdlib.h>
#include <stdio.h>

#include "fca_win32_memory.h"

#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif

#define WINAPI
#define CALLBACK

typedef int32_t BOOL;
typedef uint8_t BYTE;
typedef uint16_t WORD;
typedef uint32_t DWORD;
typedef uint32_t UINT;
typedef int32_t INT;
typedef int32_t LONG;
typedef uint32_t ULONG;
typedef uint64_t ULONGLONG;
typedef int64_t LONGLONG;
#define MAX_PATH 260
typedef wchar_t WCHAR;
typedef const WCHAR *LPCWSTR;
typedef WCHAR *LPWSTR;
typedef const char *LPCSTR;
typedef char *LPSTR;
typedef const WCHAR *PCWSTR;
typedef WCHAR *PWSTR;
typedef const char *PCSTR;
typedef char *PSTR;
typedef void *LPVOID;
typedef const void *LPCVOID;
typedef void *HANDLE;
typedef struct HWND__ *HWND;
typedef struct HDC__ *HDC;
typedef struct HINSTANCE__ *HINSTANCE;
typedef HINSTANCE HMODULE;
typedef struct HBITMAP__ *HBITMAP;
typedef struct HBRUSH__ *HBRUSH;
typedef struct HFONT__ *HFONT;
typedef struct HPEN__ *HPEN;
#define PS_SOLID 0
#define PS_NULL 5
#define WHITE_PEN 6
#define BLACK_PEN 7
#define NULL_PEN 8
typedef HANDLE HGDIOBJ;
typedef HANDLE HGLOBAL;
typedef struct HICON__ *HICON;
typedef HICON HCURSOR;
typedef struct HMENU__ *HMENU;
typedef struct HMONITOR__ *HMONITOR;
typedef LONG HRESULT;
typedef WORD ATOM;
typedef DWORD COLORREF;
typedef intptr_t INT_PTR;
typedef intptr_t LONG_PTR;
typedef uintptr_t UINT_PTR;
typedef uintptr_t ULONG_PTR;
typedef ULONG_PTR DWORD_PTR;
typedef size_t SIZE_T;
typedef UINT_PTR WPARAM;
typedef INT_PTR LPARAM;
typedef INT_PTR LRESULT;

#ifdef __cplusplus
#define FCA_CAST(type, value) static_cast<type>(value)
#define FCA_BITS(type, value) reinterpret_cast<type>(value)
#else
#include <stdalign.h>
#define FCA_CAST(type, value) ((type)(value))
#define FCA_BITS(type, value) ((type)(value))
#endif

typedef union LARGE_INTEGER LARGE_INTEGER;
typedef struct CRITICAL_SECTION CRITICAL_SECTION;
typedef struct SECURITY_ATTRIBUTES SECURITY_ATTRIBUTES;
typedef struct POINT POINT;
typedef struct SIZE SIZE;
typedef struct RECT RECT;
typedef struct MSG MSG;
typedef struct WNDCLASSW WNDCLASSW;
typedef struct WNDCLASSEXW WNDCLASSEXW;
typedef struct CREATESTRUCTW CREATESTRUCTW;
typedef struct WNDCLASSA WNDCLASSA;
typedef struct WNDCLASSEXA WNDCLASSEXA;
typedef struct CREATESTRUCTA CREATESTRUCTA;
typedef struct PAINTSTRUCT PAINTSTRUCT;
typedef struct RGBQUAD RGBQUAD;
typedef struct BITMAPINFOHEADER BITMAPINFOHEADER;
typedef struct BITMAPINFO BITMAPINFO;
typedef struct BITMAP BITMAP;
typedef struct WAVEFORMATEX WAVEFORMATEX;
typedef struct WAVEHDR WAVEHDR;
typedef struct LOGFONTW LOGFONTW;
typedef struct TEXTMETRICW TEXTMETRICW;
typedef struct GUID GUID;

typedef UINT MMRESULT;
typedef DWORD MCIERROR;
typedef struct HWAVEOUT__ *HWAVEOUT;
typedef HWAVEOUT *LPHWAVEOUT;

#ifdef __cplusplus
extern "C" {
#endif
typedef INT_PTR (*FARPROC)();
typedef LRESULT (*WNDPROC)(HWND, UINT, WPARAM, LPARAM);
typedef void (*TIMERPROC)(HWND, UINT, UINT_PTR, DWORD);
typedef DWORD (*LPTHREAD_START_ROUTINE)(LPVOID);
#ifdef __cplusplus
}
#endif

union LARGE_INTEGER {
    struct {
        DWORD LowPart;
        LONG HighPart;
    } u;
    int64_t QuadPart;
};

struct CRITICAL_SECTION {
    alignas(8) unsigned char storage[40];
};

struct SECURITY_ATTRIBUTES {
    DWORD nLength;
    LPVOID lpSecurityDescriptor;
    BOOL bInheritHandle;
};

struct POINT {
    LONG x;
    LONG y;
};

struct SIZE {
    LONG cx;
    LONG cy;
};

struct RECT {
    LONG left;
    LONG top;
    LONG right;
    LONG bottom;
};

struct MSG {
    HWND hwnd;
    UINT message;
    WPARAM wParam;
    LPARAM lParam;
    DWORD time;
    POINT pt;
    DWORD lPrivate;
};

struct WNDCLASSW {
    UINT style;
    WNDPROC lpfnWndProc;
    INT cbClsExtra;
    INT cbWndExtra;
    HINSTANCE hInstance;
    HICON hIcon;
    HCURSOR hCursor;
    HBRUSH hbrBackground;
    LPCWSTR lpszMenuName;
    LPCWSTR lpszClassName;
};

struct WNDCLASSEXW {
    UINT cbSize;
    UINT style;
    WNDPROC lpfnWndProc;
    INT cbClsExtra;
    INT cbWndExtra;
    HINSTANCE hInstance;
    HICON hIcon;
    HCURSOR hCursor;
    HBRUSH hbrBackground;
    LPCWSTR lpszMenuName;
    LPCWSTR lpszClassName;
    HICON hIconSm;
};

struct CREATESTRUCTW {
    LPVOID lpCreateParams;
    HINSTANCE hInstance;
    HMENU hMenu;
    HWND hwndParent;
    INT cy;
    INT cx;
    INT y;
    INT x;
    LONG style;
    LPCWSTR lpszName;
    LPCWSTR lpszClass;
    DWORD dwExStyle;
};

struct WNDCLASSA {
    UINT style;
    WNDPROC lpfnWndProc;
    INT cbClsExtra;
    INT cbWndExtra;
    HINSTANCE hInstance;
    HICON hIcon;
    HCURSOR hCursor;
    HBRUSH hbrBackground;
    LPCSTR lpszMenuName;
    LPCSTR lpszClassName;
};

struct WNDCLASSEXA {
    UINT cbSize;
    UINT style;
    WNDPROC lpfnWndProc;
    INT cbClsExtra;
    INT cbWndExtra;
    HINSTANCE hInstance;
    HICON hIcon;
    HCURSOR hCursor;
    HBRUSH hbrBackground;
    LPCSTR lpszMenuName;
    LPCSTR lpszClassName;
    HICON hIconSm;
};

struct CREATESTRUCTA {
    LPVOID lpCreateParams;
    HINSTANCE hInstance;
    HMENU hMenu;
    HWND hwndParent;
    INT cy;
    INT cx;
    INT y;
    INT x;
    LONG style;
    LPCSTR lpszName;
    LPCSTR lpszClass;
    DWORD dwExStyle;
};

struct PAINTSTRUCT {
    HDC hdc;
    BOOL fErase;
    RECT rcPaint;
    BOOL fRestore;
    BOOL fIncUpdate;
    BYTE rgbReserved[32];
};

struct RGBQUAD {
    BYTE rgbBlue;
    BYTE rgbGreen;
    BYTE rgbRed;
    BYTE rgbReserved;
};

struct BITMAPINFOHEADER {
    DWORD biSize;
    LONG biWidth;
    LONG biHeight;
    WORD biPlanes;
    WORD biBitCount;
    DWORD biCompression;
    DWORD biSizeImage;
    LONG biXPelsPerMeter;
    LONG biYPelsPerMeter;
    DWORD biClrUsed;
    DWORD biClrImportant;
};

struct BITMAPINFO {
    BITMAPINFOHEADER bmiHeader;
    RGBQUAD bmiColors[1];
};

struct BITMAP {
    LONG bmType;
    LONG bmWidth;
    LONG bmHeight;
    LONG bmWidthBytes;
    WORD bmPlanes;
    WORD bmBitsPixel;
    LPVOID bmBits;
};

#pragma pack(push, 2)
struct WAVEFORMATEX {
    WORD wFormatTag;
    WORD nChannels;
    DWORD nSamplesPerSec;
    DWORD nAvgBytesPerSec;
    WORD nBlockAlign;
    WORD wBitsPerSample;
    WORD cbSize;
};
#pragma pack(pop)

struct WAVEHDR {
    LPSTR lpData;
    DWORD dwBufferLength;
    DWORD dwBytesRecorded;
    DWORD_PTR dwUser;
    DWORD dwFlags;
    DWORD dwLoops;
    WAVEHDR *lpNext;
    DWORD_PTR reserved;
};

#define LF_FACESIZE 32

struct LOGFONTW {
    LONG lfHeight;
    LONG lfWidth;
    LONG lfEscapement;
    LONG lfOrientation;
    LONG lfWeight;
    BYTE lfItalic;
    BYTE lfUnderline;
    BYTE lfStrikeOut;
    BYTE lfCharSet;
    BYTE lfOutPrecision;
    BYTE lfClipPrecision;
    BYTE lfQuality;
    BYTE lfPitchAndFamily;
    WCHAR lfFaceName[LF_FACESIZE];
};

struct TEXTMETRICW {
    LONG tmHeight;
    LONG tmAscent;
    LONG tmDescent;
    LONG tmInternalLeading;
    LONG tmExternalLeading;
    LONG tmAveCharWidth;
    LONG tmMaxCharWidth;
    LONG tmWeight;
    LONG tmOverhang;
    LONG tmDigitizedAspectX;
    LONG tmDigitizedAspectY;
    WCHAR tmFirstChar;
    WCHAR tmLastChar;
    WCHAR tmDefaultChar;
    WCHAR tmBreakChar;
    BYTE tmItalic;
    BYTE tmUnderlined;
    BYTE tmStruckOut;
    BYTE tmPitchAndFamily;
    BYTE tmCharSet;
};

struct GUID {
    DWORD Data1;
    WORD Data2;
    WORD Data3;
    BYTE Data4[8];
};

typedef BOOL *LPBOOL;
typedef DWORD *LPDWORD;
typedef POINT *LPPOINT;
typedef SIZE *LPSIZE;
typedef RECT *LPRECT;
typedef const RECT *LPCRECT;
typedef MSG *LPMSG;
typedef WNDCLASSW *LPWNDCLASSW;
typedef WNDCLASSEXW *LPWNDCLASSEXW;
typedef CREATESTRUCTW *LPCREATESTRUCTW;
typedef WNDCLASSA *LPWNDCLASSA;
typedef WNDCLASSEXA *LPWNDCLASSEXA;
typedef CREATESTRUCTA *LPCREATESTRUCTA;
typedef PAINTSTRUCT *LPPAINTSTRUCT;
typedef BITMAPINFOHEADER *LPBITMAPINFOHEADER;
typedef BITMAPINFO *LPBITMAPINFO;
typedef BITMAP *LPBITMAP;
typedef WAVEFORMATEX *LPWAVEFORMATEX;
typedef const WAVEFORMATEX *LPCWAVEFORMATEX;
typedef WAVEHDR *LPWAVEHDR;
typedef LOGFONTW *LPLOGFONTW;
typedef TEXTMETRICW *LPTEXTMETRICW;
typedef LARGE_INTEGER *LPLARGE_INTEGER;
typedef CRITICAL_SECTION *LPCRITICAL_SECTION;
typedef SECURITY_ATTRIBUTES *LPSECURITY_ATTRIBUTES;

#define FALSE 0
#define TRUE 1
#ifdef __cplusplus
#undef NULL
#define NULL nullptr
#endif

#define CW_USEDEFAULT (FCA_CAST(INT, 0x80000000u))

#define WS_OVERLAPPED 0x00000000u
#define WS_POPUP 0x80000000u
#define WS_CHILD 0x40000000u
#define WS_MINIMIZE 0x20000000u
#define WS_VISIBLE 0x10000000u
#define WS_DISABLED 0x08000000u
#define WS_CLIPSIBLINGS 0x04000000u
#define WS_CLIPCHILDREN 0x02000000u
#define WS_MAXIMIZE 0x01000000u
#define WS_CAPTION 0x00C00000u
#define WS_BORDER 0x00800000u
#define WS_DLGFRAME 0x00400000u
#define WS_VSCROLL 0x00200000u
#define WS_HSCROLL 0x00100000u
#define WS_SYSMENU 0x00080000u
#define WS_THICKFRAME 0x00040000u
#define WS_GROUP 0x00020000u
#define WS_TABSTOP 0x00010000u
#define WS_MINIMIZEBOX 0x00020000u
#define WS_MAXIMIZEBOX 0x00010000u
#define WS_TILED WS_OVERLAPPED
#define WS_ICONIC WS_MINIMIZE
#define WS_SIZEBOX WS_THICKFRAME
#define WS_CHILDWINDOW WS_CHILD
#define WS_OVERLAPPEDWINDOW (WS_OVERLAPPED | WS_CAPTION | WS_SYSMENU | WS_THICKFRAME | WS_MINIMIZEBOX | WS_MAXIMIZEBOX)
#define WS_TILEDWINDOW WS_OVERLAPPEDWINDOW
#define WS_POPUPWINDOW (WS_POPUP | WS_BORDER | WS_SYSMENU)

#define WS_EX_DLGMODALFRAME 0x00000001u
#define WS_EX_NOPARENTNOTIFY 0x00000004u
#define WS_EX_TOPMOST 0x00000008u
#define WS_EX_ACCEPTFILES 0x00000010u
#define WS_EX_TRANSPARENT 0x00000020u
#define WS_EX_MDICHILD 0x00000040u
#define WS_EX_TOOLWINDOW 0x00000080u
#define WS_EX_WINDOWEDGE 0x00000100u
#define WS_EX_CLIENTEDGE 0x00000200u
#define WS_EX_CONTEXTHELP 0x00000400u
#define WS_EX_RIGHT 0x00001000u
#define WS_EX_LEFT 0x00000000u
#define WS_EX_RTLREADING 0x00002000u
#define WS_EX_LTRREADING 0x00000000u
#define WS_EX_LEFTSCROLLBAR 0x00004000u
#define WS_EX_RIGHTSCROLLBAR 0x00000000u
#define WS_EX_CONTROLPARENT 0x00010000u
#define WS_EX_STATICEDGE 0x00020000u
#define WS_EX_APPWINDOW 0x00040000u
#define WS_EX_OVERLAPPEDWINDOW (WS_EX_WINDOWEDGE | WS_EX_CLIENTEDGE)
#define WS_EX_PALETTEWINDOW (WS_EX_WINDOWEDGE | WS_EX_TOOLWINDOW | WS_EX_TOPMOST)
#define WS_EX_LAYERED 0x00080000u
#define WS_EX_NOINHERITLAYOUT 0x00100000u
#define WS_EX_NOREDIRECTIONBITMAP 0x00200000u
#define WS_EX_LAYOUTRTL 0x00400000u
#define WS_EX_COMPOSITED 0x02000000u
#define WS_EX_NOACTIVATE 0x08000000u

#define CS_VREDRAW 0x0001
#define CS_HREDRAW 0x0002
#define CS_DBLCLKS 0x0008
#define CS_OWNDC 0x0020
#define CS_CLASSDC 0x0040
#define CS_PARENTDC 0x0080
#define CS_NOCLOSE 0x0200
#define CS_SAVEBITS 0x0800
#define CS_BYTEALIGNCLIENT 0x1000
#define CS_BYTEALIGNWINDOW 0x2000
#define CS_GLOBALCLASS 0x4000
#define CS_IME 0x00010000
#define CS_DROPSHADOW 0x00020000

#define SW_HIDE 0
#define SW_SHOWNORMAL 1
#define SW_NORMAL SW_SHOWNORMAL
#define SW_SHOWMINIMIZED 2
#define SW_SHOWMAXIMIZED 3
#define SW_MAXIMIZE SW_SHOWMAXIMIZED
#define SW_SHOWNOACTIVATE 4
#define SW_SHOW 5
#define SW_MINIMIZE 6
#define SW_SHOWMINNOACTIVE 7
#define SW_SHOWNA 8
#define SW_RESTORE 9
#define SW_SHOWDEFAULT 10
#define SW_FORCEMINIMIZE 11
#define SW_MAX SW_FORCEMINIMIZE

#define SM_CXSCREEN 0
#define SM_CYSCREEN 1
#define SM_CYCAPTION 4
#define SM_CXFRAME 32
#define SM_CYFRAME 33

#define GWLP_WNDPROC (-4)
#define GWLP_USERDATA (-21)
#define HTCLIENT 1
#define BLACK_BRUSH 4

#define WM_CREATE 0x0001
#define WM_DESTROY 0x0002
#define WM_SIZE 0x0005
#define WM_ACTIVATE 0x0006
#define WM_SETFOCUS 0x0007
#define WM_KILLFOCUS 0x0008
#define WM_PAINT 0x000F
#define WM_CLOSE 0x0010
#define WM_QUIT 0x0012
#define WM_ERASEBKGND 0x0014
#define WM_SETCURSOR 0x0020
#define WM_GETMINMAXINFO 0x0024
#define WM_KEYDOWN 0x0100
#define WM_KEYUP 0x0101
#define WM_CHAR 0x0102
#define WM_SYSCOMMAND 0x0112
#define WM_TIMER 0x0113
#define WM_MOUSEMOVE 0x0200
#define WM_LBUTTONDOWN 0x0201
#define WM_LBUTTONUP 0x0202
#define WM_RBUTTONDOWN 0x0204
#define WM_RBUTTONUP 0x0205
#define WM_MBUTTONDOWN 0x0207
#define WM_MBUTTONUP 0x0208
#define WM_MOUSEWHEEL 0x020A
#define WM_DROPFILES 0x0233
#define WM_USER 0x0400

#define PM_NOREMOVE 0x0000
#define PM_REMOVE 0x0001

#define VK_LBUTTON 0x01
#define VK_RBUTTON 0x02
#define VK_MBUTTON 0x04
#define VK_BACK 0x08
#define VK_TAB 0x09
#define VK_RETURN 0x0D
#define VK_SHIFT 0x10
#define VK_CONTROL 0x11
#define VK_MENU 0x12
#define VK_ESCAPE 0x1B
#define VK_SPACE 0x20
#define VK_PRIOR 0x21
#define VK_NEXT 0x22
#define VK_END 0x23
#define VK_HOME 0x24
#define VK_LEFT 0x25
#define VK_UP 0x26
#define VK_RIGHT 0x27
#define VK_DOWN 0x28
#define VK_INSERT 0x2D
#define VK_DELETE 0x2E
#define VK_0 0x30
#define VK_1 0x31
#define VK_2 0x32
#define VK_3 0x33
#define VK_4 0x34
#define VK_5 0x35
#define VK_6 0x36
#define VK_7 0x37
#define VK_8 0x38
#define VK_9 0x39
#define VK_A 0x41
#define VK_B 0x42
#define VK_C 0x43
#define VK_D 0x44
#define VK_E 0x45
#define VK_F 0x46
#define VK_G 0x47
#define VK_H 0x48
#define VK_I 0x49
#define VK_J 0x4A
#define VK_K 0x4B
#define VK_L 0x4C
#define VK_M 0x4D
#define VK_N 0x4E
#define VK_O 0x4F
#define VK_P 0x50
#define VK_Q 0x51
#define VK_R 0x52
#define VK_S 0x53
#define VK_T 0x54
#define VK_U 0x55
#define VK_V 0x56
#define VK_W 0x57
#define VK_X 0x58
#define VK_Y 0x59
#define VK_Z 0x5A
#define VK_NUMPAD0 0x60
#define VK_NUMPAD1 0x61
#define VK_NUMPAD2 0x62
#define VK_NUMPAD3 0x63
#define VK_NUMPAD4 0x64
#define VK_NUMPAD5 0x65
#define VK_NUMPAD6 0x66
#define VK_NUMPAD7 0x67
#define VK_NUMPAD8 0x68
#define VK_NUMPAD9 0x69
#define VK_MULTIPLY 0x6A
#define VK_ADD 0x6B
#define VK_SEPARATOR 0x6C
#define VK_SUBTRACT 0x6D
#define VK_DECIMAL 0x6E
#define VK_DIVIDE 0x6F
#define VK_F1 0x70
#define VK_F2 0x71
#define VK_F3 0x72
#define VK_F4 0x73
#define VK_F5 0x74
#define VK_F6 0x75
#define VK_F7 0x76
#define VK_F8 0x77
#define VK_F9 0x78
#define VK_F10 0x79
#define VK_F11 0x7A
#define VK_F12 0x7B

#define MB_OK 0x00000000u
#define MB_YESNO 0x00000004u
#define MB_ICONERROR 0x00000010u
#define MB_ICONQUESTION 0x00000020u
#define MB_ICONWARNING 0x00000030u
#define MB_ICONINFORMATION 0x00000040u
#define IDOK 1
#define IDCANCEL 2
#define IDYES 6
#define IDNO 7

#define BI_RGB 0
#define DIB_RGB_COLORS 0
#define COLORONCOLOR 3
#define HALFTONE 4
#define SRCCOPY 0x00CC0020u
#define TRANSPARENT 1
#define OPAQUE 2
#define FW_NORMAL 400
#define FW_BOLD 700
#define DEFAULT_CHARSET 1
#define OUT_DEFAULT_PRECIS 0
#define CLIP_DEFAULT_PRECIS 0
#define ANTIALIASED_QUALITY 4
#define DEFAULT_PITCH 0

#define GMEM_MOVEABLE 0x0002u
#define HEAP_ZERO_MEMORY 0x00000008u
#define CP_ACP 0
#define CP_UTF8 65001

#define WAVE_FORMAT_PCM 1
#define WAVE_MAPPER (FCA_CAST(UINT, -1))
#define CALLBACK_FUNCTION 0x00030000u
#define CALLBACK_NULL 0x00000000u
#define WHDR_DONE 0x00000001u
#define WHDR_PREPARED 0x00000002u
#define MMSYSERR_NOERROR 0
#define MM_WOM_DONE 0x03BD
#define WOM_DONE MM_WOM_DONE

#define INFINITE 0xFFFFFFFFu
#define WAIT_OBJECT_0 0x00000000u
#define WAIT_TIMEOUT 0x00000102u

#define RGB(red, green, blue) \
    (FCA_CAST(COLORREF, FCA_CAST(BYTE, red)) | \
     (FCA_CAST(COLORREF, FCA_CAST(BYTE, green)) << 8) | \
     (FCA_CAST(COLORREF, FCA_CAST(BYTE, blue)) << 16))
#define GetRValue(rgb) (FCA_CAST(BYTE, rgb))
#define GetGValue(rgb) (FCA_CAST(BYTE, FCA_CAST(COLORREF, rgb) >> 8))
#define GetBValue(rgb) (FCA_CAST(BYTE, FCA_CAST(COLORREF, rgb) >> 16))
#define LOWORD(value) (FCA_CAST(WORD, (DWORD_PTR)(value)))
#define HIWORD(value) (FCA_CAST(WORD, (DWORD_PTR)(value) >> 16))
#define MAKELONG(low, high) \
    (FCA_CAST(LONG, FCA_CAST(DWORD, FCA_CAST(WORD, low)) | \
                       (FCA_CAST(DWORD, FCA_CAST(WORD, high)) << 16)))
#define MAKEWORD(low, high) \
    (FCA_CAST(WORD, FCA_CAST(BYTE, low) | (FCA_CAST(WORD, FCA_CAST(BYTE, high)) << 8)))
#define MAKEINTRESOURCEW(id) (FCA_BITS(LPWSTR, FCA_CAST(ULONG_PTR, FCA_CAST(WORD, id))))
#define MAKEINTRESOURCEA(id) (FCA_BITS(LPSTR, FCA_CAST(ULONG_PTR, FCA_CAST(WORD, id))))
#define IDC_ARROW MAKEINTRESOURCE(32512)
#define IDI_APPLICATION MAKEINTRESOURCE(32512)
#define GET_X_LPARAM(value) (FCA_CAST(INT, FCA_CAST(int16_t, LOWORD(value))))
#define GET_Y_LPARAM(value) (FCA_CAST(INT, FCA_CAST(int16_t, HIWORD(value))))
#define FCA_WIN32_WIDE_LITERAL(value) L##value
#define _T(value) TEXT(value)
#define UNREFERENCED_PARAMETER(parameter) (FCA_CAST(void, parameter))

#ifdef __cplusplus
extern "C" {
#endif
ATOM RegisterClassW(const WNDCLASSW *wndClass);
ATOM RegisterClassA(const WNDCLASSA *wndClass);
ATOM RegisterClassExW(const WNDCLASSEXW *wndClass);
ATOM RegisterClassExA(const WNDCLASSEXA *wndClass);
BOOL UnregisterClassW(LPCWSTR className, HINSTANCE instance);
BOOL UnregisterClassA(LPCSTR className, HINSTANCE instance);
HWND CreateWindowExW(DWORD exStyle, LPCWSTR className, LPCWSTR windowName,
                     DWORD style, INT x, INT y, INT width, INT height,
                     HWND parent, HMENU menu, HINSTANCE instance, LPVOID param);
HWND CreateWindowExA(DWORD exStyle, LPCSTR className, LPCSTR windowName,
                     DWORD style, INT x, INT y, INT width, INT height,
                     HWND parent, HMENU menu, HINSTANCE instance, LPVOID param);
#define CreateWindowW(className, windowName, style, x, y, width, height, parent, menu, instance, param) \
    CreateWindowExW(0, className, windowName, style, x, y, width, height, parent, menu, instance, param)
LRESULT DefWindowProcW(HWND window, UINT message, WPARAM wParam, LPARAM lParam);
#define CreateWindowA(className, windowName, style, x, y, width, height, parent, menu, instance, param) \
    CreateWindowExA(0, className, windowName, style, x, y, width, height, parent, menu, instance, param)
LRESULT DefWindowProcA(HWND window, UINT message, WPARAM wParam, LPARAM lParam);
BOOL ShowWindow(HWND window, INT commandShow);
BOOL UpdateWindow(HWND window);
BOOL DestroyWindow(HWND window);
void PostQuitMessage(INT exitCode);
BOOL PeekMessageW(LPMSG message, HWND window, UINT minFilter, UINT maxFilter, UINT remove);
BOOL PeekMessageA(LPMSG message, HWND window, UINT minFilter, UINT maxFilter, UINT remove);
BOOL GetMessageW(LPMSG message, HWND window, UINT minFilter, UINT maxFilter);
BOOL GetMessageA(LPMSG message, HWND window, UINT minFilter, UINT maxFilter);
BOOL TranslateMessage(const MSG *message);
LRESULT DispatchMessageW(const MSG *message);
LRESULT DispatchMessageA(const MSG *message);
BOOL KillTimer(HWND window, UINT_PTR id);
BOOL PostMessageW(HWND window, UINT message, WPARAM wParam, LPARAM lParam);
BOOL PostMessageA(HWND window, UINT message, WPARAM wParam, LPARAM lParam);
LRESULT SendMessageW(HWND window, UINT message, WPARAM wParam, LPARAM lParam);
LRESULT SendMessageA(HWND window, UINT message, WPARAM wParam, LPARAM lParam);
BOOL SetWindowTextW(HWND window, LPCWSTR text);
BOOL SetWindowTextA(HWND window, LPCSTR text);
BOOL GetClientRect(HWND window, LPRECT rect);
BOOL GetWindowRect(HWND window, LPRECT rect);
BOOL AdjustWindowRect(LPRECT rect, DWORD style, BOOL hasMenu);
BOOL AdjustWindowRectEx(LPRECT rect, DWORD style, BOOL hasMenu, DWORD exStyle);
BOOL SetWindowPos(HWND window, HWND insertAfter, INT x, INT y, INT width, INT height, UINT flags);
BOOL MoveWindow(HWND window, INT x, INT y, INT width, INT height, BOOL repaint);
INT GetSystemMetrics(INT index);
HCURSOR SetCursor(HCURSOR cursor);
HCURSOR LoadCursorW(HINSTANCE instance, LPCWSTR cursorName);
HCURSOR LoadCursorA(HINSTANCE instance, LPCSTR cursorName);
HICON LoadIconW(HINSTANCE instance, LPCWSTR iconName);
HICON LoadIconA(HINSTANCE instance, LPCSTR iconName);
INT ShowCursor(BOOL show);
BOOL GetCursorPos(LPPOINT point);
BOOL SetCursorPos(INT x, INT y);
BOOL ScreenToClient(HWND window, LPPOINT point);
BOOL ClientToScreen(HWND window, LPPOINT point);
HWND SetCapture(HWND window);
BOOL ReleaseCapture();
int16_t GetAsyncKeyState(INT key);
int16_t GetKeyState(INT key);
INT MessageBoxW(HWND window, LPCWSTR text, LPCWSTR caption, UINT type);
INT MessageBoxA(HWND window, LPCSTR text, LPCSTR caption, UINT type);
HDC GetDC(HWND window);
INT ReleaseDC(HWND window, HDC dc);
BOOL InvalidateRect(HWND window, LPCRECT rect, BOOL erase);
HDC BeginPaint(HWND window, LPPAINTSTRUCT paint);
BOOL EndPaint(HWND window, const PAINTSTRUCT *paint);
INT_PTR SetWindowLongPtrW(HWND window, INT index, INT_PTR value);
INT_PTR SetWindowLongPtrA(HWND window, INT index, INT_PTR value);
INT_PTR GetWindowLongPtrW(HWND window, INT index);
INT_PTR GetWindowLongPtrA(HWND window, INT index);
BOOL IsIconic(HWND window);
BOOL IsZoomed(HWND window);
BOOL IsWindow(HWND window);
HWND GetForegroundWindow();
BOOL SetForegroundWindow(HWND window);
HWND SetFocus(HWND window);
HWND GetFocus();

HMODULE GetModuleHandleW(LPCWSTR moduleName);
HMODULE GetModuleHandleA(LPCSTR moduleName);
HMODULE LoadLibraryA(LPCSTR fileName);
HMODULE LoadLibraryW(LPCWSTR fileName);
FARPROC GetProcAddress(HMODULE module, LPCSTR procName);
BOOL FreeLibrary(HMODULE module);
void Sleep(DWORD milliseconds);
DWORD GetTickCount();
uint64_t GetTickCount64();
BOOL QueryPerformanceCounter(LARGE_INTEGER *count);
BOOL QueryPerformanceFrequency(LARGE_INTEGER *frequency);
void InitializeCriticalSection(LPCRITICAL_SECTION section);
void EnterCriticalSection(LPCRITICAL_SECTION section);
void LeaveCriticalSection(LPCRITICAL_SECTION section);
void DeleteCriticalSection(LPCRITICAL_SECTION section);
LPVOID HeapAlloc(HANDLE heap, DWORD flags, SIZE_T bytes);
BOOL HeapFree(HANDLE heap, DWORD flags, LPVOID memory);
LPVOID HeapReAlloc(HANDLE heap, DWORD flags, LPVOID memory, SIZE_T bytes);
HGLOBAL GlobalAlloc(UINT flags, SIZE_T bytes);
LPVOID GlobalLock(HGLOBAL memory);
BOOL GlobalUnlock(HGLOBAL memory);
HGLOBAL GlobalFree(HGLOBAL memory);
INT MultiByteToWideChar(UINT codePage, DWORD flags, LPCSTR input, INT inputLength,
                        LPWSTR output, INT outputLength);
INT WideCharToMultiByte(UINT codePage, DWORD flags, LPCWSTR input, INT inputLength,
                         LPSTR output, INT outputLength, LPCSTR defaultChar, LPBOOL usedDefaultChar);
INT lstrlenA(LPCSTR text);
INT lstrlenW(LPCWSTR text);
LPSTR lstrcpyA(LPSTR destination, LPCSTR source);
LPWSTR lstrcpyW(LPWSTR destination, LPCWSTR source);
DWORD GetLastError();
void SetLastError(DWORD error);
HANDLE CreateThread(LPSECURITY_ATTRIBUTES attributes, SIZE_T stackSize,
                    LPTHREAD_START_ROUTINE startAddress, LPVOID argument, DWORD flags, LPDWORD threadId);
HANDLE CreateEventW(LPSECURITY_ATTRIBUTES attributes, BOOL manualReset, BOOL initialState, LPCWSTR name);
HANDLE CreateEventA(LPSECURITY_ATTRIBUTES attributes, BOOL manualReset, BOOL initialState, LPCSTR name);
BOOL SetEvent(HANDLE event);
BOOL ResetEvent(HANDLE event);
DWORD WaitForSingleObject(HANDLE handle, DWORD milliseconds);
BOOL CloseHandle(HANDLE handle);
BOOL DeleteFileW(LPCWSTR fileName);
BOOL DeleteFileA(LPCSTR fileName);
DWORD GetCurrentThreadId();
void OutputDebugStringA(LPCSTR text);
void OutputDebugStringW(LPCWSTR text);

HDC CreateCompatibleDC(HDC dc);
HBITMAP CreateDIBSection(HDC dc, const BITMAPINFO *info, UINT usage, void **bits,
                         HANDLE section, DWORD offset);
HGDIOBJ SelectObject(HDC dc, HGDIOBJ object);
BOOL DeleteObject(HGDIOBJ object);
BOOL DeleteDC(HDC dc);
BOOL BitBlt(HDC dest, INT destX, INT destY, INT width, INT height,
            HDC source, INT sourceX, INT sourceY, DWORD operation);
BOOL StretchBlt(HDC dest, INT destX, INT destY, INT destWidth, INT destHeight,
                HDC source, INT sourceX, INT sourceY, INT sourceWidth, INT sourceHeight, DWORD operation);
INT SetDIBitsToDevice(HDC dc, INT destX, INT destY, DWORD width, DWORD height,
                      INT sourceX, INT sourceY, UINT startScan, UINT scanLines,
                      LPCVOID bits, const BITMAPINFO *info, UINT usage);
INT StretchDIBits(HDC dc, INT destX, INT destY, INT destWidth, INT destHeight,
                  INT sourceX, INT sourceY, INT sourceWidth, INT sourceHeight,
                  LPCVOID bits, const BITMAPINFO *info, UINT usage, DWORD operation);
INT SetStretchBltMode(HDC dc, INT mode);
BOOL GdiFlush();
HGDIOBJ GetStockObject(INT objectIndex);
HFONT CreateFontW(INT height, INT width, INT escapement, INT orientation, INT weight,
                  DWORD italic, DWORD underline, DWORD strikeOut, DWORD charSet, DWORD outPrecision,
                  DWORD clipPrecision, DWORD quality, DWORD pitchAndFamily, LPCWSTR face);
HFONT CreateFontA(INT height, INT width, INT escapement, INT orientation, INT weight,
                  DWORD italic, DWORD underline, DWORD strikeOut, DWORD charSet, DWORD outPrecision,
                  DWORD clipPrecision, DWORD quality, DWORD pitchAndFamily, LPCSTR face);
BOOL TextOutW(HDC dc, INT x, INT y, LPCWSTR text, INT length);
BOOL TextOutA(HDC dc, INT x, INT y, LPCSTR text, INT length);
BOOL GetTextExtentPoint32W(HDC dc, LPCWSTR text, INT length, LPSIZE size);
BOOL GetTextExtentPoint32A(HDC dc, LPCSTR text, INT length, LPSIZE size);
INT SetBkMode(HDC dc, INT mode);
COLORREF SetTextColor(HDC dc, COLORREF color);
HBRUSH CreateSolidBrush(COLORREF color);
INT FillRect(HDC dc, LPCRECT rect, HBRUSH brush);
HPEN CreatePen(INT style, INT width, COLORREF color);
BOOL Rectangle(HDC dc, INT left, INT top, INT right, INT bottom);
BOOL Ellipse(HDC dc, INT left, INT top, INT right, INT bottom);
BOOL MoveToEx(HDC dc, INT x, INT y, POINT *previous);
BOOL LineTo(HDC dc, INT x, INT y);
COLORREF SetPixel(HDC dc, INT x, INT y, COLORREF color);
COLORREF GetPixel(HDC dc, INT x, INT y);
INT GetObjectW(HANDLE object, INT bufferSize, LPVOID buffer);
INT GetObjectA(HANDLE object, INT bufferSize, LPVOID buffer);

typedef struct BLENDFUNCTION {
    BYTE BlendOp;
    BYTE BlendFlags;
    BYTE SourceConstantAlpha;
    BYTE AlphaFormat;
} BLENDFUNCTION;

#define AC_SRC_OVER 0
#define AC_SRC_ALPHA 1
#define NULL_BRUSH 5
#define HOLLOW_BRUSH NULL_BRUSH
#define DC_BRUSH 18
#define DC_PEN 19
#define DT_TOP 0x0000u
#define DT_LEFT 0x0000u
#define DT_CENTER 0x0001u
#define DT_RIGHT 0x0002u
#define DT_VCENTER 0x0004u
#define DT_BOTTOM 0x0008u
#define DT_WORDBREAK 0x0010u
#define DT_SINGLELINE 0x0020u
#define DT_NOCLIP 0x0100u
#define DT_CALCRECT 0x0400u
#define DT_NOPREFIX 0x0800u
#define FW_DONTCARE 0
#define FW_THIN 100
#define FW_LIGHT 300
#define FW_MEDIUM 500
#define FW_SEMIBOLD 600
#define FW_HEAVY 900
#define ANSI_CHARSET 0
#define OUT_TT_PRECIS 4
#define ANTIALIASED_QUALITY 4
#define CLEARTYPE_QUALITY 5
#define DEFAULT_QUALITY 0
#define FF_DONTCARE 0x00
#define FF_ROMAN 0x10
#define FF_SWISS 0x20
#define FF_MODERN 0x30
#define FIXED_PITCH 1
#define VARIABLE_PITCH 2

static inline BOOL SetProcessDPIAware(void) { return TRUE; }
#define VK_PAUSE 0x13
#define VK_CAPITAL 0x14
#define VK_SNAPSHOT 0x2C
#define VK_LWIN 0x5B
#define VK_RWIN 0x5C
#define VK_APPS 0x5D
#define VK_NUMLOCK 0x90
#define VK_SCROLL 0x91
#define VK_LSHIFT 0xA0
#define VK_RSHIFT 0xA1
#define VK_LCONTROL 0xA2
#define VK_RCONTROL 0xA3
#define VK_LMENU 0xA4
#define VK_RMENU 0xA5
#define VK_OEM_1 0xBA
#define VK_OEM_PLUS 0xBB
#define VK_OEM_COMMA 0xBC
#define VK_OEM_MINUS 0xBD
#define VK_OEM_PERIOD 0xBE
#define VK_OEM_2 0xBF
#define VK_OEM_3 0xC0
#define VK_OEM_4 0xDB
#define VK_OEM_5 0xDC
#define VK_OEM_6 0xDD
#define VK_OEM_7 0xDE
#define ZeroMemory(destination, length) memset((destination), 0, (length))
#define FillMemory(destination, length, fill) memset((destination), (fill), (length))
#define CopyMemory(destination, source, length) memcpy((destination), (source), (length))
#define MoveMemory(destination, source, length) memmove((destination), (source), (length))

static inline BOOL SetRect(RECT *rect, INT left, INT top, INT right, INT bottom) {
    if (!rect) return FALSE;
    rect->left = left, rect->top = top, rect->right = right, rect->bottom = bottom;
    return TRUE;
}
static inline BOOL SetRectEmpty(RECT *rect) { return SetRect(rect, 0, 0, 0, 0); }
static inline BOOL IsRectEmpty(const RECT *rect) {
    return !rect || rect->right <= rect->left || rect->bottom <= rect->top;
}
static inline BOOL PtInRect(const RECT *rect, POINT point) {
    return rect && point.x >= rect->left && point.x < rect->right && point.y >= rect->top && point.y < rect->bottom;
}
static inline BOOL OffsetRect(RECT *rect, INT dx, INT dy) {
    if (!rect) return FALSE;
    return SetRect(rect, rect->left + dx, rect->top + dy, rect->right + dx, rect->bottom + dy);
}
static inline BOOL InflateRect(RECT *rect, INT dx, INT dy) {
    if (!rect) return FALSE;
    return SetRect(rect, rect->left - dx, rect->top - dy, rect->right + dx, rect->bottom + dy);
}
static inline BOOL IntersectRect(RECT *result, const RECT *first, const RECT *second) {
    if (!result || !first || !second) return FALSE;
    SetRect(result, first->left > second->left ? first->left : second->left,
            first->top > second->top ? first->top : second->top,
            first->right < second->right ? first->right : second->right,
            first->bottom < second->bottom ? first->bottom : second->bottom);
    if (!IsRectEmpty(result)) return TRUE;
    SetRectEmpty(result);
    return FALSE;
}

typedef struct SYSTEMTIME {
    WORD wYear, wMonth, wDayOfWeek, wDay, wHour, wMinute, wSecond, wMilliseconds;
} SYSTEMTIME;
typedef SYSTEMTIME *LPSYSTEMTIME;
void GetLocalTime(SYSTEMTIME *time);
DWORD GetEnvironmentVariableA(LPCSTR name, LPSTR buffer, DWORD size);
DWORD GetEnvironmentVariableW(LPCWSTR name, LPWSTR buffer, DWORD size);
void GetSystemTime(SYSTEMTIME *time);

#define SND_SYNC 0x0000u
#define SND_ASYNC 0x0001u
#define SND_NODEFAULT 0x0002u
#define SND_MEMORY 0x0004u
#define SND_LOOP 0x0008u
#define SND_NOSTOP 0x0010u
#define SND_PURGE 0x0040u
#define SND_NOWAIT 0x00002000u
#define SND_ALIAS 0x00010000u
#define SND_FILENAME 0x00020000u
#define DT_END_ELLIPSIS 0x8000u
BOOL PlaySoundA(LPCSTR sound, HMODULE module, DWORD flags);
BOOL PlaySoundW(LPCWSTR sound, HMODULE module, DWORD flags);

COLORREF SetDCBrushColor(HDC dc, COLORREF color);
COLORREF SetDCPenColor(HDC dc, COLORREF color);
HBITMAP CreateCompatibleBitmap(HDC dc, INT width, INT height);
BOOL AlphaBlend(HDC dest, INT destX, INT destY, INT destWidth, INT destHeight,
                HDC source, INT sourceX, INT sourceY, INT sourceWidth, INT sourceHeight, BLENDFUNCTION blend);
INT DrawTextW(HDC dc, LPCWSTR text, INT length, RECT *rect, UINT format);
INT DrawTextA(HDC dc, LPCSTR text, INT length, RECT *rect, UINT format);

FILE *_wfopen(LPCWSTR fileName, LPCWSTR mode);
#ifdef __cplusplus
}
#endif

#ifdef __cplusplus
namespace fca_win32 {
#ifdef __cplusplus
extern "C" {
#endif
UINT_PTR (SetTimer)(HWND window, UINT_PTR id, UINT interval, TIMERPROC callback);
#ifdef __cplusplus
}
#endif
}
#define SetTimer(...) fca_win32::SetTimer(__VA_ARGS__)
#else
UINT_PTR SetTimer(HWND window, UINT_PTR id, UINT interval, TIMERPROC callback);
#endif

static inline int wsprintfA(char *out, const char *format, ...) {
    va_list arguments;
    va_start(arguments, format);
    const int written = vsnprintf(out, 1024, format, arguments);
    va_end(arguments);
    return written < 1024 ? written : 1023;
}
#ifndef UNICODE
#define wsprintf wsprintfA
#endif

#ifdef UNICODE
#define MAKEINTRESOURCE(id) MAKEINTRESOURCEW(id)
#define TEXT(value) FCA_WIN32_WIDE_LITERAL(value)
typedef WNDCLASSW WNDCLASS;
typedef WNDCLASSEXW WNDCLASSEX;
typedef CREATESTRUCTW CREATESTRUCT;
typedef LPWNDCLASSW LPWNDCLASS;
typedef LPWNDCLASSEXW LPWNDCLASSEX;
typedef LPCREATESTRUCTW LPCREATESTRUCT;
#define RegisterClass RegisterClassW
#define RegisterClassEx RegisterClassExW
#define UnregisterClass UnregisterClassW
#define CreateWindowEx CreateWindowExW
#define CreateWindow CreateWindowW
#define CreateEvent CreateEventW
#define DefWindowProc DefWindowProcW
#define PeekMessage PeekMessageW
#define GetMessage GetMessageW
#define DispatchMessage DispatchMessageW
#define PostMessage PostMessageW
#define SendMessage SendMessageW
#define SetWindowText SetWindowTextW
#define LoadCursor LoadCursorW
#define LoadIcon LoadIconW
#define MessageBox MessageBoxW
#define SetWindowLongPtr SetWindowLongPtrW
#define GetWindowLongPtr GetWindowLongPtrW
#define GetModuleHandle GetModuleHandleW
#define LoadLibrary LoadLibraryW
#define DeleteFile DeleteFileW
#define CreateFont CreateFontW
#define TextOut TextOutW
#define DrawText DrawTextW
#define PlaySound PlaySoundW
#define GetEnvironmentVariable GetEnvironmentVariableW
#define GetTextExtentPoint32 GetTextExtentPoint32W
#define GetObject GetObjectW
#define OutputDebugString OutputDebugStringW
#define lstrlen lstrlenW
#define lstrcpy lstrcpyW
#else
#define MAKEINTRESOURCE(id) MAKEINTRESOURCEA(id)
#define TEXT(value) value
typedef WNDCLASSA WNDCLASS;
typedef WNDCLASSEXA WNDCLASSEX;
typedef CREATESTRUCTA CREATESTRUCT;
typedef LPWNDCLASSA LPWNDCLASS;
typedef LPWNDCLASSEXA LPWNDCLASSEX;
typedef LPCREATESTRUCTA LPCREATESTRUCT;
#define RegisterClass RegisterClassA
#define RegisterClassEx RegisterClassExA
#define UnregisterClass UnregisterClassA
#define CreateWindowEx CreateWindowExA
#define CreateWindow CreateWindowA
#define CreateEvent CreateEventA
#define DefWindowProc DefWindowProcA
#define PeekMessage PeekMessageA
#define GetMessage GetMessageA
#define DispatchMessage DispatchMessageA
#define PostMessage PostMessageA
#define SendMessage SendMessageA
#define SetWindowText SetWindowTextA
#define LoadCursor LoadCursorA
#define LoadIcon LoadIconA
#define MessageBox MessageBoxA
#define SetWindowLongPtr SetWindowLongPtrA
#define GetWindowLongPtr GetWindowLongPtrA
#define GetModuleHandle GetModuleHandleA
#define LoadLibrary LoadLibraryA
#define DeleteFile DeleteFileA
#define CreateFont CreateFontA
#define TextOut TextOutA
#define DrawText DrawTextA
#define PlaySound PlaySoundA
#define GetEnvironmentVariable GetEnvironmentVariableA
#define GetTextExtentPoint32 GetTextExtentPoint32A
#define GetObject GetObjectA
#define OutputDebugString OutputDebugStringA
#define lstrlen lstrlenA
#define lstrcpy lstrcpyA
#endif

#ifdef __cplusplus
extern "C" {
#endif
int WINAPI WinMain(HINSTANCE instance, HINSTANCE previous, LPSTR commandLine, int show);
int WINAPI wWinMain(HINSTANCE instance, HINSTANCE previous, LPWSTR commandLine, int show);
#ifdef __cplusplus
}
#endif

#ifdef __ANDROID__
#include <SDL_main.h>
#endif

#endif
