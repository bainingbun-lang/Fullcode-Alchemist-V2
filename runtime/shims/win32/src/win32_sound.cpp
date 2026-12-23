#include "win32_internal.h"

#include <cstdlib>
#include <cstring>
#include <ctime>
#include <string>
#include <sys/time.h>

namespace {

struct Playing {
    Uint8 *data = nullptr;
    Uint32 length = 0;
    Uint32 position = 0;
    bool loop = false;
    SDL_AudioDeviceID device = 0;
} playing;

void SDLCALL fill(void *, Uint8 *stream, int size) {
    std::memset(stream, 0, size);
    for (int done = 0; done < size;) {
        if (playing.position >= playing.length) {
            if (!playing.loop) {
                return;
            }
            playing.position = 0;
        }
        const auto count = std::min<Uint32>(size - done, playing.length - playing.position);
        std::memcpy(stream + done, playing.data + playing.position, count);
        playing.position += count;
        done += count;
    }
}

void stop() {
    if (playing.device) {
        SDL_CloseAudioDevice(playing.device);
    }
    SDL_FreeWAV(playing.data);
    playing = {};
}

BOOL play(SDL_RWops *source, DWORD flags) {
    stop();
    SDL_AudioSpec spec{};
    if (!source || SDL_InitSubSystem(SDL_INIT_AUDIO) != 0) {
        if (source) {
            SDL_RWclose(source);
        }
        return FALSE;
    }
    if (!SDL_LoadWAV_RW(source, 1, &spec, &playing.data, &playing.length)) {
        return FALSE;
    }
    playing.loop = flags & SND_LOOP;
    spec.callback = fill;
    spec.samples = 1024;
    playing.device = SDL_OpenAudioDevice(nullptr, 0, &spec, nullptr, 0);
    if (!playing.device) {
        stop();
        return FALSE;
    }
    SDL_PauseAudioDevice(playing.device, 0);
    if (!(flags & SND_ASYNC)) {
        const auto frame = SDL_AUDIO_BITSIZE(spec.format) / 8 * spec.channels;
        SDL_Delay(static_cast<Uint32>(1000ull * (playing.length / frame) / spec.freq));
        stop();
    }
    return TRUE;
}

void broken_down(SYSTEMTIME *out, bool local) {
    if (!out) {
        return;
    }
    timeval now{};
    gettimeofday(&now, nullptr);
    tm parts{};
    const time_t seconds = now.tv_sec;
    local ? localtime_r(&seconds, &parts) : gmtime_r(&seconds, &parts);
    *out = {static_cast<WORD>(parts.tm_year + 1900), static_cast<WORD>(parts.tm_mon + 1),
            static_cast<WORD>(parts.tm_wday), static_cast<WORD>(parts.tm_mday), static_cast<WORD>(parts.tm_hour),
            static_cast<WORD>(parts.tm_min), static_cast<WORD>(parts.tm_sec),
            static_cast<WORD>(now.tv_usec / 1000)};
}

/* The per-user folders of Windows are the app's private storage. */
const char *environment(const char *name) {
    if (const char *value = std::getenv(name)) {
        return value;
    }
    for (const char *folder : {"APPDATA", "LOCALAPPDATA", "USERPROFILE"}) {
        if (!SDL_strcasecmp(name, folder)) {
#ifdef __ANDROID__
            return SDL_AndroidGetInternalStoragePath();
#else
            return std::getenv("HOME");
#endif
        }
    }
    return nullptr;
}

}

extern "C" {

DWORD GetEnvironmentVariableA(LPCSTR name, LPSTR buffer, DWORD size) {
    const char *value = name ? environment(name) : nullptr;
    if (!value) {
        return 0;
    }
    const auto length = static_cast<DWORD>(std::strlen(value));
    if (!buffer || size <= length) {
        return length + 1;
    }
    std::memcpy(buffer, value, length + 1);
    return length;
}

DWORD GetEnvironmentVariableW(LPCWSTR name, LPWSTR buffer, DWORD size) {
    if (!name) {
        return 0;
    }
    std::string narrow;
    for (const auto *at = name; *at; ++at) {
        narrow += static_cast<char>(*at);
    }
    const char *value = environment(narrow.c_str());
    if (!value) {
        return 0;
    }
    const auto wide = fca_wide_from_utf8(value, std::strlen(value));
    const auto length = static_cast<DWORD>(wide.size());
    if (!buffer || size <= length) {
        return length + 1;
    }
    std::copy_n(wide.c_str(), length + 1, buffer);
    return length;
}

BOOL PlaySoundA(LPCSTR sound, HMODULE, DWORD flags) {
    if (!sound) {
        stop();
        return TRUE;
    }
    if (flags & SND_MEMORY) {
        const auto *bytes = reinterpret_cast<const Uint8 *>(sound);
        const Uint32 riff = bytes[4] | bytes[5] << 8 | bytes[6] << 16 | static_cast<Uint32>(bytes[7]) << 24;
        if (std::memcmp(bytes, "RIFF", 4) != 0 || riff > 64u << 20) {
            return FALSE;
        }
        return play(SDL_RWFromConstMem(sound, static_cast<int>(riff + 8)), flags);
    }
    return play(SDL_RWFromFile(sound, "rb"), flags);
}

BOOL PlaySoundW(LPCWSTR sound, HMODULE module, DWORD flags) {
    if (!sound || (flags & SND_MEMORY)) {
        return PlaySoundA(reinterpret_cast<LPCSTR>(sound), module, flags);
    }
    std::string narrow;
    for (const auto *at = sound; *at; ++at) {
        const auto code = static_cast<Uint32>(*at);
        if (code < 0x80) {
            narrow += static_cast<char>(code);
        } else if (code < 0x800) {
            narrow += {static_cast<char>(0xc0 | code >> 6), static_cast<char>(0x80 | (code & 0x3f))};
        } else {
            narrow += {static_cast<char>(0xe0 | code >> 12), static_cast<char>(0x80 | ((code >> 6) & 0x3f)),
                       static_cast<char>(0x80 | (code & 0x3f))};
        }
    }
    return PlaySoundA(narrow.c_str(), module, flags);
}

void GetLocalTime(SYSTEMTIME *time) {
    broken_down(time, true);
}

void GetSystemTime(SYSTEMTIME *time) {
    broken_down(time, false);
}

}
