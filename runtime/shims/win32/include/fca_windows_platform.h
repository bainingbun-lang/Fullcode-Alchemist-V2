#ifndef FCA_WINDOWS_PLATFORM_H
#define FCA_WINDOWS_PLATFORM_H
/* libc++ and SDL choose their platform on first include, so _WIN32 is defined after them. */
#ifdef __cplusplus
#include <cstddef>
#endif
#include <SDL_platform.h>
#ifndef _WIN32
#define _WIN32 1
#endif
#ifndef WIN32
#define WIN32 1
#endif
#include "fca_win32_memory.h"
#endif
