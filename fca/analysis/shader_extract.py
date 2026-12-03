from __future__ import annotations

from bisect import bisect_right
import re

_TOKEN = re.compile(
    r"""
    //[^\r\n]*
  | /\*[\s\S]*?\*/
  | (?P<literal>
        (?<![A-Za-z0-9_])
        (?:
            (?:u8|u|U|L)?R"(?P<delimiter>[^\s()\\]{0,16})
            \((?P<raw>[\s\S]*?)\)(?P=delimiter)"
          | (?:u8|u|U|L)?"(?P<quoted>(?:\\[\s\S]|[^"\\])*)"
        )
    )
  | (?<![A-Za-z0-9_])(?:u8|u|U|L)?'(?:\\[\s\S]|[^'\\])*'
    """,
    re.VERBOSE,
)
_SEPARATORS = re.compile(
    r"(?:\s+|//[^\r\n]*(?:\r\n|\r|\n|$)|/\*[\s\S]*?\*/)*"
)
_ASSIGNMENT_NAME = re.compile(
    r"(?P<name>[A-Za-z_]\w*)\s*(?:\[[^\]]*\]\s*)?=\s*\Z"
)
_SHADER_CREATION = re.compile(
    r"(?<![A-Za-z0-9_])glCreateShader\s*\(\s*"
    r"(?P<kind>GL_VERTEX_SHADER|GL_FRAGMENT_SHADER)\s*\)"
)
_MAIN_FUNCTION = re.compile(r"\bvoid\s+main\s*\(")
_LINE_BREAK = re.compile(r"\r\n|\r|\n")
_SIMPLE_ESCAPES = {
    "'": "'",
    '"': '"',
    "?": "?",
    "\\": "\\",
    "a": "\a",
    "b": "\b",
    "f": "\f",
    "n": "\n",
    "r": "\r",
    "t": "\t",
    "v": "\v",
}


def _blank_token(match: re.Match) -> str:
    return "".join(char if char in "\r\n" else " " for char in match.group())


def _literal_groups(source: str) -> list[list[re.Match]]:
    groups = []
    current = []
    for match in _TOKEN.finditer(source):
        if match.group("literal") is None:
            continue
        if current:
            gap = source[current[-1].end():match.start()]
            if _SEPARATORS.fullmatch(gap) is None:
                groups.append(current)
                current = []
        current.append(match)
    if current:
        groups.append(current)
    return groups


def _escaped_codepoint(text: str, start: int, size: int | None) -> tuple[str, int] | None:
    if size is None:
        end = start
        while end < len(text) and text[end] in "0123456789abcdefABCDEF":
            end += 1
    else:
        end = min(start + size, len(text))
    digits = text[start:end]
    if not digits or any(char not in "0123456789abcdefABCDEF" for char in digits):
        return None
    value = int(digits, 16)
    if value > 0x10FFFF:
        return None
    return chr(value), end


def _decode_quoted(text: str) -> str:
    decoded = []
    cursor = 0
    while cursor < len(text):
        if text[cursor] != "\\":
            decoded.append(text[cursor])
            cursor += 1
            continue
        if cursor + 1 == len(text):
            decoded.append("\\")
            break
        escaped = text[cursor + 1]
        if escaped == "\r":
            cursor += 3 if text[cursor + 2:cursor + 3] == "\n" else 2
            continue
        if escaped == "\n":
            cursor += 2
            continue
        if escaped in _SIMPLE_ESCAPES:
            decoded.append(_SIMPLE_ESCAPES[escaped])
            cursor += 2
            continue
        if escaped in "01234567":
            end = cursor + 2
            while end < min(cursor + 4, len(text)) and text[end] in "01234567":
                end += 1
            decoded.append(chr(int(text[cursor + 1:end], 8)))
            cursor = end
            continue
        if escaped == "x":
            codepoint = _escaped_codepoint(text, cursor + 2, None)
            if codepoint is not None:
                value, cursor = codepoint
                decoded.append(value)
                continue
        if escaped in ("u", "U"):
            codepoint = _escaped_codepoint(text, cursor + 2, 4 if escaped == "u" else 8)
            if codepoint is not None:
                value, cursor = codepoint
                decoded.append(value)
                continue
        decoded.append(escaped)
        cursor += 2
    return "".join(decoded)


def _literal_text(match: re.Match) -> str:
    raw = match.group("raw")
    if raw is not None:
        return raw
    return _decode_quoted(match.group("quoted"))


def _stage_from_name(name: str | None) -> str | None:
    if name is None:
        return None
    lowered = name.lower()
    names_vertex = "vertex" in lowered
    names_fragment = "fragment" in lowered
    if names_vertex == names_fragment:
        return None
    return "vertex" if names_vertex else "fragment"


def _distance(group_start: int, group_end: int, creation: re.Match) -> int:
    if creation.end() < group_start:
        return group_start - creation.end()
    if creation.start() > group_end:
        return creation.start() - group_end
    return 0


def _shaders(source: str) -> list[dict]:
    code = _TOKEN.sub(_blank_token, source)
    creations = list(_SHADER_CREATION.finditer(code))
    line_starts = [0]
    line_starts.extend(match.end() for match in _LINE_BREAK.finditer(source))
    shaders = []

    for group in _literal_groups(source):
        text = "".join(_literal_text(match) for match in group)
        if _MAIN_FUNCTION.search(text) is None:
            continue
        start = group[0].start()
        assignment = _ASSIGNMENT_NAME.search(code[:start])
        stage = _stage_from_name(
            assignment.group("name") if assignment is not None else None
        )
        if stage is None and creations:
            nearest = min(
                creations,
                key=lambda creation: _distance(start, group[-1].end(), creation),
            )
            stage = "vertex" if nearest.group("kind") == "GL_VERTEX_SHADER" else "fragment"
        if stage is None:
            continue
        shaders.append({
            "stage": stage,
            "text": text,
            "line": bisect_right(line_starts, start),
            "span": (start, group[-1].end()),
        })
    return shaders


def extract_shaders(source: str) -> list[dict]:
    return [{key: shader[key] for key in ("stage", "text", "line")} for shader in _shaders(source)]
