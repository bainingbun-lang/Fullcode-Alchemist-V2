from __future__ import annotations

import os
import shlex
import shutil
import subprocess
import tempfile
from pathlib import Path

from fca.analysis.detect import analyze_project
from fca.build.gradle_adjust import adjust_gradle_workspace, normalize_jvmargs


def _android_module(project: dict, selected: str | None) -> dict:
    modules = (project.get("gradle") or {}).get("modules", [])
    applications = [module for module in modules if module.get("android_application")]
    if selected:
        matches = [module for module in applications if module["name"] == selected]
        if not matches:
            names = ", ".join(module["name"] for module in applications) or "ninguno"
            raise ValueError(f"No existe el módulo Android {selected!r}; disponibles: {names}")
        return matches[0]
    if len(applications) != 1:
        names = ", ".join(module["name"] for module in applications) or "ninguno"
        if not applications:
            raise ValueError("El proyecto no declara módulos Gradle con el plugin com.android.application")
        raise ValueError(f"Hay varios módulos Android; selecciona uno con --module: {names}")
    return applications[0]


def _gradle_task(module: str) -> str:
    prefix = module.rstrip(":")
    return f"{prefix}:assembleDebug" if prefix else ":assembleDebug"


def _gradle_jvm_access_args(workspace: Path) -> list[str]:
    properties = workspace / "gradle.properties"
    if not properties.is_file():
        return []

    logical_lines = []
    current = ""
    for line in properties.read_text(encoding="latin-1").splitlines():
        if not current and line.lstrip().startswith(("#", "!")):
            continue
        value = current + (line.lstrip() if current else line)
        trailing_slashes = len(value) - len(value.rstrip("\\"))
        if trailing_slashes % 2:
            current = value[:-1]
        else:
            logical_lines.append(value)
            current = ""
    if current:
        logical_lines.append(current)

    values = {}
    for line in logical_lines:
        line = line.lstrip()
        key_end = next((index for index, char in enumerate(line) if char in "=: \t\f"), len(line))
        rest = line[key_end:].lstrip()
        if rest.startswith(("=", ":")):
            rest = rest[1:].lstrip()
        if line[:key_end] in ("org.gradle.jvmargs", "fca.gradle.jvmAccessArgs"):
            values[line[:key_end]] = rest
    args = []
    for value in (values.get("org.gradle.jvmargs", ""), values.get("fca.gradle.jvmAccessArgs", "")):
        try:
            tokens = shlex.split(value)
        except ValueError as error:
            raise ValueError(f"No se pudo leer {properties}: {error}") from error
        index = 0
        while index < len(tokens):
            token = tokens[index]
            if token in ("--add-opens", "--add-exports") and index + 1 < len(tokens):
                argument = tokens[index + 1]
                normalized = f"{token}={argument}"
                if "/" in argument and "=" in argument and normalized not in args:
                    args.append(normalized)
                index += 2
                continue
            elif token.startswith(("--add-opens=", "--add-exports=")):
                argument = token.partition("=")[2]
                if "/" in argument and "=" in argument and token not in args:
                    args.append(token)
            index += 1
    return args


def _termux_gradle_command(gradle: str | None, wrapper: Path, system_gradle: bool) -> list[str] | None:
    if system_gradle or not wrapper.is_file():
        if not gradle:
            return None
        cli_jars = list((Path(gradle).resolve().parent.parent / "lib").glob("gradle-gradle-cli-main-*.jar"))
        return ["-jar", str(cli_jars[0])] if len(cli_jars) == 1 else None

    wrapper_jar = wrapper.parent / "gradle" / "wrapper" / "gradle-wrapper.jar"
    if not wrapper_jar.is_file():
        return None
    return ["-classpath", str(wrapper_jar), "org.gradle.wrapper.GradleWrapperMain"]


def _run(command: list[str], *, cwd: Path, env: dict[str, str], runner) -> subprocess.CompletedProcess:
    result = runner(command, cwd=cwd, env=env, text=True, capture_output=True)
    if result.returncode:
        detail = "\n".join(part for part in (result.stdout.strip(), result.stderr.strip()) if part)
        raise ValueError(f"Falló el comando {command[0]} (código {result.returncode})" + (f":\n{detail}" if detail else ""))
    return result


