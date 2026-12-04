from __future__ import annotations

import json
import shlex
import subprocess
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

from fca.analysis.detect import analyze_project
from fca.analysis.importer import import_project

DEFAULT_CORPUS = Path(__file__).resolve().parents[2] / "tests" / "corpus.json"
OUTCOMES = ("ok", "sin_objetivos", "error", "ausente")
BUILD_OUTCOMES = ("ok", "falla", "tiempo")
BUILD_TIMEOUT = 900


def _build_command(mode: str, folder: Path, output: Path, extra: list[str]) -> list[str]:
    base = [sys.executable, "-m", "fca"]
    if mode == "windows":
        return [*base, "winbuild", str(folder), "--output", str(output), *extra]
    return [*base, "transmute", str(folder), "--target", "android-arm64", "--apk", "--output", str(output), *extra]


def _build(folder: Path, mode: str, extra: list[str], runner) -> dict:
    with tempfile.TemporaryDirectory(prefix="fca-corpus-build-") as temp:
        command = _build_command(mode, folder, Path(temp) / "out", extra)
        try:
            done = runner(command, capture_output=True, text=True, timeout=BUILD_TIMEOUT)
        except subprocess.TimeoutExpired:
            return {"result": "tiempo", "detail": f"mas de {BUILD_TIMEOUT} s"}
    if done.returncode == 0:
        return {"result": "ok"}
    lines = [line for line in (done.stderr or done.stdout or "").splitlines() if line.strip()]
    return {"result": "falla", "detail": lines[-1][:300] if lines else f"codigo {done.returncode}"}


def _analyze(folder: Path) -> dict:
    try:
        with tempfile.TemporaryDirectory(prefix="fca-corpus-") as temp:
            root = import_project(folder, Path(temp) / "project")
            result = analyze_project(root)
    except (OSError, ValueError) as exc:
        return {"result": "error", "detail": str(exc)}
    targets = result.get("targets", [])
    return {
        "result": "ok" if targets else "sin_objetivos",
        "build_systems": result.get("build_systems", []),
        "languages": result.get("languages", []),
        "targets": len(targets),
    }


def run_corpus(
    root: Path,
    split: str | None = None,
    corpus: Path = DEFAULT_CORPUS,
    build: str | None = None,
    build_args: list[str] | None = None,
    runner=subprocess.run,
) -> list[dict]:
    projects = json.loads(Path(corpus).read_text())["projects"]
    entries = []
    for project in projects:
        if split and project.get("split") != split:
            continue
        folder = Path(root) / project["id"]
        outcome = _analyze(folder) if folder.is_dir() else {"result": "ausente"}
        entry = {"id": project["id"], "split": project.get("split"), "wave": project.get("wave"), **outcome}
        if build and outcome["result"] != "ausente":
            entry["build"] = _build(folder, build, build_args or [], runner)
        entries.append(entry)
    return entries


def summarize(entries: list[dict]) -> str:
    groups = defaultdict(lambda: dict.fromkeys(OUTCOMES, 0))
    for entry in entries:
        groups[(entry["wave"], entry["split"])][entry["result"]] += 1
    lines = ["oleada split ok sin_objetivos error ausente tasa"]
    for (wave, split), counts in sorted(groups.items(), key=lambda item: (str(item[0][0]), str(item[0][1]))):
        present = counts["ok"] + counts["sin_objetivos"] + counts["error"]
        rate = f"{100 * counts['ok'] // present}%" if present else "-"
        lines.append(f"{wave} {split} {counts['ok']} {counts['sin_objetivos']} {counts['error']} {counts['ausente']} {rate}")
    built = [entry["build"]["result"] for entry in entries if "build" in entry]
    if built:
        counts = {name: built.count(name) for name in BUILD_OUTCOMES}
        rate = 100 * counts["ok"] // len(built)
        lines.append(f"compilacion ok {counts['ok']} falla {counts['falla']} tiempo {counts['tiempo']} tasa {rate}%")
    return "\n".join(lines)


def read_build_args(path: Path | None) -> list[str]:
    if path is None:
        return []
    return shlex.split(Path(path).read_text(), comments=False)
