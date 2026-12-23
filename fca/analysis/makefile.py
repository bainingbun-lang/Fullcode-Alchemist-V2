from __future__ import annotations

import re

_COMMENT = re.compile(r"(?<!\\)#.*")
_ASSIGN = re.compile(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*(\+=|::=|:=|\?=|=)\s*(.*)$")
_RULE = re.compile(r"^([^\s:=#][^:=]*?)\s*::?(?!=)")
_REFERENCE = re.compile(r"\$\([^()]*(?:\([^()]*\)[^()]*)*\)|\$\{[^{}]*\}|\$[A-Za-z@<^?*]")
_SOURCE = re.compile(r"(?!-)[\w./+-]+\.(?:c|cc|cpp|cxx)")
_NOT_TARGET = set("%$()*?[]")


def _words(value: str) -> list[str]:
    return [word for word in _REFERENCE.sub("$", value).split() if "$" not in word]


def _unique(items) -> list[str]:
    return list(dict.fromkeys(items))


def parse_makefile(text: str) -> dict:
    variables: dict[str, list[str]] = {}
    targets: set[str] = set()
    sources: list[str] = []
    for raw in re.sub(r"\\\r?\n", " ", text).splitlines():
        line = _COMMENT.sub("", raw).strip()
        if not line:
            continue
        sources.extend(token for token in line.split() if _SOURCE.fullmatch(token))
        if raw.startswith("\t"):
            continue
        assignment = _ASSIGN.match(line)
        if assignment:
            name, operator, value = assignment.groups()
            words = _words(value)
            if operator == "+=":
                variables.setdefault(name, []).extend(words)
            elif operator == "?=":
                variables.setdefault(name, words)
            else:
                variables[name] = words
            continue
        rule = _RULE.match(line)
        if rule:
            targets.update(
                name for name in rule.group(1).split()
                if not name.startswith(".") and not _NOT_TARGET & set(name)
            )
    flags = [word for name in ("CFLAGS", "CXXFLAGS") for word in variables.get(name, []) if word.startswith("-")]
    libs = [word for name in ("LDLIBS", "LDFLAGS") for word in variables.get(name, []) if word.startswith("-l") and len(word) > 2]
    return {
        "targets": sorted(targets),
        "sources": _unique(sources),
        "cflags": _unique(flags),
        "libs": _unique(libs),
    }
