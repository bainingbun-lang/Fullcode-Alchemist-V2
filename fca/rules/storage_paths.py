from __future__ import annotations

from bisect import bisect_left, bisect_right
import re

from fca.analysis.shader_extract import (
    _TOKEN,
    _blank_token,
    _literal_groups,
    _literal_text,
)

_STORAGE_CALL = re.compile(
    r"""
    (?<![A-Za-z0-9_])
    (?:
        fopen(?![A-Za-z0-9_])[ \t\r\n]*\(
      | std::(?:ifstream|ofstream)(?![A-Za-z0-9_])
        (?:
            [ \t\r\n]*[\(\{]
          | [ \t\r\n]+[A-Za-z_][A-Za-z0-9_]*[ \t\r\n]*[\(\{]
        )
    )
    """,
    re.VERBOSE,
)
_ARGUMENT_END = re.compile(r"[ \t\r\n]*(?:,|\)|\})")
_DRIVE_PREFIX = re.compile(r"^[A-Za-z]:")
_LINE_BREAK = re.compile(r"\r\n|\r|\n")


def _is_relative_path(path: str) -> bool:
    return (
        bool(path)
        and not path.startswith(("/", "\\"))
        and _DRIVE_PREFIX.match(path) is None
    )


def rewrite_storage_paths(source: str) -> tuple[str, list[dict]]:
    code = _TOKEN.sub(_blank_token, source)
    literal_groups = _literal_groups(source)
    group_starts = [group[0].start() for group in literal_groups]
    line_starts = [0]
    line_starts.extend(match.end() for match in _LINE_BREAK.finditer(source))
    chunks = []
    edits = []
    cursor = 0

    for call in _STORAGE_CALL.finditer(code):
        group_index = bisect_left(group_starts, call.end())
        if group_index == len(literal_groups):
            break
        group = literal_groups[group_index]
        literal_start = group[0].start()
        literal_end = group[-1].end()
        if code[call.end():literal_start].strip(" \t\r\n"):
            continue
        if _ARGUMENT_END.match(code, literal_end) is None:
            continue

        path = "".join(_literal_text(literal) for literal in group)
        if not _is_relative_path(path):
            continue

        chunks.append(source[cursor:literal_start])
        chunks.append("fca_storage_path(")
        chunks.append(source[literal_start:literal_end])
        chunks.append(")")
        cursor = literal_end
        edits.append({
            "line": bisect_right(line_starts, literal_start),
            "path": path,
        })

    chunks.append(source[cursor:])
    return "".join(chunks), edits
