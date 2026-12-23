#pragma once
#include <sys/types.h>
typedef unsigned long ulong;
typedef unsigned short ushort;
#if __ANDROID_API__ < 34
#define HAVE_COPY_FILE_RANGE 0
#endif