def build_gradle(workspace: Path, *, output: Path, module: str | None = None,
                 system_gradle: bool = False, online: bool = False, sdk: Path | None = None,
                 keystore: Path | None = None, key_alias: str = "androiddebugkey",
                 min_sdk_fix: bool = True, no_minify: bool = False, runner=subprocess.run) -> Path:
    requested_workspace = Path(workspace).absolute()
    current = requested_workspace
    while current != current.parent:
        if current.is_symlink():
            raise ValueError(f"Se rechaza editar a través de enlace simbólico: {current}")
        current = current.parent
    workspace = requested_workspace.resolve()
    if not workspace.is_dir():
        raise ValueError(f"El directorio del proyecto no existe: {workspace}")
    project = analyze_project(workspace)
    android_module = _android_module(project, module)
    wrapper_selected = not system_gradle and (workspace / "gradlew").is_file()
    module_path = workspace / android_module["path"]
    if not module_path.is_dir():
        raise ValueError(f"No existe el directorio del módulo: {module_path}")

    wrapper = workspace / "gradlew"
    gradle = shutil.which("gradle") if system_gradle or not wrapper.is_file() else None
    if (system_gradle or not wrapper.is_file()) and not gradle:
        detail = " --system-gradle" if not wrapper.is_file() else ""
        raise ValueError(f"Gradle no está disponible en PATH; instala Gradle{detail}")
    termux = bool(os.environ.get("TERMUX_VERSION"))
    launcher = _termux_gradle_command(gradle, wrapper, system_gradle) if termux else None
    if launcher is not None:
        java_home = os.environ.get("JAVA_HOME")
        java = str(Path(java_home) / "bin" / "java") if java_home and (Path(java_home) / "bin" / "java").is_file() else shutil.which("java")
        if not java:
            raise ValueError("Java no está disponible en JAVA_HOME ni en PATH")
        access_args = _gradle_jvm_access_args(workspace)
        jvm_args = ["-Xmx1g", "-Duser.country=", "-Duser.language=en", "-Duser.variant=", *access_args]
        command = [java, *jvm_args, "-Dorg.gradle.internal.instrumentation.agent=false", "-Dorg.gradle.daemon=false",
                   "-Dorg.gradle.jvmargs=" + " ".join(jvm_args)] + launcher
    elif gradle:
        command = [gradle]
    else:
        command = [shutil.which("sh") or "sh", str(wrapper)]

    sdk_path = Path(sdk) if sdk else Path.home() / "Android" / "Sdk"
    sdk_path = sdk_path.expanduser().resolve()
    if not sdk_path.is_dir():
        raise ValueError(f"No existe el Android SDK: {sdk_path}; indica su ruta con --sdk")
    signing_key = Path(keystore) if keystore else Path.home() / "fca-deps" / "apk" / "debug.keystore"
    signing_key = signing_key.expanduser().resolve()
    if not signing_key.is_file():
        raise ValueError(f"No existe el keystore: {signing_key}; indica su ruta con --keystore")
    apksigner = shutil.which("apksigner")
    if not apksigner:
        raise ValueError("apksigner no está disponible en PATH")
    aapt2 = shutil.which("aapt2")
    if not aapt2:
        raise ValueError("aapt2 no está disponible en PATH; instala aapt2 para ARM64")
    adjust_gradle_workspace(workspace, module_paths=[item["path"] for item in (project.get("gradle") or {}).get("modules", [])],
                            wrapper_selected=wrapper_selected, min_sdk_fix=min_sdk_fix, no_minify=no_minify)
    if launcher is not None:
        normalize_jvmargs(workspace, jvm_args, access_args)

    env = os.environ.copy()
    env["ANDROID_HOME"] = str(sdk_path)
    env["ANDROID_SDK_ROOT"] = str(sdk_path)
    command.extend(["--no-daemon", "--rerun-tasks"])
    if launcher is not None:
        env.pop("JAVA_TOOL_OPTIONS", None)
        command.extend(["--max-workers=2", "-Pkotlin.compiler.execution.strategy=in-process"])
    if not online:
        command.append("--offline")
    command.append(f"-Pandroid.aapt2FromMavenOverride={aapt2}")
    command.append(_gradle_task(android_module["name"]))
    apk_dir = module_path / "build" / "outputs" / "apk"
    previous = {path: (path.stat().st_mtime_ns, path.stat().st_size)
                for path in apk_dir.rglob("*.apk") if path.is_file()} if apk_dir.is_dir() else {}
    _run(command, cwd=workspace, env=env, runner=runner)

    apks = sorted(path for path in apk_dir.rglob("*.apk")
                  if path.is_file() and "debug" in {part.lower() for part in path.relative_to(apk_dir).parts[:-1]}
                  and "androidtest" not in path.name.lower()
                  and previous.get(path) != (path.stat().st_mtime_ns, path.stat().st_size)) if apk_dir.is_dir() else []
    if len(apks) != 1:
        if not apks:
            raise ValueError(f"Gradle no generó un APK debug nuevo en {apk_dir}")
        raise ValueError("Gradle generó varios APK debug nuevos; no se puede elegir uno con seguridad: "
                         + ", ".join(path.name for path in apks))

    output = Path(output).expanduser().resolve()
    output.mkdir(parents=True, exist_ok=True)
    module_name = android_module["name"].strip(":").replace(":", "-") or workspace.name
    destination = output / f"{module_name}-debug.apk"
    with tempfile.TemporaryDirectory(prefix=f".{module_name}-", dir=output) as temporary:
        pending = Path(temporary) / f"{module_name}-debug.apk"
        _run([apksigner, "sign", "--ks", str(signing_key), "--ks-pass", "pass:android",
              "--key-pass", "pass:android", "--ks-key-alias", key_alias,
              "--out", str(pending), str(apks[0])], cwd=workspace, env=env, runner=runner)
        _run([apksigner, "verify", "--verbose", str(pending)], cwd=workspace, env=env, runner=runner)
        os.replace(pending, destination)
    return destination
