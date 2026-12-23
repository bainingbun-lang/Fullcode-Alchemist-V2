from __future__ import annotations

import hashlib
import json
import shutil
from dataclasses import asdict, dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class Gap:
    kind: str
    key: str
    file: str = ""
    line: int = 0
    message: str = ""

    @property
    def ident(self) -> tuple[str, str, str]:
        return (self.kind, self.key, self.file)


@dataclass(frozen=True)
class Edit:
    path: str
    offset: int
    old: str
    new: str


@dataclass(frozen=True)
class Action:
    rule: str
    provides: tuple[str, ...]
    cost: int
    edits: tuple[Edit, ...] = ()
    settings: tuple[tuple[str, str], ...] = ()
    note: str = ""
    fidelity: str = "exacta"

    def to_json(self) -> dict:
        return asdict(self)

    @staticmethod
    def from_json(data: dict) -> "Action":
        return Action(
            data["rule"], tuple(data["provides"]), data["cost"],
            tuple(Edit(**edit) for edit in data["edits"]),
            tuple((key, value) for key, value in data["settings"]),
            data.get("note", ""), data.get("fidelity", "exacta"),
        )

    def values(self, key: str) -> list[str]:
        return [value for name, value in self.settings if name == key]


class EditConflict(ValueError):
    pass


def apply_edits(root: Path, edits: tuple[Edit, ...]) -> None:
    by_path: dict[str, list[Edit]] = {}
    for edit in edits:
        by_path.setdefault(edit.path, []).append(edit)
    for relative, items in by_path.items():
        path = (root / relative).resolve()
        if root.resolve() not in path.parents:
            raise EditConflict(f"edit escapes the workspace: {relative}")
        data = path.read_bytes()
        previous_start = len(data) + 1
        for edit in sorted(items, key=lambda item: item.offset, reverse=True):
            old = edit.old.encode("utf-8", "surrogateescape")
            end = edit.offset + len(old)
            if end > previous_start or data[edit.offset:end] != old:
                raise EditConflict(f"edit no longer matches {relative} at byte {edit.offset}")
            data = data[:edit.offset] + edit.new.encode("utf-8", "surrogateescape") + data[end:]
            previous_start = edit.offset
        path.write_bytes(data)


def revert_edits(root: Path, edits: tuple[Edit, ...]) -> None:
    by_path: dict[str, list[Edit]] = {}
    for edit in edits:
        by_path.setdefault(edit.path, []).append(edit)
    inverse = []
    for items in by_path.values():
        shift = 0
        for edit in sorted(items, key=lambda item: item.offset):
            inverse.append(Edit(edit.path, edit.offset + shift, edit.new, edit.old))
            shift += len(edit.new.encode("utf-8", "surrogateescape")) - len(edit.old.encode("utf-8", "surrogateescape"))
    apply_edits(root, tuple(inverse))


def file_hashes(root: Path) -> dict[str, str]:
    return {
        path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(root.rglob("*"))
        if path.is_file() and not path.is_symlink() and ".git" not in path.relative_to(root).parts
    }


class Workspace:
    def __init__(self, pristine: Path, root: Path):
        self.pristine = Path(pristine)
        self.root = Path(root)
        self._applied: list[Action] = []
        self._fresh = False

    def materialize(self, actions: tuple[Action, ...]) -> str:
        if not self._fresh or list(actions[:len(self._applied)]) != self._applied:
            if self.root.exists():
                shutil.rmtree(self.root)
            shutil.copytree(self.pristine, self.root, ignore=shutil.ignore_patterns(".git"))
            self._applied = []
            self._fresh = True
        for action in actions[len(self._applied):]:
            try:
                apply_edits(self.root, action.edits)
            except EditConflict:
                self._fresh = False
                raise
            self._applied.append(action)
        return self.state_hash(actions)

    def state_hash(self, actions: tuple[Action, ...]) -> str:
        settings = sorted({item for action in actions for item in action.settings})
        payload = json.dumps([file_hashes(self.root), settings], sort_keys=True)
        return hashlib.sha256(payload.encode()).hexdigest()


def conflict(actions: tuple[Action, ...], candidate: Action) -> str | None:
    for action in actions:
        if action == candidate:
            return f"{candidate.rule} is already applied"
        shared = set(action.provides) & set(candidate.provides)
        if shared:
            return f"{candidate.rule} and {action.rule} both provide {', '.join(sorted(shared))}"
    return None
