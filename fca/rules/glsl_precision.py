from __future__ import annotations

import re

_PRECISION_DECLARATION = "precision highp float;"
_COMMENT = re.compile(r"//[^\r\n]*|/\*[\s\S]*?\*/")
_FLOAT_PRECISION = re.compile(
    r"\bprecision\s+(?:lowp|mediump|highp)\s+float\s*;"
)
_VERSION = re.compile(
    r"^[ \t]*#[ \t]*version[ \t]+([0-9]+)"
    r"(?:[ \t]+([A-Za-z]+))?[ \t]*\r?$",
    re.MULTILINE,
)
_HEADER_DIRECTIVE = re.compile(
    r"^[ \t]*#[ \t]*(version|extension)\b"
)


def _code_without_comments(source: str) -> str:
    return _COMMENT.sub(
        lambda match: "".join(
            char if char in "\r\n" else " " for char in match.group()
        ),
        source,
    )


def _is_gles(code: str) -> bool:
    version = _VERSION.search(code)
    if version is None:
        return True
    number, profile = version.groups()
    return profile == "es" or (number == "100" and profile is None)


def _insertion_offset(code: str) -> int:
    offset = 0
    insertion_offset = 0
    for line in code.splitlines(keepends=True):
        stripped = line.strip()
        if not stripped:
            offset += len(line)
            continue
        if not stripped.startswith("#"):
            break
        if _HEADER_DIRECTIVE.match(line):
            insertion_offset = offset + len(line)
        offset += len(line)
    return insertion_offset


def _line_ending(source: str) -> str:
    ending = re.search(r"\r\n|\n|\r", source)
    return ending.group() if ending else "\n"


def adapt_precision(source: str, stage: str) -> str:
    if stage != "fragment":
        return source

    code = _code_without_comments(source)
    if _FLOAT_PRECISION.search(code) or not _is_gles(code):
        return source

    offset = _insertion_offset(code)
    ending = _line_ending(source)
    separator = "" if offset == 0 or source[:offset].endswith(("\r", "\n")) else ending
    return (
        source[:offset]
        + separator
        + _PRECISION_DECLARATION
        + ending
        + source[offset:]
    )
