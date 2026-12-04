from __future__ import annotations

import json
import tempfile
from collections import defaultdict
from pathlib import Path

from fca.analysis.detect import analyze_project
from fca.analysis.importer import import_project

DEFAULT_CORPUS = Path(__file__).resolve().parents[2] / "tests" / "corpus.json"
OUTCOMES = ("ok", "sin_objetivos", "error", "ausente")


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


def run_corpus(root: Path, split: str | None = None, corpus: Path = DEFAULT_CORPUS) -> list[dict]:
    projects = json.loads(Path(corpus).read_text())["projects"]
    entries = []
    for project in projects:
        if split and project.get("split") != split:
            continue
        folder = Path(root) / project["id"]
        outcome = _analyze(folder) if folder.is_dir() else {"result": "ausente"}
        entries.append({"id": project["id"], "split": project.get("split"), "wave": project.get("wave"), **outcome})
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
    return "\n".join(lines)
