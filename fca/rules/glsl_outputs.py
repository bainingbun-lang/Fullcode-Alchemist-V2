from __future__ import annotations

import re

from fca.rules.glsl_precision import _code_without_comments

_VERSION = re.compile(
    r"^[ \t]*#[ \t]*version[ \t]+(?P<number>[0-9]+)"
    r"(?:[ \t]+(?P<profile>[A-Za-z]+))?[ \t]*(?=\r?$|\r)",
    re.MULTILINE,
)
_PRECISION = re.compile(
    r"\bprecision\s+(?:lowp|mediump|highp)\s+[A-Za-z_]\w*\s*;"
)
_FRAGMENT_OUTPUT = re.compile(
    r"\bout\s+(?:(?:lowp|mediump|highp)\s+)?[A-Za-z_]\w*\s+"
    r"[A-Za-z_]\w*(?:\s*\[[^\];]*])?"
    r"(?:\s*,\s*[A-Za-z_]\w*(?:\s*\[[^\];]*])?)*\s*;"
)
_LEGACY_COLOR = re.compile(r"\bgl_FragColor\b")
_LINE_BREAK = re.compile(r"\r\n|\n|\r")
_DECLARATION = "out vec4 fragColor;"


def _line_ending(source: str) -> str:
    ending = _LINE_BREAK.search(source)
    return ending.group() if ending else "\n"


def _after_declaration_line(source: str, offset: int) -> int:
    ending = _LINE_BREAK.search(source, offset)
    line_end = ending.start() if ending else len(source)
    if source[offset:line_end].strip():
        return offset
    return ending.end() if ending else line_end


def _replace_legacy_color(source: str, code: str) -> str:
    chunks = []
    cursor = 0
    for match in _LEGACY_COLOR.finditer(code):
        chunks.append(source[cursor:match.start()])
        chunks.append("fragColor")
        cursor = match.end()
    chunks.append(source[cursor:])
    return "".join(chunks)


def adapt_fragment_output(source: str) -> str:
    code = _code_without_comments(source)
    version = _VERSION.search(code)
    if version is None or version.group("number") != "300":
        return source
    if version.group("profile") != "es" or not _LEGACY_COLOR.search(code):
        return source
    if _FRAGMENT_OUTPUT.search(code):
        return source

    precision = _PRECISION.search(code, version.end())
    declaration_end = precision.end() if precision else version.end()
    offset = _after_declaration_line(code, declaration_end)
    ending = _line_ending(source)
    before = "" if source[:offset].endswith(("\r", "\n")) else ending
    after = "" if source[offset:].startswith(("\r", "\n")) else ending
    declared = source[:offset] + before + _DECLARATION + after + source[offset:]
    return _replace_legacy_color(declared, _code_without_comments(declared))
