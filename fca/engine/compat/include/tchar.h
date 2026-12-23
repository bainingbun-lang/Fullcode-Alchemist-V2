#ifndef FCA_TCHAR_H
#define FCA_TCHAR_H
#include <windows.h>
#include <stdio.h>
#include <string.h>
#include <wchar.h>
#ifdef UNICODE
typedef wchar_t TCHAR;
#undef _T
#define _T(text) L##text
#define _tcslen wcslen
#define _stprintf swprintf
#define _tWinMain wWinMain
#else
typedef char TCHAR;
#undef _T
#define _T(text) text
#define _tcslen strlen
#define _stprintf sprintf
#define _tWinMain WinMain
#endif
#endif
