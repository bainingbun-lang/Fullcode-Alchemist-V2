from __future__ import annotations

import re

from fca.rules.gles_unsupported import _code_only

_GLES_300_VERSION = re.compile(
    r"^[ \t]*#[ \t]*version[ \t]+300[ \t]+es[ \t]*\r?$",
    re.MULTILINE,
)
_QUALIFIER = re.compile(r"(?<!\w)(?:attribute|varying)(?!\w)")
_REPLACEMENTS_BY_STAGE = {
    "vertex": {"attribute": "in", "varying": "out"},
    "fragment": {"varying": "in"},
}


def adapt_qualifiers(source: str, stage: str) -> str:
    replacements = _REPLACEMENTS_BY_STAGE.get(stage)
    if replacements is None:
        return source

    code = _code_only(source)
    if not _GLES_300_VERSION.search(code):
        return source

    chunks = []
    cursor = 0
    for match in _QUALIFIER.finditer(code):
        replacement = replacements.get(match.group())
        if replacement is None:
            continue
        chunks.append(source[cursor:match.start()])
        chunks.append(replacement)
        cursor = match.end()

    chunks.append(source[cursor:])
    return "".join(chunks)
