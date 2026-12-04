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
#include <unordered_map>

namespace {

enum class HandleKind {
    thread,
    event
};

struct Handle {
    explicit Handle(HandleKind handle_kind) : kind(handle_kind) {}
    virtual ~Handle() = default;
    HandleKind kind;
};

struct ThreadState {
    std::mutex mutex;
    std::condition_variable completion;
    DWORD exit_code = 0;
    DWORD thread_id = 0;
    bool completed = false;
};

struct ThreadHandle : Handle {
    ThreadHandle() : Handle(HandleKind::thread) {}
    std::shared_ptr<ThreadState> state;
};

struct EventHandle : Handle {
    EventHandle(bool manual_reset, bool initial_state)
        : Handle(HandleKind::event), manual_reset(manual_reset), signaled(initial_state) {}
    std::mutex mutex;
    std::condition_variable changed;
    bool manual_reset;
    bool signaled;
};

thread_local DWORD last_error = 0;
thread_local DWORD current_thread_id = 0;
std::atomic<DWORD> next_thread_id{1};
std::mutex handles_mutex;
std::unordered_map<HANDLE, std::shared_ptr<Handle>> handles;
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

HANDLE register_handle(std::shared_ptr<Handle> handle) {
    HANDLE value = handle.get();
    std::lock_guard<std::mutex> lock(handles_mutex);
    handles.emplace(value, std::move(handle));
    return value;
}

std::shared_ptr<Handle> find_handle(HANDLE value) {
    std::lock_guard<std::mutex> lock(handles_mutex);
    const auto found = handles.find(value);
    return found == handles.end() ? nullptr : found->second;
}

std::shared_ptr<Handle> remove_handle(HANDLE value) {
    std::lock_guard<std::mutex> lock(handles_mutex);
    const auto found = handles.find(value);
    if (found == handles.end()) {
        return nullptr;
    }
    auto handle = std::move(found->second);
    handles.erase(found);
    return handle;
}

HANDLE create_event(LPSECURITY_ATTRIBUTES attributes, BOOL manual_reset, BOOL initial_state,
                    const void *name) {
    if (attributes || name) {
        SetLastError(error_invalid_parameter);
        return nullptr;
    }
    try {
        return register_handle(std::make_shared<EventHandle>(manual_reset != FALSE,
                                                              initial_state != FALSE));
    } catch (const std::bad_alloc &) {
        SetLastError(error_not_enough_memory);
        return nullptr;
    }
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
        auto handle = std::make_shared<ThreadHandle>();
        handle->state = std::make_shared<ThreadState>();
        handle->state->thread_id = allocate_thread_id();
        HANDLE value = register_handle(handle);
        std::thread worker;
        try {
            worker = std::thread(run_thread, handle->state, startAddress, argument);
            worker.detach();
        } catch (...) {
            remove_handle(value);
            if (worker.joinable()) {
                worker.join();
            }
            throw;
        }
        if (threadId) {
            *threadId = handle->state->thread_id;
        }
        return value;
    } catch (const std::bad_alloc &) {
        SetLastError(error_not_enough_memory);
    } catch (const std::system_error &) {
        SetLastError(error_not_enough_memory);
    }
    return nullptr;
}

HANDLE CreateEventA(LPSECURITY_ATTRIBUTES attributes, BOOL manualReset, BOOL initialState,
                    LPCSTR name) {
    return create_event(attributes, manualReset, initialState, name);
}

HANDLE CreateEventW(LPSECURITY_ATTRIBUTES attributes, BOOL manualReset, BOOL initialState,
                    LPCWSTR name) {
    return create_event(attributes, manualReset, initialState, name);
}

BOOL SetEvent(HANDLE event) {
    auto handle = find_handle(event);
    if (!handle || handle->kind != HandleKind::event) {
        SetLastError(error_invalid_handle);
        return FALSE;
    }
    auto state = std::static_pointer_cast<EventHandle>(handle);
    {
        std::lock_guard<std::mutex> lock(state->mutex);
        state->signaled = true;
    }
    if (state->manual_reset) {
        state->changed.notify_all();
    } else {
        state->changed.notify_one();
    }
    return TRUE;
}

BOOL ResetEvent(HANDLE event) {
    auto handle = find_handle(event);
    if (!handle || handle->kind != HandleKind::event) {
        SetLastError(error_invalid_handle);
        return FALSE;
    }
    auto state = std::static_pointer_cast<EventHandle>(handle);
    std::lock_guard<std::mutex> lock(state->mutex);
    state->signaled = false;
    return TRUE;
}

DWORD WaitForSingleObject(HANDLE value, DWORD milliseconds) {
    auto handle = find_handle(value);
    if (!handle) {
        SetLastError(error_invalid_handle);
        return wait_failed;
    }
    if (handle->kind == HandleKind::thread) {
        auto state = std::static_pointer_cast<ThreadHandle>(handle)->state;
        std::unique_lock<std::mutex> lock(state->mutex);
        const auto completed = [&state] { return state->completed; };
        if (milliseconds == INFINITE) {
            state->completion.wait(lock, completed);
            return WAIT_OBJECT_0;
        }
        return state->completion.wait_for(lock, std::chrono::milliseconds(milliseconds), completed)
                   ? WAIT_OBJECT_0 : WAIT_TIMEOUT;
    }

    auto state = std::static_pointer_cast<EventHandle>(handle);
    std::unique_lock<std::mutex> lock(state->mutex);
    const auto signaled = [&state] { return state->signaled; };
    bool ready;
    if (milliseconds == INFINITE) {
        state->changed.wait(lock, signaled);
        ready = true;
    } else {
        ready = state->changed.wait_for(lock, std::chrono::milliseconds(milliseconds), signaled);
    }
    if (!ready) {
        return WAIT_TIMEOUT;
    }
    if (!state->manual_reset) {
        state->signaled = false;
    }
    return WAIT_OBJECT_0;
}

BOOL CloseHandle(HANDLE value) {
    auto handle = remove_handle(value);
    if (!handle) {
        SetLastError(error_invalid_handle);
        return FALSE;
    }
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
