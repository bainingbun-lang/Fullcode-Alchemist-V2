#include <Python.h>
#include <SDL.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>

int main(int argc, char *argv[]) {
    const char *files = SDL_AndroidGetInternalStoragePath();
    char root[512], game[600], entry[700], path[1400];
    snprintf(root, sizeof root, "%s/python", files);
    snprintf(game, sizeof game, "%s/game", root);
    snprintf(path, sizeof path, "%s/entry.txt", root);
    FILE *f = fopen(path, "r");
    char script[200] = "main.py";
    if (f) {
        if (fgets(script, sizeof script, f)) script[strcspn(script, "\r\n")] = 0;
        fclose(f);
    }
    snprintf(entry, sizeof entry, "%s/%s", game, script);
    snprintf(path, sizeof path, "%s/site-packages:%s", root, game);
    setenv("PYTHONPATH", path, 1);
    setenv("PYTHONDONTWRITEBYTECODE", "1", 1);
    setenv("HOME", files, 1);
    chdir(game);
    snprintf(path, sizeof path, "%s/log.txt", root);
    freopen(path, "w", stdout);
    dup2(fileno(stdout), fileno(stderr));
    setvbuf(stdout, NULL, _IOLBF, 0);

    PyConfig config;
    PyConfig_InitPythonConfig(&config);
    config.parse_argv = 0;
    config.install_signal_handlers = 0;
    PyConfig_SetBytesString(&config, &config.home, root);
    PyConfig_SetBytesString(&config, &config.run_filename, entry);
    PyStatus status = Py_InitializeFromConfig(&config);
    PyConfig_Clear(&config);
    if (PyStatus_Exception(status)) {
        SDL_Log("Python no arranco: %s", status.err_msg ? status.err_msg : "?");
        return 1;
    }
    return Py_RunMain();
}
