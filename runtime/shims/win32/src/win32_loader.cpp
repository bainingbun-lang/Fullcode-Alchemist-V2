#include "windows.h"

#include <dlfcn.h>

#include <algorithm>
#include <cctype>
#include <mutex>
#include <string>

struct HINSTANCE__ {
    unsigned references;
};

namespace {

struct BuiltinModule {
    const char *name;
    HINSTANCE__ handle;
};

BuiltinModule builtins[] = {
    {"winmm", {1}}, {"kernel32", {1}}, {"user32", {1}}, {"gdi32", {1}},
};
HINSTANCE__ main_module{1};
std::mutex builtin_mutex;

std::string utf8(LPCWSTR input) {
    const INT size = WideCharToMultiByte(CP_UTF8, 0, input, -1, nullptr, 0, nullptr, nullptr);
    if (size <= 0) {
        return {};
    }
    std::string output(static_cast<size_t>(size), '\0');
    if (!WideCharToMultiByte(CP_UTF8, 0, input, -1, output.data(), size, nullptr, nullptr)) {
        return {};
    }
    output.pop_back();
    return output;
}

std::string key(std::string name) {
    const auto slash = name.find_last_of('/');
    const auto offset = slash == std::string::npos ? 0 : slash + 1;
    std::transform(name.begin() + offset, name.end(), name.begin() + offset, [](unsigned char ch) { return static_cast<char>(std::tolower(ch)); });
    if (name.size() - offset > 4 && name.compare(name.size() - 4, 4, ".dll") == 0) {
        name.resize(name.size() - 4);
    }
    return name;
}

std::string soname(const std::string &name) {
    const auto slash = name.find_last_of('/');
    const auto offset = slash == std::string::npos ? 0 : slash + 1;
    const auto dot = name.find_last_of('.');
    if (dot != std::string::npos && dot >= offset) {
        std::string extension = name.substr(dot);
        std::transform(extension.begin(), extension.end(), extension.begin(), [](unsigned char ch) { return static_cast<char>(std::tolower(ch)); });
        if (extension == ".dll") {
            return name.substr(0, offset) + "lib" + name.substr(offset, dot - offset) + ".so";
        }
        return name;
    }
    return name.substr(0, offset) + "lib" + name.substr(offset) + ".so";
}

HINSTANCE__ *builtin(const std::string &name) {
    const auto normalized = key(name);
    for (auto &module : builtins) {
        if (normalized == module.name) {
            return &module.handle;
        }
    }
    return nullptr;
}

bool is_builtin(HMODULE handle) {
    for (const auto &module : builtins) {
        if (handle == &module.handle) {
            return true;
        }
    }
    return false;
}

HMODULE get_loaded(const std::string &name) {
    if (auto *module = builtin(name)) {
        return module;
    }
    void *native = dlopen(soname(name).c_str(), RTLD_LAZY | RTLD_NOLOAD);
    if (!native) {
        return nullptr;
    }
    dlclose(native);
    return static_cast<HMODULE>(native);
}

}

extern "C" HMODULE GetModuleHandleA(LPCSTR name) {
    if (!name) {
        return &main_module;
    }
    if (!*name) {
        return nullptr;
    }
    return get_loaded(name);
}

extern "C" HMODULE GetModuleHandleW(LPCWSTR name) {
    if (!name) {
        return &main_module;
    }
    if (!*name) {
        return nullptr;
    }
    return get_loaded(utf8(name));
}

extern "C" HMODULE LoadLibraryA(LPCSTR name) {
    if (!name || !*name) {
        return nullptr;
    }
    if (auto *module = builtin(name)) {
        std::lock_guard<std::mutex> lock(builtin_mutex);
        ++module->references;
        return module;
    }
    return reinterpret_cast<HMODULE>(dlopen(soname(name).c_str(), RTLD_LAZY | RTLD_LOCAL));
}

extern "C" HMODULE LoadLibraryW(LPCWSTR name) {
    if (!name || !*name) {
        return nullptr;
    }
    const auto converted = utf8(name);
    return LoadLibraryA(converted.c_str());
}

extern "C" FARPROC GetProcAddress(HMODULE module, LPCSTR name) {
    if (!module || !name || reinterpret_cast<uintptr_t>(name) <= 0xffff) {
        return nullptr;
    }
    if (module == &main_module || is_builtin(module)) {
        return reinterpret_cast<FARPROC>(dlsym(RTLD_DEFAULT, name));
    }
    return reinterpret_cast<FARPROC>(dlsym(module, name));
}

extern "C" BOOL FreeLibrary(HMODULE module) {
    if (!module || module == &main_module) {
        return FALSE;
    }
    if (is_builtin(module)) {
        auto *entry = reinterpret_cast<HINSTANCE__ *>(module);
        std::lock_guard<std::mutex> lock(builtin_mutex);
        if (entry->references <= 1) {
            return FALSE;
        }
        --entry->references;
        return TRUE;
    }
    return dlclose(module) == 0;
}
