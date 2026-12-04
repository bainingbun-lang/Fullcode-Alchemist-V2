#include "windows.h"

#include <atomic>
#include <chrono>
#include <condition_variable>
#include <cstdio>
#include <memory>
#include <mutex>
#include <new>
#include <system_error>
#include <thread>

namespace {

struct ThreadState {
    std::mutex mutex;
    std::condition_variable completion;
    DWORD exit_code = 0;
    DWORD thread_id = 0;
    bool completed = false;
};

struct ThreadHandle {
    std::thread worker;
    std::shared_ptr<ThreadState> state;
};

thread_local DWORD last_error = 0;
thread_local DWORD current_thread_id = 0;
std::atomic<DWORD> next_thread_id{1};
constexpr DWORD error_invalid_handle = 6;
constexpr DWORD error_not_enough_memory = 8;
constexpr DWORD error_invalid_parameter = 87;
constexpr DWORD wait_failed = 0xFFFFFFFFu;

DWORD allocate_thread_id() {
    return next_thread_id.fetch_add(1, std::memory_order_relaxed);
}

void run_thread(std::shared_ptr<ThreadState> state, LPTHREAD_START_ROUTINE start_address,
                LPVOID argument) {
    current_thread_id = state->thread_id;
    const DWORD exit_code = start_address(argument);
    {
        std::lock_guard<std::mutex> lock(state->mutex);
        state->exit_code = exit_code;
        state->completed = true;
    }
    state->completion.notify_all();
}

}

extern "C" {

DWORD GetLastError() {
    return last_error;
}

void SetLastError(DWORD error) {
    last_error = error;
}

HANDLE CreateThread(LPSECURITY_ATTRIBUTES, SIZE_T, LPTHREAD_START_ROUTINE startAddress,
                    LPVOID argument, DWORD, LPDWORD threadId) {
    if (!startAddress) {
        SetLastError(error_invalid_parameter);
        return nullptr;
    }
    try {
        auto handle = std::make_unique<ThreadHandle>();
        handle->state = std::make_shared<ThreadState>();
        handle->state->thread_id = allocate_thread_id();
        handle->worker = std::thread(run_thread, handle->state, startAddress, argument);
        if (threadId) {
            *threadId = handle->state->thread_id;
        }
        return handle.release();
    } catch (const std::bad_alloc &) {
        SetLastError(error_not_enough_memory);
    } catch (const std::system_error &) {
        SetLastError(error_not_enough_memory);
    }
    return nullptr;
}

DWORD WaitForSingleObject(HANDLE handle, DWORD milliseconds) {
    if (!handle) {
        SetLastError(error_invalid_handle);
        return wait_failed;
    }
    auto state = static_cast<ThreadHandle *>(handle)->state;
    std::unique_lock<std::mutex> lock(state->mutex);
    const auto completed = [&state] { return state->completed; };
    if (milliseconds == INFINITE) {
        state->completion.wait(lock, completed);
        return WAIT_OBJECT_0;
    }
    if (!state->completion.wait_for(lock, std::chrono::milliseconds(milliseconds), completed)) {
        return WAIT_TIMEOUT;
    }
    return WAIT_OBJECT_0;
}

BOOL CloseHandle(HANDLE handle) {
    if (!handle) {
        SetLastError(error_invalid_handle);
        return FALSE;
    }
    auto *thread = static_cast<ThreadHandle *>(handle);
    if (thread->worker.joinable()) {
        thread->worker.detach();
    }
    delete thread;
    return TRUE;
}

DWORD GetCurrentThreadId() {
    if (!current_thread_id) {
        current_thread_id = allocate_thread_id();
    }
    return current_thread_id;
}

void OutputDebugStringA(LPCSTR text) {
    if (text) {
        std::fputs(text, stderr);
        std::fflush(stderr);
    }
}

}
