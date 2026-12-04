#include "mmsystem.h"
#include <chrono>
#include <condition_variable>
#include <memory>
#include <mutex>
#include <thread>
#include <unordered_map>
namespace {
struct Timer {
    std::mutex mutex;
    std::condition_variable changed;
    bool stopping = false;
    bool finished = false;
    std::thread::id worker;
};
struct Registry { std::mutex mutex; std::unordered_map<UINT, std::shared_ptr<Timer>> timers; UINT next_id = 1; };
Registry &registry() { static auto *value = new Registry; return *value; }
void run_timer(std::shared_ptr<Timer> timer, UINT id, UINT delay, LPTIMECALLBACK callback,
               DWORD_PTR user, UINT flags) {
    std::unique_lock<std::mutex> lock(timer->mutex);
    timer->worker = std::this_thread::get_id();
    do {
        if (timer->changed.wait_for(lock, std::chrono::milliseconds(delay),
                                    [&] { return timer->stopping; })) break;
        lock.unlock();
        if (!(flags & TIME_CALLBACK_EVENT_SET)) callback(id, 0, user, 0, 0);
        else SetEvent(reinterpret_cast<HANDLE>(callback));
        lock.lock();
    } while (flags & TIME_PERIODIC);
    timer->finished = true;
    lock.unlock();
    timer->changed.notify_all();
    auto &state = registry();
    std::lock_guard<std::mutex> registry_lock(state.mutex);
    auto found = state.timers.find(id);
    if (found != state.timers.end() && found->second == timer) state.timers.erase(found);
}
}
extern "C" MMRESULT timeSetEvent(UINT delay, UINT, LPTIMECALLBACK callback,
                                  DWORD_PTR user, UINT flags) {
    if (!delay || !callback ||
        (flags & ~(TIME_PERIODIC | TIME_CALLBACK_EVENT_SET | TIME_KILL_SYNCHRONOUS))) return 0;
    UINT id = 0;
    std::shared_ptr<Timer> timer;
    try {
        timer = std::make_shared<Timer>();
        {
            auto &state = registry();
            std::lock_guard<std::mutex> lock(state.mutex);
            do { id = state.next_id++; } while (!id || state.timers.count(id));
            state.timers.emplace(id, timer);
        }
        std::thread(run_timer, timer, id, delay, callback, user, flags).detach();
    } catch (...) {
        if (id) {
            auto &state = registry();
            std::lock_guard<std::mutex> lock(state.mutex);
            auto found = state.timers.find(id);
            if (found != state.timers.end() && found->second == timer) state.timers.erase(found);
        }
        return 0;
    }
    return id;
}
extern "C" MMRESULT timeKillEvent(UINT id) {
    std::shared_ptr<Timer> timer;
    auto &state = registry();
    std::unique_lock<std::mutex> registry_lock(state.mutex);
    auto found = state.timers.find(id);
    if (found == state.timers.end()) return MMSYSERR_INVALPARAM;
    timer = found->second;
    std::unique_lock<std::mutex> lock(timer->mutex);
    if (timer->finished) return MMSYSERR_INVALPARAM;
    timer->stopping = true;
    registry_lock.unlock();
    timer->changed.notify_all();
    if (timer->worker != std::this_thread::get_id())
        timer->changed.wait(lock, [&] { return timer->finished; });
    return TIMERR_NOERROR;
}
