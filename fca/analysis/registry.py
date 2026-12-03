from __future__ import annotations

from bisect import bisect_right
import re

from fca.rules.gles_unsupported import _code_only

_REGISTRY_CALL = re.compile(
    r"(?<![A-Za-z0-9_])"
    r"(?P<function>RegOpenKeyEx|RegCreateKeyEx|RegSetValueEx|RegQueryValueEx|"
    r"RegCloseKey|RegDeleteKey)"
    r"(?![A-Za-z0-9_])\s*\("
)
_HIVE = re.compile(r"(?<![A-Za-z0-9_])HKEY_[A-Z0-9_]+(?![A-Za-z0-9_])")
_LINE_BREAK = re.compile(r"\r\n|\r|\n")
_QUALIFIED_ACCESS = re.compile(
    r"(?:[A-Za-z_][A-Za-z0-9_]*\s*::|\.|->)\s*$"
)


def detect_registry(source: str) -> list[dict]:
    code = _code_only(source)
    line_starts = [0]
    line_starts.extend(match.end() for match in _LINE_BREAK.finditer(source))
    findings = []

    for match in _REGISTRY_CALL.finditer(code):
        if _QUALIFIED_ACCESS.search(code, 0, match.start()) is not None:
            continue
        line = bisect_right(line_starts, match.start())
        line_start = line_starts[line - 1]
        line_end = line_starts[line] if line < len(line_starts) else len(code)
        hive = _HIVE.search(code[line_start:line_end])
        findings.append({
            "line": line,
            "function": match.group("function"),
            "hive": hive.group() if hive is not None else None,
        })
    return findings
