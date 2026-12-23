#include "mmsystem.h"

#include <SDL.h>
#include <cerrno>
#include <chrono>
#include <condition_variable>
#include <cstdlib>
#include <cwctype>
#include <map>
#include <memory>
#include <mutex>
#include <string>
#include <string_view>
#include <thread>
#include <vector>

namespace {
using Clock = std::chrono::steady_clock;
enum class TimeFormat { milliseconds, samples, bytes };
struct Wave {
    UINT id = 0;
    SDL_AudioSpec spec{};
    std::unique_ptr<Uint8, decltype(&SDL_FreeWAV)> samples{nullptr, SDL_FreeWAV};
    Uint32 length = 0, position = 0, start = 0;
    SDL_AudioDeviceID output = 0;
    HWND callback = nullptr;
    bool repeat = false;
    Clock::time_point drain_at{};
    TimeFormat format = TimeFormat::milliseconds;
    Uint32 frame_size() const { return spec.channels * (SDL_AUDIO_BITSIZE(spec.format) / 8); }
    bool fill_repeat() {
        const auto segment = length - start;
        for (auto queued = SDL_GetQueuedAudioSize(output); queued < 2 * spec.samples * frame_size();
             queued += segment) {
            if (SDL_QueueAudio(output, samples.get() + start, segment)) return false;
        }
        return true;
    }
    void finish(WPARAM status) {
        if (output) {
            SDL_CloseAudioDevice(output);
            SDL_QuitSubSystem(SDL_INIT_AUDIO);
            output = 0;
        }
        if (callback) {
            PostMessageW(callback, MM_MCINOTIFY, status, id);
            callback = nullptr;
        }
    }
};
struct Playback {
    std::mutex mutex;
    std::condition_variable changed;
    std::map<std::wstring, Wave> waves;
    UINT next_id = 1;
    bool shutdown = false;
    std::thread worker;
    ~Playback() {
        std::unique_lock<std::mutex> lock(mutex);
        shutdown = true;
        lock.unlock();
        changed.notify_one();
        if (worker.joinable()) worker.join();
        for (auto &[alias, wave] : waves) {
            wave.callback = nullptr;
            wave.finish(MCI_NOTIFY_ABORTED);
        }
    }
    void monitor() {
        std::unique_lock<std::mutex> lock(mutex);
        while (!shutdown) {
            bool playing = false;
            for (auto &[alias, wave] : waves) {
                if (!wave.output) continue;
                if (SDL_GetAudioDeviceStatus(wave.output) == SDL_AUDIO_STOPPED) {
                    wave.finish(MCI_NOTIFY_FAILURE);
                } else if (wave.repeat) {
                    if (!wave.fill_repeat()) wave.finish(MCI_NOTIFY_FAILURE);
                } else if (SDL_GetQueuedAudioSize(wave.output) == 0) {
                    const auto now = Clock::now();
                    if (wave.drain_at == Clock::time_point{})
                        wave.drain_at = now + std::chrono::microseconds(1 + 1000000LL * wave.spec.samples / wave.spec.freq);
                    if (now >= wave.drain_at) {
                        wave.position = wave.length;
                        wave.finish(MCI_NOTIFY_SUCCESSFUL);
                    }
                }
                playing |= wave.output != 0;
            }
            if (playing) changed.wait_for(lock, std::chrono::milliseconds(5));
            else changed.wait(lock);
        }
    }
};
MCIERROR tokenize(LPCWSTR command, std::vector<std::wstring> &words) {
    while (*command) {
        while (iswspace(*command)) ++command;
        if (!*command) break;
        const bool quoted = *command == L'"';
        if (quoted) ++command;
        const auto *start = command;
        while (*command && (quoted ? *command != L'"' : !iswspace(*command))) ++command;
        if (quoted && !*command) return MCIERR_NO_CLOSING_QUOTE;
        words.emplace_back(start, command);
        if (quoted && *++command && !iswspace(*command)) return MCIERR_UNRECOGNIZED_KEYWORD;
    }
    return words.empty() ? MCIERR_MISSING_COMMAND_STRING : 0;
}

MCIERROR open_wave(Playback &playback, const std::vector<std::wstring> &words) {
    if (words.size() < 2 || words[1].empty()) return MCIERR_FILENAME_REQUIRED;
    if (words.size() < 6) return MCIERR_MISSING_PARAMETER;
    if (words.size() != 6 || words[2] != L"type" || words[4] != L"alias")
        return MCIERR_UNRECOGNIZED_KEYWORD;
    if (words[3] != L"waveaudio") return MCIERR_DEVICE_NOT_INSTALLED;
    if (words[5].empty() || words[5] == L"all") return MCIERR_INVALID_DEVICE_NAME;
    if (playback.waves.count(words[5])) return MCIERR_DUPLICATE_ALIAS;
    FILE *file = _wfopen(words[1].c_str(), L"rb");
    if (!file) return errno == ENOENT || errno == ENOTDIR ? MCIERR_FILE_NOT_FOUND : MCIERR_INVALID_FILE;
    SDL_RWops *source = SDL_RWFromFP(file, SDL_TRUE);
    if (!source) { fclose(file); return MCIERR_OUT_OF_MEMORY; }
    Wave wave;
    Uint8 *samples = nullptr;
    if (!SDL_LoadWAV_RW(source, SDL_TRUE, &wave.spec, &samples, &wave.length)) return MCIERR_INVALID_FILE;
    wave.samples.reset(samples);
    if (!wave.frame_size() || wave.length < wave.frame_size()) return MCIERR_INVALID_FILE;
    wave.spec.samples = 512;
    wave.id = playback.next_id++;
    playback.waves.emplace(words[5], std::move(wave));
    return 0;
}

MCIERROR play_wave(Playback &playback, Wave &wave, const std::vector<std::wstring> &words,
                   HWND callback) {
    bool repeat = false, notify = false;
    Uint32 start = wave.position;
    for (size_t i = 2; i < words.size(); ++i) {
        if (words[i] == L"repeat") {
            if (repeat) return MCIERR_DUPLICATE_FLAGS;
            repeat = true;
        } else if (words[i] == L"notify") {
            if (notify) return MCIERR_DUPLICATE_FLAGS;
            notify = true;
        } else if (words[i] == L"from") {
            if (++i == words.size()) return MCIERR_MISSING_PARAMETER;
            const auto &number = words[i];
            if (number.empty() || number.find_first_not_of(L"0123456789") != std::wstring::npos)
                return MCIERR_BAD_INTEGER;
            errno = 0;
            const auto value = wcstoull(number.c_str(), nullptr, 10);
            if (errno == ERANGE || value > UINT32_MAX) return MCIERR_OUTOFRANGE;
            auto frames = value;
            if (wave.format == TimeFormat::milliseconds) frames = value * wave.spec.freq / 1000;
            if (wave.format == TimeFormat::bytes) frames = value / wave.frame_size();
            if (frames >= wave.length / wave.frame_size()) return MCIERR_OUTOFRANGE;
            start = static_cast<Uint32>(frames * wave.frame_size());
        } else {
            return MCIERR_UNRECOGNIZED_KEYWORD;
        }
    }
    if (start == wave.length) return MCIERR_OUTOFRANGE;
    if (!playback.worker.joinable()) playback.worker = std::thread(&Playback::monitor, &playback);
    wave.finish(notify ? MCI_NOTIFY_SUPERSEDED : MCI_NOTIFY_ABORTED);
    if (SDL_InitSubSystem(SDL_INIT_AUDIO)) return MCIERR_HARDWARE;
    SDL_AudioSpec obtained{};
    wave.output = SDL_OpenAudioDevice(nullptr, 0, &wave.spec, &obtained, SDL_AUDIO_ALLOW_SAMPLES_CHANGE);
    if (!wave.output) {
        SDL_QuitSubSystem(SDL_INIT_AUDIO);
        return MCIERR_HARDWARE;
    }
    wave.start = start;
    wave.repeat = repeat;
    wave.spec.samples = obtained.samples;
    wave.drain_at = {};
    const bool queued = repeat ? wave.fill_repeat()
        : SDL_QueueAudio(wave.output, wave.samples.get() + start, wave.length - start) == 0;
    if (!queued) {
        wave.finish(MCI_NOTIFY_FAILURE);
        return MCIERR_HARDWARE;
    }
    wave.callback = notify ? callback : nullptr;
    SDL_PauseAudioDevice(wave.output, 0);
    playback.changed.notify_one();
    return 0;
}

}
extern "C" MCIERROR mciSendStringW(LPCWSTR command, LPWSTR result, UINT resultLength, HWND callback) {
    try {
        if (result && resultLength) result[0] = L'\0';
        if (!command) return MCIERR_MISSING_COMMAND_STRING;
        std::vector<std::wstring> words;
        if (const auto error = tokenize(command, words)) return error;
        const auto &verb = words[0];
        for (size_t i = 0; i < words.size(); ++i) {
            if (i == 1 && verb == L"open") continue;
            for (auto &letter : words[i]) letter = static_cast<WCHAR>(towlower(letter));
        }
        static Playback playback;
        std::lock_guard<std::mutex> lock(playback.mutex);
        if (verb == L"open") return open_wave(playback, words);
        if (verb != L"play" && verb != L"stop" && verb != L"close" && verb != L"seek" &&
            verb != L"status" && verb != L"set") return MCIERR_UNRECOGNIZED_COMMAND;
        if (words.size() < 2) return MCIERR_MISSING_PARAMETER;
        const auto entry = playback.waves.find(words[1]);
        if (entry == playback.waves.end()) return MCIERR_INVALID_DEVICE_NAME;
        auto &wave = entry->second;
        if (verb == L"play") return play_wave(playback, wave, words, callback);
        if (verb == L"status" && words.size() == 3 && words[2] == L"mode") {
            const std::wstring_view mode = wave.output ? L"playing" : L"stopped";
            if (!result || resultLength <= mode.size()) return MCIERR_PARAM_OVERFLOW;
            mode.copy(result, mode.size());
            result[mode.size()] = L'\0';
        } else if (verb == L"seek" && words.size() == 4 &&
                   words[2] == L"to" && words[3] == L"start") {
            wave.finish(MCI_NOTIFY_ABORTED);
            wave.position = 0;
        } else if (verb == L"set" && words.size() == 5 && words[2] == L"time" &&
                   words[3] == L"format") {
            if (words[4] == L"milliseconds") wave.format = TimeFormat::milliseconds;
            else if (words[4] == L"samples") wave.format = TimeFormat::samples;
            else if (words[4] == L"bytes") wave.format = TimeFormat::bytes;
            else return MCIERR_BAD_TIME_FORMAT;
        } else if (verb == L"stop" && words.size() == 2) {
            if (wave.output) {
                SDL_PauseAudioDevice(wave.output, 1);
                const auto queued = SDL_GetQueuedAudioSize(wave.output);
                const auto segment = wave.length - wave.start;
                wave.position = wave.repeat ? wave.start + (segment - queued % segment) % segment
                                            : wave.length - queued;
            }
            wave.finish(MCI_NOTIFY_ABORTED);
        } else if (verb == L"close" && words.size() == 2) {
            wave.finish(MCI_NOTIFY_ABORTED);
            playback.waves.erase(entry);
        } else {
            return MCIERR_UNRECOGNIZED_KEYWORD;
        }
        return 0;
    } catch (const std::bad_alloc &) {
        return MCIERR_OUT_OF_MEMORY;
    } catch (const std::system_error &) {
        return MCIERR_HARDWARE;
    }
}
