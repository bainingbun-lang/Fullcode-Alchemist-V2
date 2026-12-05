# Ren’Py en Android

```sh
fca renpy /ruta/al/proyecto --sdk /ruta/renpy-7.8.5-sdkarm \
    --template plantilla.apk --output juego.apk --desktop-ui
```

Usa un SDK y una plantilla APK de la misma versión. Si pasas `--keystore`, usa un almacén con una sola clave de firma. Activa `--desktop-ui` si el juego utiliza la interfaz de escritorio. FCA desactiva la variante `small` antes de cargar las pantallas.

FCA prepara una copia temporal y quita de los índices RPA-3.0 las entradas que tienen un archivo suelto equivalente, incluidos los `.rpy` compilados como `.rpyc`.

Junto a `juego.apk` se genera `juego.gamefiles.tar`. Ejecuta los comandos que imprime FCA antes de abrir el juego. Requieren ADB y `su` en el dispositivo para extraer el TAR en el directorio privado `files/game` de la aplicación. Al actualizar, la extracción reemplaza los archivos incluidos y conserva los demás.

Ren’Py descubre los RPA enumerando directorios del sistema de archivos. Las llamadas del juego a `open()` y `os.listdir()` también necesitan archivos reales en `config.gamedir`. El TAR conserva esas rutas y permite seguir usando el arranque de la plantilla. El extractor de las plantillas antiguas tiene límites de nombres de archivo y requiere modificar el contenido privado de cada APK.
