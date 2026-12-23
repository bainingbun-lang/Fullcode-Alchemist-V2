#ifndef FCA_WIN32_MEMORY_H
#define FCA_WIN32_MEMORY_H

#include <stddef.h>

#ifdef __cplusplus
extern "C" {
#endif

void *_aligned_malloc(size_t size, size_t alignment);
void _aligned_free(void *memory);

#ifdef __cplusplus
}
#endif

#endif
