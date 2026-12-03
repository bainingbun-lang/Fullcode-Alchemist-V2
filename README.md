# FullCode Alchemist

Genera una APK de Android ARM64 a partir del código fuente de un proyecto de escritorio. Trabaja sobre una copia del proyecto y se ejecuta desde Termux. Por ahora acepta ejecutables en C y C++ construidos con CMake o con Makefile, que usen SDL2 y OpenGL ES.

![Basic C SDL2 Game en Android con los botones táctiles](docs/media/controles-android.gif)

Basic C SDL2 Game usa las flechas izquierda y derecha y Escape. FCA detecta esas teclas y crea tres botones táctiles. En la prueba la pieza avanza una columna con el botón derecho, vuelve con el izquierdo y Escape cierra el juego. CMakeDemo, un demo en C++ con OpenGL, también arranca y dibuja su logotipo en 3D. CMakeDemo no usa teclas, así que no lleva botones. Neverball se construye con Makefile, trae 300 MB de datos y también funciona en un teléfono: se maneja con el toque y recibe los botones de las flechas y de Escape.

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

## Proyectos con Makefile, bibliotecas y datos

Para un proyecto con Makefile, FCA lee las variables, los objetos, las banderas `-D` y `-I` y las bibliotecas, y resuelve cada objeto a su fuente. Si el Makefile define varios programas hay que elegir uno. Las variables que en `make` irían en la línea de comandos se pasan con `--make-var`.

```sh
python -m fca transmute ./juego --target android-arm64 --apk --output ./salida \
  [rutas de SDL2 como arriba] \
  --make-var ENABLE_OPENGLES=1 --program juego \
  --include-dir "$LIBS/include" --lib-dir "$LIBS/lib" --lib=-lpng16 --lib=-lz \
  --assets-dir ./juego/data --assets-env JUEGO_DATA \
  --extra-source ./adaptacion.c --orientation sensorLandscape --ignore-unmapped-keys
```

| Opción | Para qué |
| --- | --- |
| `--make-var NOMBRE=VALOR` | Impone una variable del Makefile, como en la línea de comandos de `make` |
| `--program` | Elige el ejecutable cuando hay varios |
| `--include-dir`, `--lib-dir`, `--lib` | Cabeceras y bibliotecas compiladas para Android, en el orden de enlace |
| `--define` | Añade una definición `NOMBRE` o `NOMBRE=VALOR` |
| `--assets-dir`, `--assets-env` | Mete una carpeta de datos en la APK. Al primer arranque se copia al almacenamiento de la app y su ruta se guarda en la variable de entorno indicada |
| `--assets-as NOMBRE` | Guarda los datos en la APK bajo esa carpeta, para respetar rutas como `../assets/x` |
| `--assets-cwd[=SUBCARPETA]` | El juego arranca con esa carpeta (dentro de los datos) como directorio actual. Las rutas relativas de SDL se abren desde el sistema de archivos |
| `--extra-source` | Compila un archivo C o C++ de adaptación junto al proyecto |
| `--orientation` | Fija la orientación de la pantalla |
| `--ignore-unmapped-keys` | No falla si el código usa teclas sin botón táctil |

Las bibliotecas de terceros (libpng, libjpeg, libvorbis, SDL2_ttf…) hay que compilarlas antes para `arm64-v8a`. FCA no las descarga. Si una cabecera de Android choca con un nombre del proyecto, como la macro `PASS_MAX`, FCA la deshace al compilar. Para lo que no se pueda resolver con eso, `--extra-source` admite un archivo con las definiciones que falten. `--export-source` todavía no admite estas opciones. `--source-file` elige las fuentes a mano cuando no hay un Makefile o CMake que se pueda leer. `--win32-shim` activa la [capa Win32](docs/capa-win32.md), que está en desarrollo.

## Compilar un proyecto de Windows

`winbuild` genera un `.exe` de Windows a partir del código fuente, con el compilador cruzado `llvm-mingw` (en Termux: `pkg install llvm-mingw-w64`). Sirve para proyectos que se pueden construir con MinGW. No usa Android.

```sh
python -m fca winbuild ./proyecto --output ./salida --source-file src/main.cpp --subsystem windows
python -m fca winbuild ./proyecto --output ./salida --program juego --make-var MODO=release
```

Lee también `add_subdirectory` de CMake y los proyectos `.vcxproj`. Traduce `CharacterSet`, los `#pragma comment(lib, ...)` y las cabeceras que solo difieren en mayúsculas (`Shellapi.h`), y da `min` y `max` al código C++. No sirve para código que dependa de MSVC (ATL, C++/CLI, extensiones de su biblioteca estándar). Enlaza de forma estática, así que el `.exe` no necesita bibliotecas de MinGW. Elige el subsistema gráfico si el código define `WinMain`, y añade las bibliotecas de Windows habituales y las de DirectX que detecta en las cabeceras. `--arch arm64` genera un ejecutable de Windows ARM64. Si no se indica `--source-file`, FCA lee el Makefile o CMakeLists para encontrar el programa.

### Abrir el `.exe` en Winlator

```sh
python -m fca winlator ./salida/juego.exe --stage /sdcard/Download/fca-windows --install
```

Copia el `.exe` a esa carpeta, que en el contenedor de Winlator es la unidad `D:`, y crea un acceso directo en su escritorio. Aparece en la lista de accesos directos de Winlator. Sin `--install` solo muestra el contenido del acceso directo. `--install` y `--launch` necesitan root. `--drive LETRA=RUTA` añade otras unidades y `--container` elige el contenedor.

La ruta del `.exe` va con barras normales (`D:/juegos/juego.exe`): la versión de Winlator probada falla con una excepción si recibe barras invertidas.

## Comprobar en un dispositivo

```sh
python -m fca verify ./salida --serial "$serial" --quick
python -m fca report ./salida
```

`serial` es el identificador de `adb devices`. Hacen falta `adb`, `scrcpy` y `ffmpeg`. La comprobación instala la APK, la abre en una pantalla virtual, confirma que la actividad está en primer plano y guarda la grabación y un fotograma en `reports/`.

## Estado

La cobertura es parcial. [tests/corpus.json](tests/corpus.json) fija las revisiones de los proyectos de prueba y [capabilities.json](capabilities.json) lista lo que está comprobado.
