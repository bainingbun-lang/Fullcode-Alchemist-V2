#include "windows.h"
#include "fca_win32_memory.h"

#include <cerrno>
#include <cstddef>
#include <cstdlib>
#include <cstring>
#include <limits>

namespace {

constexpr UINT zero_initialize = 0x0040u;

struct alignas(std::max_align_t) HeapAllocationHeader {
    SIZE_T bytes;
};

HeapAllocationHeader *heap_header(LPVOID memory) {
    return static_cast<HeapAllocationHeader *>(memory) - 1;
}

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

LPVOID HeapAlloc(HANDLE, DWORD flags, SIZE_T bytes) {
    if (bytes > std::numeric_limits<SIZE_T>::max() - sizeof(HeapAllocationHeader)) {
        return nullptr;
    }
    auto *header = static_cast<HeapAllocationHeader *>(
        std::malloc(sizeof(HeapAllocationHeader) + bytes));
    if (!header) {
        return nullptr;
    }
    header->bytes = bytes;
    LPVOID memory = header + 1;
    if (flags & HEAP_ZERO_MEMORY) {
        std::memset(memory, 0, bytes);
    }
    return memory;
}

BOOL HeapFree(HANDLE, DWORD, LPVOID memory) {
    if (memory) {
        std::free(heap_header(memory));
    }
    return TRUE;
}

LPVOID HeapReAlloc(HANDLE heap, DWORD flags, LPVOID memory, SIZE_T bytes) {
    if (!memory) {
        return HeapAlloc(heap, flags, bytes);
    }
    if (bytes > std::numeric_limits<SIZE_T>::max() - sizeof(HeapAllocationHeader)) {
        return nullptr;
    }
    auto *header = heap_header(memory);
    const SIZE_T previous_bytes = header->bytes;
    header = static_cast<HeapAllocationHeader *>(
        std::realloc(header, sizeof(HeapAllocationHeader) + bytes));
    if (!header) {
        return nullptr;
    }
    header->bytes = bytes;
    LPVOID resized = header + 1;
    if ((flags & HEAP_ZERO_MEMORY) && bytes > previous_bytes) {
        std::memset(static_cast<BYTE *>(resized) + previous_bytes, 0,
                    bytes - previous_bytes);
    }
    return resized;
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
