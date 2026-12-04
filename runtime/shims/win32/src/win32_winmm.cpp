#include "mmsystem.h"

#include <algorithm>
#include <chrono>
#include <map>
#include <mutex>

namespace {

constexpr UINT no_cando = 97;
constexpr UINT base_resolution = 5;
const auto start = std::chrono::steady_clock::now();
std::map<UINT, unsigned> periods;
std::mutex period_mutex;
uint64_t last_time = 0;

UINT resolution() {
    if (periods.empty()) {
        return base_resolution;
    }
    return std::min(base_resolution, periods.begin()->first);
}

}

extern "C" MMRESULT timeBeginPeriod(UINT period) {
    if (!period) {
        return no_cando;
    }
    std::lock_guard<std::mutex> lock(period_mutex);
    ++periods[period];
    return MMSYSERR_NOERROR;
}

extern "C" MMRESULT timeEndPeriod(UINT period) {
    std::lock_guard<std::mutex> lock(period_mutex);
    const auto found = periods.find(period);
    if (found == periods.end()) {
        return no_cando;
    }
    if (--found->second == 0) {
        periods.erase(found);
    }
    return MMSYSERR_NOERROR;
}

extern "C" DWORD timeGetTime() {
    std::lock_guard<std::mutex> lock(period_mutex);
    const auto elapsed = std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now() - start).count();
    const auto step = resolution();
    const auto quantized = static_cast<uint64_t>((elapsed / step) * step);
    last_time = std::max(last_time, quantized);
    return static_cast<DWORD>(last_time);
}
