# Gradle para Android en Termux

## Pruebas locales

- JDK 21 estaba disponible en `/data/data/com.termux/files/usr/lib/jvm/java-21-openjdk` y Gradle 9.9.2 en `PATH`. Un proyecto Java mínimo ejecutó `compileJava --offline` y generó el archivo `.class`.
- `~/Android/Sdk/platforms/android-35` contiene `android.jar`. El directorio `build-tools/35.0.1` contiene enlaces a herramientas de Termux y carece de los metadatos de un paquete del SDK. Para usar AGP hace falta una instalación del SDK que pueda reconocer y que incluya la plataforma y las herramientas solicitadas por el módulo.
- Termux suministra un paquete `aapt2` ARM64. `file` identificó el ejecutable como AArch64 y el enlace `build-tools/35.0.1/aapt2` apunta a ese mismo binario. El binario compiló y enlazó recursos con la API 35 y respondió `Ready` en modo daemon. La prueba produjo un APK de recursos sin código ni firma. [Paquete aapt2 de Termux](https://github.com/termux/termux-packages/blob/master/packages/aapt/aapt2.subpackage.sh)
- Para usar AAPT2 en Termux ARM64, AGP permite sustituir el binario de Google para Linux x86-64 por uno local mediante `-Pandroid.aapt2FromMavenOverride="$(command -v aapt2)"`. La propiedad y su uso aparecen en el JAR local de AGP 8.2.0. En un proyecto Android mínimo, el comando con Gradle 8.5 se interrumpió durante la configuración y el daemon de Gradle 9.9.2 se cerró durante la configuración con un repositorio temporal de artefactos locales. Ninguna prueba llegó a lanzar AAPT2 mediante AGP o a producir una APK instalable. [Selector de AAPT2 en AGP](https://android.googlesource.com/platform/tools/base/+/213bb9dfc9fc4dc8a1e47b17d356dd2b474717cb/build-system/gradle-core/src/main/java/com/android/build/gradle/internal/res/Aapt2FromMaven.kt)

## Mindustry

El checkout declara Gradle 9.3.1 en el wrapper, AGP 8.2.2, API 36 y Build Tools 36.0.0. Esas versiones faltaban al iniciar la primera prueba. La API 36 queda además fuera del rango de soporte documentado de AGP 8.2. La configuración incluye `:android` cuando se establece `ANDROID_HOME` o `sdk.dir` y resuelve Arc desde un checkout vecino o JitPack. [Compatibilidad de AGP 8.2](https://developer.android.com/build/releases/agp-8-2-0-release-notes)

La primera prueba usó archivos temporales y dependencias locales. Una prueba sin conexión exige que el wrapper y todos los artefactos estén disponibles.

## Compilación con FCA

```sh
python3 -m fca gradle /ruta/a/copia --module :android --output /ruta/a/salida
```

El comando ejecuta `assembleDebug` en la copia indicada y elige automáticamente el módulo si solo hay una aplicación. Usa el wrapper si está presente. `--system-gradle` selecciona el Gradle de `PATH`. La resolución de dependencias es offline salvo con `--online`. El wrapper puede descargar su distribución antes de que Gradle aplique el modo offline.

`--sdk` selecciona el SDK (por defecto `~/Android/Sdk`). FCA pasa el AAPT2 de `PATH` mediante `android.aapt2FromMavenOverride` y requiere que Gradle genere un único APK debug actualizado. Firma con `~/fca-deps/apk/debug.keystore` por defecto y publica el archivo en `--output` después de verificar su firma.

- Pasa una copia de trabajo. Si FCA usa el wrapper y este solicita Gradle 9 o superior para AGP 8.x, fija Gradle 8.13 bin en esa copia.
- `--min-sdk-fix`, activo por defecto, sube a 26 los mínimos numéricos inferiores de los módulos Android. `--no-min-sdk-fix` conserva esos valores.
- `--no-minify` desactiva la minificación y la reducción de recursos activadas en los tipos de compilación Android.
- Con el lanzador JAR de Termux, FCA elimina las declaraciones de `org.gradle.jvmargs` que difieren de los argumentos de la JVM cliente y conserva los `--add-opens` y `--add-exports` para el siguiente build.
## Prueba real en la copia de Mindustry

Se creó `~/fca-deps/corpus-mindustry/build-copy` con los archivos rastreados del commit `19a0f40d44514f4802a8b79770456e7e32e34da0`. En la copia se redujo el heap de Gradle de 8 GiB a 384 MiB, se limitaron los procesadores de la JVM a dos y los workers de Gradle a uno. Se mantuvieron AGP 8.2.2, `compileSdk 36` y Build Tools 36.0.0.

Sin `sdkmanager` instalado, se extrajeron `platform-36_r02.zip` y `build-tools_r36_linux.zip` en un SDK temporal tras verificar ambas sumas SHA-1 contra el catálogo de Google. Gradle 9.3.1 se verificó mediante el SHA-256 del proveedor y se seleccionó desde `PATH`. Se ejecutó `fca gradle` con `--module :android --system-gradle --online --sdk` apuntando al SDK temporal. [Instalación de paquetes Android SDK](https://developer.android.com/tools/sdkmanager)

El lanzador estándar terminó con `Gradle build daemon disappeared unexpectedly (it may have been killed or may have crashed)`. Un lanzador temporal invocó el JAR de Gradle con los mismos argumentos JVM que el proyecto para ejecutar la compilación en el proceso cliente. Esa variante superó la configuración de Gradle y resolvió AGP y Arc. [Configuración de la JVM del cliente de Gradle](https://docs.gradle.org/current/userguide/gradle_daemon.html#sec:disabling_the_daemon)

En una prueba separada, AAPT2 de Termux enlazó recursos con la API 36 y `apksigner verify --verbose` confirmó firmas v2 y v3 con el keystore de FCA.

## Repetición con límite de memoria

Se reutilizaron Gradle 9.3.1, la caché de dependencias y el SDK temporal con API 36 y Build Tools 36.0.0. La configuración Android de `build-copy` conservó esas versiones.

```sh
sdk_prueba="$(nice -n 15 cat "$TMPDIR/fca-gradle-real-path")/sdk"
nice -n 15 python3 -u -m fca gradle "$HOME/fca-deps/corpus-mindustry/build-copy" \
  --module :android --system-gradle --online --sdk "$sdk_prueba" \
  --keystore "$HOME/fca-deps/apk/debug.keystore" \
  --output "$PWD/logs/mindustry-gradle/output"
```

En ambos intentos, el `gradle` temporal de `PATH` añadió `--max-workers=2 -Dorg.gradle.jvmargs=-Xmx1g -Pkotlin.compiler.execution.strategy=in-process`. FCA añadió `--no-daemon --rerun-tasks`, el AAPT2 de Termux y la tarea `:android:assembleDebug`. Los lanzadores, el supervisor con corte tras 900 s sin salida y las invocaciones completas están en `logs/mindustry-gradle/`. El lanzador del primer intento pasó también `-Dorg.gradle.vfs.watch=false` a Java.

- Intento 1. El daemon de uso único se cerró durante la configuración del plugin Kotlin. Gradle informó `Gradle build daemon disappeared unexpectedly (it may have been killed or may have crashed)` y FCA salió con código 2. Véase `logs/mindustry-gradle/attempt-1-gradle.log`.
- Intento 2. Se intentó igualar los argumentos de la JVM del cliente y se limitó a 384 MiB el heap de los procesos de `JavaCompile` con un script de inicio. Gradle volvió a crear un daemon de uso único. El daemon se cerró en `:annotations:compileJava`, tras lanzar el proceso de javac, con el mismo error y código 2 de FCA. Véase `logs/mindustry-gradle/attempt-2-gradle.log`.

Ambos intentos terminaron antes del límite de inactividad. `logcat` local devolvió `Permission denied`, por lo que la causa del cierre del daemon sigue sin determinarse. No se generó ningún APK y no se pudo verificar la firma ni el ABI. Pasaron las seis pruebas unitarias de la ruta Gradle.

## Tercer intento con protección OOM

- El 4 de diciembre de 2026, de 19:26:01 a 19:26:28 (UTC−07:00), se repitió el lanzador del intento 1 sobre `build-copy` con un límite total de 40 minutos. El daemon de uso único (PID 9394) tenía `oom_score_adj=-800` y volvió a desaparecer en `:annotations:compileJava`, tras iniciar el compilador separado. FCA salió con código 2. No se generó APK.
- Entre las 19:26:51 y las 19:26:58 se probó Gradle 9.3.1 en un proyecto Java nuevo con compilador separado y los mismos argumentos JVM. El daemon de uso único (PID 10985) desapareció al compilar `settings.gradle`, antes de ejecutar `compileJava`. El lanzador salió con código 1.
- Los dos logs del daemon registran el inicio del cierre de la JVM y no identifican su causa. Las horas, logs completos y sumas SHA-256 están en `logs/mindustry-gradle/attempt-3-*`. Pasaron las seis pruebas unitarias de la ruta Gradle.

## Compilación en la JVM del cliente

Gradle 9.3.1 compiló `Hello.class` con `compileJava --offline` en un proyecto temporal nuevo. Se quitó `JAVA_TOOL_OPTIONS` y se invocó el JAR del cliente con `-Dorg.gradle.daemon=false --no-daemon` y dos workers. Tanto la JVM del cliente como `org.gradle.jvmargs` recibieron `-Xmx1g -Duser.country= -Duser.language=en -Duser.variant=`. El cliente desactivó el agente de instrumentación de Gradle.

El bloque `RETRY locale explicit` en `logs/mindustry-gradle/attempt-4-minimal-no-daemon.log` terminó con código 0, sin aviso de daemon de uso único ni arranque de un daemon de build. El proyecto mínimo configuró javac en un proceso worker separado. El lanzador estándar y las pruebas directas anteriores con otros argumentos sí iniciaron un daemon de build. Algunas terminaron correctamente, así que el cierre del daemon observado en el tercer intento sigue sin causa confirmada.

El JAR del wrapper de Mindustry también compiló el proyecto mínimo con la distribución 9.3.1 desde el ZIP local. Una repetición envió el mismo `--add-opens=java.base/java.lang=ALL-UNNAMED` a la JVM y a `org.gradle.jvmargs`. Ambas terminaron con código 0 y sin daemon de build (`attempt-4-minimal-wrapper-2.log` y `attempt-4-minimal-wrapper-opens.log`).

En Termux, `fca gradle` usa el lanzador JAR de Gradle cuando lo encuentra en la instalación de `PATH`, o el JAR del wrapper si el proyecto lo incluye. Envía los mismos argumentos a la JVM del cliente y a `org.gradle.jvmargs`, incluidos los `--add-opens` y `--add-exports` declarados en el `gradle.properties` del proyecto. Para el arranque directo fija un heap máximo de 1 GiB, limita Gradle a dos workers, pide Kotlin en proceso y quita `JAVA_TOOL_OPTIONS` del entorno del build. Si no encuentra el JAR, conserva el script de arranque.

## Cuarto intento sobre Mindustry

La ruta integrada usó Gradle 9.3.1, la caché offline y el SDK 36 temporal sobre `build-copy`. El proceso completo se ejecutó con `nice -n 15`. `:annotations:compileJava` terminó y el build llegó a `:android:processDebugResources`, que falló porque `:android:debugCompileClasspath` ya había sido resuelta cuando se intentó modificar. KAPT falló además al acceder a `sun.reflect.annotation` antes de que FCA conservara los `--add-opens` del proyecto. El comando salió con código 2 (`logs/mindustry-gradle/attempt-4-fca.log`).

La primera prueba con Gradle 8.5 volvió a crear un daemon, que se cerró durante la evaluación de `settings.gradle`. Con los `--add-opens` predeterminados de esa versión y los argumentos JVM alineados, el segundo lanzamiento evitó el daemon. Falló durante la configuración porque Gradle 8.5 no pudo resolver offline el plugin `org.jetbrains.kotlin.jvm:2.3.20` (`logs/mindustry-gradle/attempt-4-legacy-gradle85-retry.log`).

La repetición con Gradle 9.3.1 y las aperturas del proyecto completó `:core:kaptKotlin`. Gradle ejecutó 20 tareas y solo falló `:android:processDebugResources`, con el mismo error de mutación. El comando salió con código 2 y el log no mostró un daemon de build (`logs/mindustry-gradle/attempt-4-fca-final.log`). La suite unitaria reportó 523 pruebas con 1 omitida (`logs/mindustry-gradle/attempt-4-final-unit.log`).

La traza de `attempt-4-fca-stacktrace.log` sitúa la mutación en `ConstraintHandler.alignWith` de AGP 8.2.2 (`ConstraintHandler.kt:57`). Su callback de resolución intenta añadir una restricción a `debugCompileClasspath`. Gradle 9 convierte esas mutaciones en errores. La caché de Kotlin 2.3.20 solo contiene el JAR de la variante Gradle 8.13 y carece de la variante 8.5 que declara el archivo `.module`. Ninguno de los intentos produjo un APK de Mindustry. La firma y el ABI quedan pendientes. [Guía de migración de Gradle](https://docs.gradle.org/current/userguide/upgrading_version_8.html#deprecate_mutating_configuration_after_observation)

## Quinto intento sobre Mindustry

Con Gradle 8.13 (distribución descargada y verificada por SHA-256, indicada en `distributionUrl` de la copia) y AGP 8.2.2 pasaron las anotaciones, KAPT y los recursos Android. Se hicieron dos cambios para llegar al APK, ambos en la copia y no en el proyecto original.

- R8 y la reducción de recursos se desactivaron en `android/build.gradle` de la copia. Con ellos activos, `:android:mergeDebugJavaResource` no dejaba `merged_java_res/debug/base.jar` y R8 fallaba con `NoSuchFileException`.
- Se omitió `:tools:pack` con `-x :tools:pack`. Esa tarea ejecuta una herramienta Java que carga `libarcarm64.so`, enlazada contra glibc, y falla en Termux con `library "libpthread.so.0" not found`.

Resultado: `android-debug.apk` de 61,4 MB, firmado con los esquemas v1, v2 y v3, paquete `io.anuke.mindustry`, actividad `mindustry.android.AndroidLauncher` y bibliotecas nativas para `arm64-v8a`. La verificación en pantalla virtual pasó el manifiesto, la firma, el dispositivo y la instalación, y falló al lanzar: no se confirmó la actividad durante la captura. No se obtuvo ningún registro del fallo porque `logcat` no devolvió salida.

El APK no contiene el atlas de sprites `sprites.aatls`, que genera la tarea omitida. Es la causa probable del cierre, pero no está comprobada. Para resolverlo hace falta ejecutar el empaquetado de sprites en un entorno con glibc o aportar un atlas ya generado de la misma versión.

## Mindustry arranca

El APK anterior se cerraba al arrancar con `AbstractMethodError: arc.Application.addListener(arc.ApplicationListener)` en `AndroidApplication.init`. El propio `android/build.gradle` de Mindustry avisa de que sin R8 fallan los métodos por defecto de las interfaces, y R8 estaba desactivado en la copia. Con `minSdkVersion` 21, D8 debe reescribir esos métodos.

Cambios en la copia hasta el APK que arranca:

- Gradle 8.13 desde un ZIP local verificado, AGP 8.2.2.
- R8 y reducción de recursos desactivados, por el `base.jar` ausente.
- `minSdkVersion` subido de 21 a 26, que evita reescribir los métodos por defecto.
- Atlas de sprites generado con una JVM glibc (Temurin 17 aarch64, suma SHA-256 verificada) lanzada con `grun`. La herramienta de empaquetado carga `libarcarm64.so`, enlazada con glibc, y con la JVM de Termux falla con `libpthread.so.0`. El `javaexec` de `tools:pack` usa un envoltorio con `executable`.
- El atlas se generó antes de que Gradle copiara los assets, así que hizo falta una segunda compilación omitiendo `:tools:pack`.

Resultado: `android-debug.apk` de 79,3 MB. La verificación en pantalla virtual pasó manifiesto, firma, dispositivo, instalación, lanzamiento y extracción de fotograma. El fotograma muestra la pantalla de carga de Mindustry con sus barras. El usuario confirmó en su teléfono el menú principal y una partida de la campaña con los controles táctiles propios del juego. El APK conserva la firma de depuración de FCA.
