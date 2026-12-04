# Decisiones técnicas

- El perfil `--win32-shim` conserva `_WIN32` y `WIN32` en el código importado. Las unidades del shim se compilan con las macros nativas de Android para que SDL seleccione su API de hilos de Android.
- Las variantes A usan UTF-8, igual que la conversión `CP_ACP` del shim. Las clases registradas con A reciben texto de SDL como bytes UTF-8.
- Los eventos de sincronización implementan señalización local. Las solicitudes con nombre o atributos de seguridad devuelven un error.
- Las constantes multimedia y de ventana siguen los valores de las cabeceras del SDK de Windows. [WinUser](https://github.com/microsoft/win32metadata/blob/main/generation/WinSDK/RecompiledIdlHeaders/um/WinUser.h), [GDI](https://github.com/microsoft/win32metadata/blob/main/generation/WinSDK/RecompiledIdlHeaders/um/wingdi.h), [MCI](https://github.com/microsoft/win32metadata/blob/main/generation/WinSDK/RecompiledIdlHeaders/um/mciapi.h), [mensajes multimedia](https://github.com/microsoft/win32metadata/blob/main/generation/WinSDK/RecompiledIdlHeaders/um/mmsyscom.h).
