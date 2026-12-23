int SDL_main() __attribute__((weak));
extern "C" int WinMain(void *, void *, char *, int) __attribute__((weak));
extern "C" int wWinMain(void *, void *, wchar_t *, int) __attribute__((weak));
extern "C" void *GetModuleHandleA(const char *) __attribute__((weak));

extern "C" __attribute__((weak)) int SDL_main(int, char **) {
    int (*plain)() = SDL_main;
    if (plain) return plain();
    static char narrow[1];
    static wchar_t wide[1];
    void *instance = GetModuleHandleA ? GetModuleHandleA(nullptr) : nullptr;
    const int show_default = 10;
    if (WinMain) return WinMain(instance, nullptr, narrow, show_default);
    if (wWinMain) return wWinMain(instance, nullptr, wide, show_default);
    return 1;
}
