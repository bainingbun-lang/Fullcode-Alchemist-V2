int SDL_main() __attribute__((weak));

extern "C" __attribute__((weak)) int SDL_main(int, char **) {
    return SDL_main();
}
