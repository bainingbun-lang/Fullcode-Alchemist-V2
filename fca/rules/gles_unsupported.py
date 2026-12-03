from __future__ import annotations

from bisect import bisect_right
import re

_COMMENT_OR_LITERAL = re.compile(
    r"""
    //[^\r\n]*
  | /\*[\s\S]*?\*/
  | R"(?P<delimiter>[^\s()\\]{0,16})\([\s\S]*?\)(?P=delimiter)"
  | "(?:\\[\s\S]|[^"\\])*"
  | '(?:\\[\s\S]|[^'\\])*'
    """,
    re.VERBOSE,
)
_GL_IDENTIFIER = re.compile(r"(?<!\w)gl\w+")
_LINE_BREAK = re.compile(r"\r\n?|\n")

_IMMEDIATE_MODE_HINT = (
    "Replace immediate-mode rendering with vertex buffers and shader attributes."
)
_MATRIX_HINT = "Maintain matrices on the CPU and pass them to shader uniforms."
_HINT_BY_NAME = {
    "glBegin": _IMMEDIATE_MODE_HINT,
    "glEnd": _IMMEDIATE_MODE_HINT,
    "glPolygonMode": (
        "Use triangle buffers and generate wireframe geometry or shader effects "
        "explicitly."
    ),
    "glDrawBuffer": "Render to framebuffer attachments and fragment shader outputs.",
    "glMatrixMode": _MATRIX_HINT,
    "glLoadIdentity": _MATRIX_HINT,
    "glPushMatrix": _MATRIX_HINT,
}


def _code_only(source: str) -> str:
    return _COMMENT_OR_LITERAL.sub(
        lambda match: "".join(
            char if char in "\r\n" else " " for char in match.group()
        ),
        source,
    )


def _replacement_hint(name: str) -> str | None:
    if name.startswith(("glVertex", "glColor")):
        return _IMMEDIATE_MODE_HINT
    return _HINT_BY_NAME.get(name)


def find_unsupported_gl(source: str) -> list[dict]:
    code = _code_only(source)
    line_starts = [0]
    line_starts.extend(match.end() for match in _LINE_BREAK.finditer(source))

    findings = []
    for match in _GL_IDENTIFIER.finditer(code):
        name = match.group()
        hint = _replacement_hint(name)
        if hint is None:
            continue
        findings.append({
            "name": name,
            "line": bisect_right(line_starts, match.start()),
            "hint": hint,
        })
    return findings
