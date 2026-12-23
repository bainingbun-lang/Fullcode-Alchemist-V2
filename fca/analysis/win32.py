from __future__ import annotations

import re

from fca.rules.gles_unsupported import _code_only

_WINDOWS_INCLUDE = re.compile(
    r'^[ \t]*#[ \t]*include[ \t]*'
    r'(?:<[ \t]*windows\.h[ \t]*>|"[ \t]*windows\.h[ \t]*")',
    re.IGNORECASE | re.MULTILINE,
)
_INCLUDE_START = re.compile(r"[ \t]*#[ \t]*include[ \t]*")
_WIN32_CALL = re.compile(
    r"(?<![A-Za-z0-9_])"
    r"(?P<api>CreateWindowEx|GetMessage|PeekMessage|DispatchMessage|"
    r"RegisterClass|LoadLibrary)"
    r"(?![A-Za-z0-9_])\s*\("
)
_ENTRY_DEFINITION = re.compile(
    r"(?<![A-Za-z0-9_])"
    r"(?P<entry>WinMain|wWinMain|main)"
    r"(?![A-Za-z0-9_])\s*\([^;{}]*\)\s*\{"
)
_QUALIFIED_ACCESS = re.compile(
    r"(?:[A-Za-z_][A-Za-z0-9_]*::|\.|->)\s*$"
)
_ENTRY_PRIORITY = ("WinMain", "wWinMain", "main")


def _is_global_match(code: str, match: re.Match) -> bool:
    return _QUALIFIED_ACCESS.search(code, 0, match.start()) is None


def _includes_windows_h(source: str, code: str) -> bool:
    return any(
        _INCLUDE_START.match(code, match.start()) is not None
        for match in _WINDOWS_INCLUDE.finditer(source)
    )


def detect_win32(source: str) -> dict:
    code = _code_only(source)
    apis = sorted({
        match.group("api")
        for match in _WIN32_CALL.finditer(code)
        if _is_global_match(code, match)
    })
    entries = {
        match.group("entry")
        for match in _ENTRY_DEFINITION.finditer(code)
        if _is_global_match(code, match)
    }
    entry = next((name for name in _ENTRY_PRIORITY if name in entries), None)
    return {
        "uses_windows_h": _includes_windows_h(source, code),
        "entry": entry,
        "apis": apis,
    }
