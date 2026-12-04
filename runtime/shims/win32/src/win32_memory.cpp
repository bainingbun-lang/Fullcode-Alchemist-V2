#include "windows.h"

#include <cstdlib>
#include <cstring>

namespace {

constexpr UINT zero_initialize = 0x0040u;

}

extern "C" {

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
