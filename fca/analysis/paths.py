from __future__ import annotations

from bisect import bisect_right
import re

from fca.analysis.shader_extract import _TOKEN, _blank_token, _literal_text

_WINDOWS_PATH = re.compile(r"(?:[A-Za-z]:[\\/]|\\\\)")
_ABSOLUTE_PATH = re.compile(r"/")
_RELATIVE_CWD_PATH = re.compile(r"\.\.?[\\/]")
_INCLUDE_PREFIX = re.compile(r"[ \t]*#[ \t]*include(?:_next)?[ \t]*\Z")
_LINE_BREAK = re.compile(r"\r\n|\r|\n")


def _path_kind(path: str) -> str | None:
    if _WINDOWS_PATH.match(path):
        return "windows"
    if _ABSOLUTE_PATH.match(path):
        return "absoluta"
    if _RELATIVE_CWD_PATH.match(path):
        return "relativa-cwd"
    return None


def find_hardcoded_paths(source: str) -> list[dict]:
    code = _TOKEN.sub(_blank_token, source)
    line_starts = [0]
    line_starts.extend(match.end() for match in _LINE_BREAK.finditer(source))
    findings = []

    for match in _TOKEN.finditer(source):
        if match.group("literal") is None:
            continue
        line = bisect_right(line_starts, match.start())
        line_start = line_starts[line - 1]
        if _INCLUDE_PREFIX.fullmatch(code[line_start:match.start()]):
            continue
        path = _literal_text(match)
        kind = _path_kind(path)
        if kind is not None:
            findings.append({"path": path, "kind": kind, "line": line})
    return findings
