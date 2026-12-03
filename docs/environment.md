# Entorno de compilación

## Qué hace falta

En Termux: `clang`, `cmake`, `ninja`, `openjdk-21`, `aapt2`, `d8`, `apksigner`, `zipalign`, `patchelf` y `python`. `ccache` es opcional y acelera las recompilaciones. Para probar en un dispositivo también `adb`, `scrcpy` y `ffmpeg`.

Fuera de Termux, dos descargas:

| Pieza | Para qué | Comprobación |
| --- | --- | --- |
| `platform-35_r02.zip` del repositorio de SDK de Google | `android.jar` de la API 35 | SHA-1 `0bb560a90a7a2cbd0dd8348224d518b638fe7949` |
| NDK r26d | sysroot de ARM64 y `libunwind.a` | |

El `clang` del NDK es de x86-64 y no corre en Termux. FCA usa el de Termux con el sysroot del NDK. En C++ enlaza además el `libunwind.a` del NDK y `libc++_shared`.

## SDL2 y SDL2_gfx

| Biblioteca | Versión | SHA-256 del código fuente |
| --- | --- | --- |
| SDL2 | 2.32.10 | `5f5993c530f084535c65a6879e9b26ad441169b3e25d789d83287040a9ca5165` |
| SDL2_gfx | 1.0.4 | `63e0e01addedc9df2f85b93a248f06e8a04affa014a835c2ea34bfe34e576262` |

SDL2 se compila con CMake y Ninja para `arm64-v8a` y `android-24`, con HIDAPI y `c++_shared`. SDL2_gfx se compila como biblioteca estática. La actividad Java de SDL llama a `HIDDeviceManager` al arrancar, así que sin HIDAPI la APK se cierra.

No hace falta hacerlo a mano: `python -m fca transmute ... --export-source` deja un `build.py` que compila SDL2 y SDL2_gfx, el proyecto y la APK. Se ejecuta así:

```sh
python build.py --ndk "$NDK" --android-jar "$ANDROID_JAR"
```

## Prueba mínima de la cadena

`smoke/build.sh` compila y firma una APK pequeña en C con `NativeActivity`, sin SDL. Sirve para comprobar Clang, el empaquetado y la firma.

```sh
./smoke/build.sh
adb -s "$serial" install --no-incremental -r smoke/build/hello-arm64-v8a.apk
adb -s "$serial" shell am start -W -S -n org.fullcodealchemist.smoke/android.app.NativeActivity
adb -s "$serial" logcat -d -s FullCodeSmoke:I '*:S'
```

`serial` es el identificador de `adb devices`. Si todo está bien, el registro muestra `SMOKE_VISIBLE_MESSAGE=Hola mundo`.

## Verlo en una pantalla virtual

`scrcpy` puede abrir la APK en una pantalla virtual y grabarla sin tocar la pantalla del dispositivo:

```sh
mkdir -p logs
scrcpy --serial "$serial" --new-display=720x1280/240 --no-vd-system-decorations \
  --no-window --no-audio --no-clipboard-autosync --time-limit=8 \
  --start-app=+org.fullcodealchemist.smoke --record=logs/smoke-virtual.mp4
ffmpeg -v error -y -sseof -0.25 -i logs/smoke-virtual.mp4 -frames:v 1 logs/smoke-virtual.png
```

`python -m fca verify` hace lo mismo con las APK que genera FCA. Instala, comprueba la firma y el manifiesto, abre la actividad en la pantalla virtual y guarda la grabación y un fotograma en `reports/`. `python -m fca report` muestra el resultado.

## Problemas conocidos

- Clang 21 trata las declaraciones sin prototipo como avisos. Los proyectos C antiguos con `-Werror` necesitan `-Wno-strict-prototypes -Wno-deprecated-non-prototype`.
- El `clang` que CMake usa dentro del NDK necesita ver el directorio de recursos de Clang de Termux. `build.py` lo enlaza solo.
