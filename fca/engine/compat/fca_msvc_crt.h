#ifndef FCA_MSVC_CRT_H
#define FCA_MSVC_CRT_H
#include <errno.h>
#include <stdarg.h>
#include <stdio.h>
#include <string.h>
#include <strings.h>
#include <wchar.h>

#define _stricmp strcasecmp
#define _strnicmp strncasecmp
#define _snprintf snprintf

static inline int fca_fopen_s(FILE **file, const char *name, const char *mode) {
    *file = fopen(name, mode);
    return *file ? 0 : errno;
}
static inline int fca_strcpy_s(char *out, size_t size, const char *in) {
    if (!out || !size) return EINVAL;
    if (!in || strlen(in) >= size) { out[0] = 0; return ERANGE; }
    memcpy(out, in, strlen(in) + 1);
    return 0;
}
static inline int fca_strcat_s(char *out, size_t size, const char *in) {
    size_t used = out ? strnlen(out, size) : size;
    if (used >= size) return EINVAL;
    return fca_strcpy_s(out + used, size - used, in);
}
static inline int fca_sprintf_s(char *out, size_t size, const char *format, ...) {
    va_list arguments;
    va_start(arguments, format);
    int written = vsnprintf(out, size, format, arguments);
    va_end(arguments);
    if (written < 0 || (size_t)written >= size) { if (size) out[0] = 0; return -1; }
    return written;
}
/* MSVC wide formats read %s and %c as wide arguments; POSIX needs %ls and %lc. */
static inline int fca_vswprintf_s(wchar_t *out, size_t size, const wchar_t *format, va_list arguments) {
    wchar_t posix[1024];
    size_t used = 0;
    if (!out || !size) return -1;
    out[0] = 0;
    while (*format && used + 4 < 1024) {
        wchar_t current = posix[used++] = *format++;
        if (current != L'%') continue;
        while (*format && wcschr(L"-+ #.*0123456789", *format) && used + 4 < 1024) posix[used++] = *format++;
        if (*format == L's' || *format == L'c') posix[used++] = L'l';
        if (*format == L'S' || *format == L'C') posix[used++] = *format++ == L'S' ? L's' : L'c';
        else if (*format == L'%') posix[used++] = *format++;
    }
    if (*format) return -1;
    posix[used] = 0;
    int written = vswprintf(out, size, posix, arguments);
    if (written < 0 || (size_t)written >= size) { out[0] = 0; return -1; }
    return written;
}
static inline int fca_swprintf_s(wchar_t *out, size_t size, const wchar_t *format, ...) {
    va_list arguments;
    va_start(arguments, format);
    int written = fca_vswprintf_s(out, size, format, arguments);
    va_end(arguments);
    return written;
}
#define fopen_s fca_fopen_s

#ifdef __cplusplus
template <class... Args> int sprintf_s(char *out, size_t size, const char *format, Args... args) {
    return fca_sprintf_s(out, size, format, args...);
}
template <size_t Size, class... Args> int sprintf_s(char (&out)[Size], const char *format, Args... args) {
    return fca_sprintf_s(out, Size, format, args...);
}
template <class... Args> int swprintf_s(wchar_t *out, size_t size, const wchar_t *format, Args... args) {
    return fca_swprintf_s(out, size, format, args...);
}
template <size_t Size, class... Args> int swprintf_s(wchar_t (&out)[Size], const wchar_t *format, Args... args) {
    return fca_swprintf_s(out, Size, format, args...);
}
static inline int strcpy_s(char *out, size_t size, const char *in) { return fca_strcpy_s(out, size, in); }
template <size_t Size> int strcpy_s(char (&out)[Size], const char *in) { return fca_strcpy_s(out, Size, in); }
static inline int strcat_s(char *out, size_t size, const char *in) { return fca_strcat_s(out, size, in); }
template <size_t Size> int strcat_s(char (&out)[Size], const char *in) { return fca_strcat_s(out, Size, in); }
#else
#define sprintf_s fca_sprintf_s
#define swprintf_s fca_swprintf_s
#define strcpy_s fca_strcpy_s
#define strcat_s fca_strcat_s
#endif
#endif
