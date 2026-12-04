#include "windows.h"

#include <chrono>
#include <cstdint>
#include <cstdlib>
#include <pthread.h>
#include <thread>

namespace {

using MonotonicClock = std::chrono::steady_clock;

uint64_t monotonic_nanoseconds() {
    const auto elapsed = MonotonicClock::now().time_since_epoch();
    return static_cast<uint64_t>(
        std::chrono::duration_cast<std::chrono::nanoseconds>(elapsed).count());
}

uint64_t monotonic_milliseconds() {
    return monotonic_nanoseconds() / 1'000'000;
}

pthread_mutex_t *section_mutex(LPCRITICAL_SECTION section) {
    return reinterpret_cast<pthread_mutex_t *>(section->storage);
}

}

extern "C" {

void Sleep(DWORD milliseconds) {
    std::this_thread::sleep_for(std::chrono::milliseconds(milliseconds));
}

DWORD GetTickCount() {
    return static_cast<DWORD>(monotonic_milliseconds());
}

uint64_t GetTickCount64() {
    return monotonic_milliseconds();
}

BOOL QueryPerformanceCounter(LARGE_INTEGER *count) {
    if (!count) {
        return FALSE;
    }
    count->QuadPart = static_cast<int64_t>(monotonic_nanoseconds());
    return TRUE;
}

BOOL QueryPerformanceFrequency(LARGE_INTEGER *frequency) {
    if (!frequency) {
        return FALSE;
    }
    frequency->QuadPart = 1'000'000'000;
    return TRUE;
}

void InitializeCriticalSection(LPCRITICAL_SECTION section) {
    static_assert(sizeof(pthread_mutex_t) <= sizeof(CRITICAL_SECTION));
    static_assert(alignof(pthread_mutex_t) <= alignof(CRITICAL_SECTION));
    pthread_mutexattr_t attributes;
    if (pthread_mutexattr_init(&attributes) != 0 ||
        pthread_mutexattr_settype(&attributes, PTHREAD_MUTEX_RECURSIVE) != 0) {
        std::abort();
    }
    const int result = pthread_mutex_init(section_mutex(section), &attributes);
    pthread_mutexattr_destroy(&attributes);
    if (result != 0) {
        std::abort();
    }
}

void EnterCriticalSection(LPCRITICAL_SECTION section) {
    if (pthread_mutex_lock(section_mutex(section)) != 0) {
        std::abort();
    }
}

void LeaveCriticalSection(LPCRITICAL_SECTION section) {
    if (pthread_mutex_unlock(section_mutex(section)) != 0) {
        std::abort();
    }
}

void DeleteCriticalSection(LPCRITICAL_SECTION section) {
    if (pthread_mutex_destroy(section_mutex(section)) != 0) {
        std::abort();
    }
}

}
