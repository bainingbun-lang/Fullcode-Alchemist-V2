from __future__ import annotations

import re

_TOKEN = re.compile(r"""'(?:\\.|[^'\\\n])*'|"(?:\\.|[^"\\\n])*"|//[^\n]*|/\*[\s\S]*?\*/""")
_PLUGIN = re.compile(r"""(?<![\w.])id\s*\(?\s*["']([^"'\s]+)["']|(?<![\w.])apply\s+plugin\s*:\s*["']([^"'\s]+)["']""")
_DEPENDENCY = re.compile(r"""(?<![\w.])(?:implementation|api|compileOnly)\s*\(?\s*["']([^"'\s]+)["']""")
_SOURCE_VERSION = re.compile(
    r"""(?<![\w.])sourceCompatibility\b\s*=?\s*(?:JavaVersion\.VERSION_([0-9_]+)|["']?([0-9]+(?:\.[0-9]+)?)["']?)"""
)
_ENUM_VERSION = re.compile(r"\bJavaVersion\.VERSION_([0-9_]+)\b")


def _without_comments(text: str) -> str:
    return _TOKEN.sub(lambda match: match.group() if match.group()[0] in "'\"" else " ", text)


def _unique(items) -> list[str]:
    return list(dict.fromkeys(items))


def _java_version(code: str) -> str | None:
    declared = _SOURCE_VERSION.search(code)
    if declared:
        return (declared.group(1) or declared.group(2)).replace("_", ".")
    named = _ENUM_VERSION.search(code)
    return named.group(1).replace("_", ".") if named else None


def parse_gradle(text: str) -> dict:
    code = _without_comments(text)
    return {
        "plugins": _unique(first or second for first, second in _PLUGIN.findall(code)),
        "dependencies": _unique(name for name in _DEPENDENCY.findall(code) if ":" in name),
        "java_version": _java_version(code),
    }
