from __future__ import annotations

import sys
from pathlib import Path

from fca.engine import jme
from fca.engine.native import survey
from fca.engine.pipeline import port, replay
from fca.engine.rescue import rescue


def add_engine(commands) -> None:
    engine = commands.add_parser("engine", help="port a Windows C/C++ source project by closing its gaps")
    actions = engine.add_subparsers(dest="action", required=True)
    new = actions.add_parser("port", help="analyze, search for providers and transforms, and build an APK")
    new.add_argument("source", type=Path)
    new.add_argument("--program", help="executable to build when the project defines several")
    new.add_argument("--source-file", action="append", default=[], help="C or C++ file to build, relative to the project")
    new.add_argument("--trust", action="store_true", help="run the project's CMake scripts")
    new.add_argument("--max-attempts", type=int, default=120)
    again = actions.add_parser("replay", help="repeat a port from its fca.lock, without search")
    again.add_argument("lock", type=Path)
    again.add_argument("source", type=Path)
    look = actions.add_parser("survey", help="configure a CMake project for Android and measure what compiles")
    look.add_argument("source", type=Path)
    look.add_argument("--output", type=Path, required=True, help="build directory outside the source; reused to resume")
    look.add_argument("--trust", action="store_true", required=True, help="run the project's CMake scripts")
    look.add_argument("--define", action="append", default=[], help="CMake variable as NAME=VALUE")
    look.add_argument("--jobs", type=int, default=2)
    look.add_argument("--resume", action="store_true", help="keep the previous configuration and only build what is left")
    look.add_argument("--apk", action="store_true", help="package the linked Qt or SDL3 application")
    look.add_argument("--data", type=Path, action="append", default=[],
                      help="folder of game data to add to an SDL3 app, keeping its layout")
    save = actions.add_parser("rescue", help="rebuild everything that can be rebuilt and always write a report")
    save.add_argument("source", type=Path)
    save.add_argument("--output", type=Path, required=True, help="directory outside the source")
    save.add_argument("--trust", action="store_true", required=True, help="run the project's build scripts")
    save.add_argument("--jobs", type=int, default=2)
    save.add_argument("--data", type=Path, action="append", default=[], help="folder of game data for an SDL3 app")
    save.add_argument("--define", action="append", default=[], help="CMake variable as NAME=VALUE")
    java = actions.add_parser("jme", help="package a desktop jMonkeyEngine Maven project as an Android APK")
    java.add_argument("source", type=Path)
    java.add_argument("--output", type=Path, required=True, help="directory outside the source")
    java.add_argument("--app", help="SimpleApplication class with a no-argument constructor")
    java.add_argument("--overlay", type=Path, help="Android replacements and touch layout for this project")
    for command in (new, again):
        command.add_argument("--output", type=Path, required=True, help="new directory outside the source")
        command.add_argument("--verify", action="store_true", help="run the APK on a virtual display (needs root)")


def run_engine(args) -> int:
    if args.action == "jme":
        print(jme.package(args.source, args.output, application=args.app, overlay=args.overlay))
        return 0
    if args.action == "survey":
        report = survey(args.source, args.output, defines=tuple(args.define), jobs=args.jobs,
                        resume=args.resume, apk=args.apk, data=tuple(args.data))
        for item in report["applied"]:
            print(f"applied  {item}")
        for name, value in report.get("areas", {}).items():
            print(f"{value:>10}  {name}")
        print(f"{report['compiled']}/{report['units']} units compiled" if report["configured"] else report["error"])
        if report.get("apk"):
            print(report["apk"])
        return 0 if report.get("units") and report["compiled"] == report["units"] else 2
    if args.action == "rescue":
        print(rescue(args.source, args.output, jobs=args.jobs, data=tuple(args.data),
                     defines=tuple(args.define)).read_text()[:2000])
        return 0
    if args.action == "replay":
        report = replay(args.lock, args.source, args.output, verify=args.verify)
    else:
        report = port(args.source, args.output, program=args.program, trust=args.trust,
                      sources=args.source_file, verify=args.verify, max_attempts=args.max_attempts)
    for item in report["applied"]:
        print(f"applied  {item['rule']}: {item['note'] or ', '.join(item['files'])}")
    for gap in report["unsolved"]:
        print(f"unsolved {gap['kind']} {gap['file']}:{gap['line']} {gap['message']}", file=sys.stderr)
    for name, value in report["coverage"].items():
        print(f"{name:10}{value}")
    print(report["apk"] or f"no APK: {report['reason']}")
    return 0 if report["solved"] else 2
