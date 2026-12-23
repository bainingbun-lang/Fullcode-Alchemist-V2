#ifndef FCA_CRTDBG_H
#define FCA_CRTDBG_H
#include <assert.h>
#define _ASSERT(condition) assert(condition)
#define _ASSERTE(condition) assert(condition)
#define _CrtSetDbgFlag(flags) 0
#endif
