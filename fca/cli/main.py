from __future__ import annotations

import argparse
import subprocess
import json
import sys
import tempfile
from pathlib import Path

from fca.analysis.detect import analyze_project
from fca.analysis.importer import import_project
from fca.build.android import build_android, export_android_source_into
from fca.build.gradle import build_gradle
from fca.build.windows import build_windows
from fca.build import winlator
from fca.engine.cli import add_engine, run_engine
from fca.engines import detect_engine, find_android_jar, pygame, renpy, rpgmaker
from fca.cli.corpus import DEFAULT_CORPUS, read_build_args, run_corpus, summarize
from fca.verify.android import read_report, verify_android



def _make_vars(items: list[str]) -> dict[str, str]:
    values = {}
    for item in items:
        name, separator, value = item.partition("=")
        if not name or not separator:
            raise ValueError(f"--make-var needs NAME=VALUE: {item!r}")
        values[name] = value
    return values

def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="fca")
    commands = parser.add_subparsers(dest="command", required=True)
    analyze = commands.add_parser("analyze", help="statically inventory a local project or ZIP")
    analyze.add_argument("source", type=Path)
    analyze.add_argument("--revision", help="full commit ID for a local Git repository")
    gradle_cmd = commands.add_parser("gradle", help="build and sign an Android debug APK from a Gradle project copy")
    gradle_cmd.add_argument("source", type=Path, help="Gradle project copy; FCA applies Android compatibility adjustments in place")
    gradle_cmd.add_argument("--output", type=Path, required=True, help="directory for the signed APK")
    gradle_cmd.add_argument("--module", help="Android module name such as :app (required when several apps exist)")
    gradle_cmd.add_argument("--system-gradle", action="store_true", help="use gradle from PATH instead of ./gradlew")
    gradle_cmd.add_argument("--online", action="store_true", help="allow Gradle to resolve dependencies from the network")
    gradle_cmd.add_argument("--sdk", type=Path, help="Android SDK directory (default: ~/Android/Sdk)")
    gradle_cmd.add_argument("--keystore", type=Path, help="signing keystore (default: ~/fca-deps/apk/debug.keystore)")
    gradle_cmd.add_argument("--key-alias", default="androiddebugkey", help="signing key alias")
    gradle_cmd.add_argument("--no-minify", action="store_true", help="disable minification and resource shrinking in Android buildTypes")
    gradle_cmd.add_argument("--min-sdk-fix", action=argparse.BooleanOptionalAction, default=True, help="raise literal Android minSdk values below 26 (default: enabled)")
    corpus = commands.add_parser("corpus", help="measure the analysis over the project corpus")
    corpus.add_argument("--root", type=Path, required=True, help="folder with one subfolder per project id")
    corpus.add_argument("--split", choices=("training", "reserved", "stretch"))
    corpus.add_argument("--corpus", type=Path, default=DEFAULT_CORPUS)
    corpus.add_argument("--output", type=Path, default=Path("corpus-report.json"))
    corpus.add_argument("--build", choices=("windows", "android"), help="also build each present project")
    corpus.add_argument("--build-args", type=Path, help="file with extra command-line arguments for the build")
    verify = commands.add_parser("verify", help="install and launch an Android APK on a virtual display")
    verify.add_argument("output", type=Path, help="APK or output directory containing the built APK")
    verify.add_argument("--serial", required=True, help="ADB device serial")
    verify.add_argument("--quick", action="store_true", help="capture for 5 seconds instead of 11")
    report_cmd = commands.add_parser("report", help="show the saved Android verification report")
    report_cmd.add_argument("output", type=Path, help="APK or output directory containing reports/verification.json")
    windows = commands.add_parser("winbuild", help="cross-compile a Windows project into an .exe")
    windows.add_argument("source", type=Path)
    windows.add_argument("--output", type=Path, required=True)
    windows.add_argument("--program", help="executable to build when the project defines several")
    windows.add_argument("--source-file", action="append", default=[], help="C or C++ file to build, relative to the project")
    windows.add_argument("--define", action="append", default=[])
    windows.add_argument("--include-dir", action="append", default=[])
    windows.add_argument("--lib", action="append", default=[])
    windows.add_argument("--make-var", action="append", default=[])
    windows.add_argument("--subsystem", choices=("auto", "windows", "console"), default="auto")
    windows.add_argument("--arch", choices=("x86_64", "arm64"), default="x86_64")
    windows.add_argument("--revision")
    shortcut = commands.add_parser("winlator", help="create a Winlator shortcut for a Windows executable")
    shortcut.add_argument("exe", type=Path)
    shortcut.add_argument("--name")
    shortcut.add_argument("--container", type=int, default=1)
    shortcut.add_argument("--drive", action="append", default=[], help="drive mapping LETTER=ANDROID_PATH")
    shortcut.add_argument("--stage", type=Path, help="copy the .exe into this folder first (it must be on a container drive)")
    shortcut.add_argument("--install", action="store_true", help="copy the shortcut into the container (needs root)")
    shortcut.add_argument("--launch", action="store_true", help="open it in Winlator (needs root)")
    renpy_command = commands.add_parser("renpy", help="package a Ren'Py game into an APK from a template APK of the same version")
    renpy_command.add_argument("source", type=Path)
    renpy_command.add_argument("--template", type=Path, help="APK of any Ren'Py game with the same engine version (default: the registered one)")
    renpy_command.add_argument("--sdk", type=Path, help="Ren'Py arm SDK of the same version (default: searched by version)")
    renpy_command.add_argument("--engine-version", help="Ren'Py version of the game when it cannot be read, e.g. 8.6.1")
    renpy_command.add_argument("--sdk-root", type=Path, action="append", default=[], help="folder with renpy-<version>-sdkarm folders")
    renpy_command.add_argument("--output", type=Path, required=True)
    renpy_command.add_argument("--keystore", type=Path)
    renpy_command.add_argument("--name", help="app name (default: folder name); the package becomes org.fca.renpy.<name>")
    renpy_command.add_argument("--desktop-ui", action="store_true", help="remove the small-screen Ren'Py variant")
    port = commands.add_parser("port", help="detect a game engine (RPG Maker, Ren'Py) and package the project into an APK")
    port.add_argument("source", type=Path)
    port.add_argument("--output", type=Path, required=True)
    port.add_argument("--name")
    port.add_argument("--keystore", type=Path)
    port.add_argument("--android-jar", type=Path, help="android.jar (default: found in the Android SDK)")
    port.add_argument("--template", type=Path, help="Ren'Py only: APK of a game built with the same engine version")
    port.add_argument("--sdk", type=Path, help="Ren'Py only: arm SDK of the same version")
    runtime = commands.add_parser("pygame-runtime", help="prepare the Python + pygame runtime (libraries and modules) once")
    runtime.add_argument("--pygame-build", type=Path, required=True, help="build/lib.* folder of pygame-ce built in Termux")
    runtime.add_argument("--output", type=Path, required=True)
    game = commands.add_parser("pygame", help="package a pygame game into an APK that embeds Python")
    game.add_argument("source", type=Path)
    game.add_argument("--runtime", type=Path, required=True, help="folder made by pygame-runtime")
    game.add_argument("--sdl-library", type=Path, required=True)
    game.add_argument("--sdl-include", type=Path, required=True)
    game.add_argument("--sdl-java", type=Path, required=True)
    game.add_argument("--sysroot", type=Path, required=True)
    game.add_argument("--android-jar", type=Path)
    game.add_argument("--output", type=Path, required=True)
    game.add_argument("--entry", help="script to run (default: main.py or the file with a __main__ guard)")
    game.add_argument("--name")
    game.add_argument("--keystore", type=Path)
    registry = commands.add_parser("renpy-template", help="register or list template APKs, one per Ren'Py version")
    registry.add_argument("action", choices=("add", "list"))
    registry.add_argument("apk", type=Path, nargs="?")
    rpg = commands.add_parser("rpgmaker", help="package an RPG Maker MV/MZ game (www/ folder) into an APK with a WebView")
    rpg.add_argument("source", type=Path)
    rpg.add_argument("--android-jar", type=Path, required=True)
    rpg.add_argument("--output", type=Path, required=True)
    rpg.add_argument("--keystore", type=Path)
    rpg.add_argument("--name")
    transmute = commands.add_parser("transmute", help="build a source project for a native platform")
    transmute.add_argument("source", type=Path)
    transmute.add_argument("--target", choices=("android-arm64",), required=True)
    transmute.add_argument("--apk", action="store_true", help="package and sign an Android APK")
    transmute.add_argument("--export-source", action="store_true", help="include a relocatable source bundle and rebuild plan")
    transmute.add_argument("--sdl-source", type=Path)
    transmute.add_argument("--gfx-source", type=Path)
    transmute.add_argument("--output", type=Path, default=Path("logs/android-builder/output"))
    transmute.add_argument("--revision", help="full commit ID for a local Git repository")
    transmute.add_argument("--sdl-library", type=Path, required=True)
    transmute.add_argument("--sdl-include", type=Path, required=True)
    transmute.add_argument("--gfx-include", type=Path, required=True)
    transmute.add_argument("--gfx-library", type=Path, required=True)
    transmute.add_argument("--sysroot", type=Path, required=True)
    transmute.add_argument("--android-jar", type=Path, required=True)
    transmute.add_argument("--framework-res", type=Path, default=Path("/system/framework/framework-res.apk"))
    transmute.add_argument("--sdl-java", type=Path, required=True)
    transmute.add_argument("--keystore", type=Path)
    transmute.add_argument("--include-dir", type=Path, action="append", default=[], help="extra header directory")
    transmute.add_argument("--lib-dir", type=Path, action="append", default=[], help="extra library directory")
    transmute.add_argument("--lib", action="append", default=[], help="extra library such as -lpng16, in link order")
    transmute.add_argument("--define", action="append", default=[], help="preprocessor definition NAME or NAME=VALUE")
    transmute.add_argument("--assets-dir", type=Path, help="data folder bundled in the APK")
    transmute.add_argument("--assets-as", help="folder name that receives the data inside the data folder")
    transmute.add_argument("--assets-cwd", nargs="?", const=".", help="start the game inside the data folder, or inside this subfolder of it (created if missing)")
    transmute.add_argument("--assets-env", help="environment variable that receives the data folder path")
    transmute.add_argument("--make-var", action="append", default=[], help="Makefile variable NAME=VALUE, as on the make command line")
    transmute.add_argument("--extra-source", type=Path, action="append", default=[], help="extra C or C++ file compiled with the project")
    transmute.add_argument("--source-file", action="append", default=[], help="C or C++ file to build, relative to the project")
    transmute.add_argument("--win32-shim", type=Path, help="folder with the Win32 compatibility layer (include and src)")
    transmute.add_argument("--program", help="executable to build when the project defines several")
    transmute.add_argument("--orientation", help="screen orientation for the app")
    transmute.add_argument("--ignore-unmapped-keys", action="store_true", help="build even if the code uses keys without a touch control")
    add_engine(commands)
    args = parser.parse_args(argv)

    try:
        if args.command == "engine":
            return run_engine(args)
        if args.command == "gradle":
            apk = build_gradle(args.source, output=args.output, module=args.module,
                               system_gradle=args.system_gradle, online=args.online,
                               sdk=args.sdk, keystore=args.keystore, key_alias=args.key_alias,
                               min_sdk_fix=args.min_sdk_fix, no_minify=args.no_minify)
            print(apk)
            return 0
        if args.command == "renpy":
            apk = renpy.package(args.source, args.template, args.sdk, args.output, args.keystore, args.name,
                                version=args.engine_version, sdk_roots=args.sdk_root, desktop_ui=args.desktop_ui)
            app_name = args.name or args.source.resolve().name
            print(f"APK: {apk}")
            print(f"Game files: {apk.with_name(apk.stem + '.gamefiles.tar')}")
            print("Install and provision:")
            print(renpy.provision_commands(apk, "org.fca.renpy." + renpy.slug(app_name)))
            return 0
        if args.command == "port":
            engine = detect_engine(args.source)
            if engine is None:
                raise ValueError("no supported game engine found; for C/C++ projects use transmute")
            if engine["engine"] == "pygame":
                raise ValueError("pygame project detected: use 'fca pygame-runtime' once, then 'fca pygame' (see the README)")
            if engine["engine"] == "rpgmaker":
                jar = args.android_jar or find_android_jar()
                if jar is None:
                    raise ValueError("android.jar not found: pass --android-jar or set ANDROID_HOME")
                apk = rpgmaker.package(args.source, jar, args.output, args.name, args.keystore)
            else:
                apk = renpy.package(args.source, args.template, args.sdk, args.output, args.keystore, args.name)
                print(renpy.provision_commands(apk, "org.fca.renpy." + renpy.slug(args.name or args.source.resolve().name)))
            print(f"{engine['engine']}: {apk}")
            return 0
        if args.command == "renpy-template":
            if args.action == "list":
                print("\n".join(renpy.list_templates()) or "no templates registered")
                return 0
            if args.apk is None:
                raise ValueError("renpy-template add needs the APK")
            version, target = renpy.register_template(args.apk)
            print(f"Ren'Py {version}: {target}")
            return 0
        if args.command == "pygame-runtime":
            print(pygame.prepare_runtime(args.pygame_build, args.output))
            return 0
        if args.command == "pygame":
            jar = args.android_jar or find_android_jar()
            if jar is None:
                raise ValueError("android.jar not found: pass --android-jar or set ANDROID_HOME")
            print(pygame.package(args.source, args.runtime, args.sdl_library, args.sdl_include, args.sdl_java,
                                 args.sysroot, jar, args.output, args.name, args.entry, args.keystore))
            return 0
        if args.command == "rpgmaker":
            print(f"APK: {rpgmaker.package(args.source, args.android_jar, args.output, args.name, args.keystore)}")
            return 0
        if args.command == "corpus":
            entries = run_corpus(args.root, args.split, args.corpus, args.build, read_build_args(args.build_args))
            args.output.write_text(json.dumps(entries, indent=2, ensure_ascii=False) + "\n")
            print(summarize(entries))
            return 0
        if args.command == "verify":
            result = verify_android(args.output, args.serial, quick=args.quick)
            print(json.dumps(result, indent=2, ensure_ascii=False))
            return 0 if result.get("status") == "passed" else 2
        if args.command == "report":
            result = read_report(args.output)
            print(f"Estado: {result.get('status', 'unknown')}")
            print(f"APK: {result.get('apk', 'desconocido')}")
            print(f"Dispositivo: {result.get('device', {}).get('serial', 'desconocido')}")
            print("Comprobaciones:")
            for name, check in result.get("checks", {}).items():
                print(f"  - {name}: {check.get('status', 'unknown')}")
            print("Pendiente:")
            for item in result.get("limitations", []):
                print(f"  - {item}")
            if result.get("error"):
                print(f"Error: {result['error']}")
            return 0 if result.get("status") == "passed" else 2
        if args.command == "winlator":
            drives = dict(winlator.DEFAULT_DRIVES)
            for item in args.drive:
                letter, separator, root = item.partition("=")
                if len(letter) != 1 or not separator:
                    raise ValueError(f"--drive needs LETTER=PATH: {item!r}")
                drives[letter.upper()] = root
            exe = winlator.stage_executable(args.exe, args.stage) if args.stage else args.exe
            name = args.name or Path(exe).stem
            text = winlator.shortcut_text(name, winlator.to_wine_path(Path(exe).resolve(), drives))
            if not args.install:
                print(text, end="")
                return 0
            target = winlator.install_shortcut(name, text, args.container)
            if args.launch:
                result = subprocess.run(winlator.launch_command(args.container, target), text=True, capture_output=True)
                if result.returncode:
                    raise ValueError(f"Could not open Winlator: {result.stderr.strip()}")
            print(target)
            return 0
        if args.command == "winbuild":
            exe = build_windows(args.source, output=args.output, program=args.program, sources=tuple(args.source_file),
                defines=tuple(args.define), include_dirs=tuple(args.include_dir), libs=tuple(args.lib),
                make_vars=_make_vars(args.make_var), subsystem=args.subsystem, arch=args.arch, revision=args.revision)
            print(exe)
            return 0
        if args.command == "transmute":
            if not args.apk:
                raise ValueError("Android transmute requires --apk")
            apk = build_android(args.source, output=args.output, revision=args.revision,
                sdl_library=args.sdl_library, sdl_include=args.sdl_include,
                gfx_include=args.gfx_include, gfx_library=args.gfx_library, sysroot=args.sysroot,
                android_jar=args.android_jar, framework_res=args.framework_res,
                sdl_java=args.sdl_java, keystore=args.keystore,
                extra_includes=tuple(args.include_dir), extra_lib_dirs=tuple(args.lib_dir),
                extra_libs=tuple(args.lib), defines=tuple(args.define), assets_dir=args.assets_dir,
                assets_env=args.assets_env, ignore_unmapped_keys=args.ignore_unmapped_keys,
                make_vars=_make_vars(args.make_var), program=args.program,
                orientation=args.orientation, extra_sources=tuple(args.extra_source),
                sources=tuple(args.source_file), win32_shim=args.win32_shim,
                assets_as=args.assets_as, assets_cwd=args.assets_cwd)
            if args.export_source:
                if args.include_dir or args.lib_dir or args.lib or args.define or args.assets_dir or args.make_var or args.program or args.extra_source or args.source_file or args.win32_shim:
                    raise ValueError("--export-source does not support extra libraries, defines or data yet")
                if not args.sdl_source or not args.gfx_source:
                    raise ValueError("--export-source requires --sdl-source and --gfx-source")
                export_android_source_into(args.output, args.sdl_source, args.gfx_source)
            print(apk)
            return 0
        with tempfile.TemporaryDirectory(prefix="fca-analyze-") as temp:
            root = import_project(args.source, Path(temp) / "project", args.revision)
            result = analyze_project(root)
        result["engine"] = detect_engine(args.source)
        json.dump(result, sys.stdout, indent=2, ensure_ascii=False)
        sys.stdout.write("\n")
        return 0
    except (OSError, ValueError) as exc:
        print(f"fca: {exc}", file=sys.stderr)
        return 2
