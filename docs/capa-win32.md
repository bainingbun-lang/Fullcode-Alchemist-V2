# Capa de compatibilidad Win32

`runtime/shims/win32/` sustituye la API de Windows al compilar para Android. Está en desarrollo y todavía no es suficiente para ejecutar un programa completo.

| Pieza | Archivos | Estado |
| --- | --- | --- |
| Cabeceras `windows.h` y `mmsystem.h` | `include/` | Hechas: tipos con tamaños de Windows x64, constantes y prototipos |
| Ventanas y mensajes sobre SDL2 | `src/win32_window.cpp` | Hecho, con pruebas sin pantalla |
| GDI por software | `src/win32_gdi.cpp` | Hecho, con pruebas sin pantalla |
| `kernel32`: hilos, secciones críticas, tiempo, UTF-8 y UTF-16 | | Pendiente |
| Carga de bibliotecas (`LoadLibrary`, `GetProcAddress`) | | Pendiente |
| Audio y temporizadores de `winmm` | | Pendiente |

Las pruebas compilan programas de prueba con `clang++` y SDL2 del equipo y los ejecutan con `SDL_VIDEODRIVER=dummy`, así que no necesitan pantalla.

## Límites conocidos

- En Windows `wchar_t` mide 16 bits y en Android 32. El código con literales `L"..."` necesita `-fshort-wchar`, y con esa opción `std::wstring` y las funciones anchas de la biblioteca estándar dejan de ser fiables. Los proyectos en C, o en C++ que no usen cadenas anchas de la biblioteca estándar, son los candidatos.
- Definir `_WIN32` activa en `libc++` rutas propias de Windows. Hay que incluir las cabeceras de la biblioteca estándar antes de definirlo.
- Para proyectos que dependen de MSVC, DirectX o cadenas anchas de la biblioteca estándar, el camino realista es `winbuild` y ejecutar el `.exe` con Wine o Winlator.
