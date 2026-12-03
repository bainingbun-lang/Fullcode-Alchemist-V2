# FullCode Alchemist

Genera una APK de Android ARM64 a partir del código fuente de un proyecto de escritorio. Trabaja sobre una copia del proyecto y se ejecuta desde Termux. Por ahora acepta ejecutables en C y C++ con CMake, SDL2, SDL2_gfx y OpenGL ES 2.

![Basic C SDL2 Game en Android con los botones táctiles](docs/media/controles-android.gif)

Basic C SDL2 Game usa las flechas izquierda y derecha y Escape. FCA detecta esas teclas y crea tres botones táctiles. En la prueba la pieza avanza una columna con el botón derecho, vuelve con el izquierdo y Escape cierra el juego. CMakeDemo, un demo en C++ con OpenGL, también arranca y dibuja su logotipo en 3D. No usa teclas, así que no lleva botones.

## Analizar un proyecto

```sh
python -m fca analyze ./mi-proyecto
python -m fca analyze ./mi-proyecto.zip
python -m fca analyze ./mi-repo --revision SHA_COMPLETO
python -m unittest discover -s tests
```

Necesita Python 3.10 o posterior. Devuelve JSON con los archivos C y C++, los objetivos de CMake, las dependencias, las teclas SDL y un apartado `features` con lo que encuentran los detectores (audio, red, mando, Win32, DirectX, Makefile, Gradle, Meson, .csproj, .vcxproj, Pygame, Swing y otros). No ejecuta los scripts de compilación del proyecto. Con `python -m pip install .` queda el comando `fca`.

## Generar una APK

Hacen falta Clang de Termux, un sysroot del NDK para ARM64, el `android.jar` de la API 35, SDL2 y SDL2_gfx compilados para Android, y `javac`, `d8`, `aapt2`, `zipalign` y `apksigner`. Los pasos están en [docs/environment.md](docs/environment.md).

```sh
python -m fca transmute ./mi-proyecto --target android-arm64 --apk \
  --output ./salida --sysroot "$NDK_SYSROOT" --android-jar "$ANDROID_JAR" \
  --sdl-library "$SDL_LIB" --sdl-include "$SDL_SRC/include" \
  --sdl-java "$SDL_SRC/android-project/app/src/main/java" \
  --gfx-library "$GFX_LIB" --gfx-include "$GFX_SRC" \
  --export-source --sdl-source "$SDL_SRC" --gfx-source "$GFX_SRC"
```

Con `--export-source`, `salida/source/` incluye el código del juego, el de SDL, la actividad Android, las licencias y un `build.py` para recompilar en otra máquina.

En C++ enlaza `libc++_shared`. Los shaders de fragmentos que están como cadenas en el código reciben `precision highp float;` si les falta, y las cabeceras que CMake genera con `configure_file` se escriben antes de compilar. El manifiesto pide `INTERNET` si el código usa red y `RECORD_AUDIO` si captura audio. Fija la orientación cuando todas las ventanas con tamaño literal coinciden.

## Comprobar en un dispositivo

```sh
python -m fca verify ./salida --serial "$serial" --quick
python -m fca report ./salida
```

`serial` es el identificador de `adb devices`. Hacen falta `adb`, `scrcpy` y `ffmpeg`. La comprobación instala la APK, la abre en una pantalla virtual, confirma que la actividad está en primer plano y guarda la grabación y un fotograma en `reports/`.

## Estado

La cobertura es parcial. [tests/corpus.json](tests/corpus.json) fija las revisiones de los proyectos de prueba y [capabilities.json](capabilities.json) lista lo que está comprobado.
