from __future__ import annotations

import re

from fca.rules.gles_unsupported import _code_only

_ES_MAJOR = 2
_ES_MINOR = 0
_VERSION_VALUES = {
    "SDL_GL_CONTEXT_MAJOR_VERSION": str(_ES_MAJOR),
    "SDL_GL_CONTEXT_MINOR_VERSION": str(_ES_MINOR),
}
_CORE_PROFILE = "SDL_GL_CONTEXT_PROFILE_CORE"
_GL_ATTRIBUTE_CALL = re.compile(
    r"""
    (?<!\w)SDL_GL_SetAttribute[ \t\r\n]*\([ \t\r\n]*
    (?P<attribute>
        SDL_GL_CONTEXT_MAJOR_VERSION
      | SDL_GL_CONTEXT_MINOR_VERSION
      | SDL_GL_CONTEXT_PROFILE_MASK
    )
    [ \t\r\n]*,[ \t\r\n]*
    (?P<value>[^,;()]+?)
    [ \t\r\n]*\)[ \t\r\n]*;
    """,
    re.VERBOSE,
)
_LINE_BREAK = re.compile(r"\r\n|\n|\r")


def _standalone_call_bounds(source: str, start: int, end: int) -> tuple[int, int]:
    line_start = max(
        source.rfind("\n", 0, start),
        source.rfind("\r", 0, start),
    ) + 1
    ending = _LINE_BREAK.search(source, end)
    line_end = ending.start() if ending else len(source)
    if source[line_start:start].strip(" \t") or source[end:line_end].strip(" \t"):
        return start, end
    return line_start, ending.end() if ending else line_end


def map_gl_attributes(source: str) -> dict:
    code = _code_only(source)
    chunks = []
    removed = []
    cursor = 0

    for match in _GL_ATTRIBUTE_CALL.finditer(code):
        attribute = match.group("attribute")
        version = _VERSION_VALUES.get(attribute)
        if version is not None:
            chunks.append(source[cursor:match.start("value")])
            chunks.append(version)
            cursor = match.end("value")
            continue

        if match.group("value").strip() != _CORE_PROFILE:
            continue

        removed.append(source[match.start():match.end()])
        start, end = _standalone_call_bounds(source, match.start(), match.end())
        chunks.append(source[cursor:start])
        cursor = end

    chunks.append(source[cursor:])
    return {
        "es_major": _ES_MAJOR,
        "es_minor": _ES_MINOR,
        "removed": removed,
        "source": "".join(chunks),
    }
