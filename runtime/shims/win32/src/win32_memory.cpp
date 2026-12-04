#include "windows.h"
#include "fca_win32_memory.h"

#include <cerrno>
#include <cstdlib>
#include <cstring>

namespace {

constexpr UINT zero_initialize = 0x0040u;

}

extern "C" {

void *_aligned_malloc(std::size_t size, std::size_t alignment) {
    if (size == 0 || alignment == 0 || (alignment & (alignment - 1)) != 0) {
        errno = EINVAL;
        return nullptr;
    }
    if (alignment < sizeof(void *)) {
        alignment = sizeof(void *);
    }

    void *memory = nullptr;
    const int status = posix_memalign(&memory, alignment, size);
    if (status != 0) {
        errno = status;
        return nullptr;
    }
    return memory;
}

void _aligned_free(void *memory) {
    std::free(memory);
}

HGLOBAL GlobalAlloc(UINT flags, SIZE_T bytes) {
    void *memory = std::malloc(bytes);
    if (memory && (flags & zero_initialize)) {
        std::memset(memory, 0, bytes);
    }
    return memory;
}

LPVOID GlobalLock(HGLOBAL memory) {
    return memory;
}

BOOL GlobalUnlock(HGLOBAL memory) {
    return memory != nullptr;
}

HGLOBAL GlobalFree(HGLOBAL memory) {
    std::free(memory);
    return nullptr;
}

}
