from __future__ import annotations

import re

from fca.rules.gles_unsupported import _code_only

_DESKTOP_GL_INCLUDE = re.compile(
    r"""
    (?:(?<=\n)|(?<=\r)|\A)
    (?P<indentation>[ \t]*)
    \#[ \t]*include[ \t]*
    <(?P<header>GL/gl\.h|OpenGL/gl\.h|GL/glew\.h|SDL_opengl\.h)>
    """,
    re.VERBOSE,
)
_LINE_BREAK = re.compile(r"\r\n|\n|\r")
_GLES2_HEADER = "GLES2/gl2.h"
_GLES2_EXT_HEADER = "GLES2/gl2ext.h"


def _line_ending(source: str, offset: int) -> str:
    ending = _LINE_BREAK.search(source, offset)
    if ending is not None:
        return ending.group()
    previous_ending = _LINE_BREAK.search(source)
    return previous_ending.group() if previous_ending else "\n"


def _removable_directive_end(source: str, offset: int) -> int:
    ending = _LINE_BREAK.search(source, offset)
    line_end = ending.start() if ending else len(source)
    if source[offset:line_end].strip():
        return offset
    return ending.end() if ending else line_end


def rewrite_gl_includes(source: str) -> tuple[str, list[str]]:
    code = _code_only(source)
    chunks = []
    replaced = []
    cursor = 0
    pair_inserted = False

    for match in _DESKTOP_GL_INCLUDE.finditer(code):
        chunks.append(source[cursor:match.start()])
        replaced.append(match.group("header"))
        directive_end = match.end()

        if not pair_inserted:
            original_prefix = source[match.start():match.start("header")]
            indentation = match.group("indentation")
            ending = _line_ending(source, match.end())
            chunks.append(
                f"{original_prefix}{_GLES2_HEADER}>{ending}"
                f"{indentation}#include <{_GLES2_EXT_HEADER}>"
            )
            pair_inserted = True
        else:
            directive_end = _removable_directive_end(source, directive_end)

        cursor = directive_end

    chunks.append(source[cursor:])
    return "".join(chunks), replaced
