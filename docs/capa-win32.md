# Capa Win32

`runtime/shims/win32/` hace de API de Windows cuando se compila para Android. Es código fuente que se compila junto al proyecto y viaja dentro de la APK, sin emulador ni traducción en tiempo de ejecución. Se activa con `--win32-shim`.

| Pieza | Archivos | Estado |
| --- | --- | --- |
| Cabeceras `windows.h` y `mmsystem.h` | `include/` | Hechas. `WCHAR` es `wchar_t` (32 bits en Android) |
| Ventanas y mensajes sobre SDL2 | `src/win32_window.cpp` | Hecho. Escala el cliente a la pantalla con barras negras y convierte el toque a coordenadas lógicas |
| GDI por software | `src/win32_gdi.cpp` | Hecho |
| Tiempo y secciones críticas | `src/win32_time.cpp` | Hecho |
| Hilos y errores (`GetLastError`) | `src/win32_error.cpp` | Hecho |
| Memoria global | `src/win32_memory.cpp` | Hecho |
| Conversión de texto, `_wfopen`, `DeleteFileW` | `src/win32_text.cpp` | Hecho, en UTF-32 |
| `LoadLibrary`, `GetProcAddress`, `GetModuleHandle` | `src/win32_loader.cpp` | Hecho. Resuelve símbolos por nombre |
| Temporizadores multimedia | `src/win32_timer.cpp`, `src/win32_winmm.cpp` | Hecho |
| `mciSendStringW` | `src/win32_mci.cpp` | Reproduce WAV. MP3 y MIDI devuelven un error MCI |
| Punto de entrada | `src/win32_entry.cpp` | Enlaza un `main()` de C++ sin argumentos con `SDL_main` |
| DirectX, Direct3D, HLSL | | No existe |

Un `main()` sin argumentos necesita ese último archivo: SDL lo renombra a `SDL_main` y, en C++, el nombre sale decorado y Android no lo encuentra.

Las pruebas compilan programas de prueba con `clang++` y el SDL2 del equipo y los ejecutan con `SDL_VIDEODRIVER=dummy`, así que no hacen falta pantalla ni dispositivo.
