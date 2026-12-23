from __future__ import annotations

import re

from fca.rules.gles_unsupported import _code_only

_SSE_IDENTIFIER = re.compile(r"(?<!\w)(?:_mm_[A-Za-z0-9_]+|__m128)(?!\w)")
_SSE_INCLUDE = re.compile(
    r"""
    (?:(?<=\n)|(?<=\r)|\A)
    [ \t]*\#[ \t]*include[ \t]*
    <(?P<header>xmmintrin\.h)>
    """,
    re.VERBOSE,
)
_REPLACEMENTS = {
    "_mm_add_ps": "vaddq_f32",
    "_mm_sub_ps": "vsubq_f32",
    "_mm_mul_ps": "vmulq_f32",
    "_mm_set1_ps": "vdupq_n_f32",
    "_mm_loadu_ps": "vld1q_f32",
    "_mm_storeu_ps": "vst1q_f32",
    "__m128": "float32x4_t",
}


def _replace_identifiers(source: str, code: str) -> tuple[str, list[str]]:
    chunks = []
    unsupported = set()
    cursor = 0

    for match in _SSE_IDENTIFIER.finditer(code):
        name = match.group()
        replacement = _REPLACEMENTS.get(name)
        if replacement is None:
            if name.startswith("_mm_"):
                unsupported.add(name)
            continue

        chunks.append(source[cursor:match.start()])
        chunks.append(replacement)
        cursor = match.end()

    chunks.append(source[cursor:])
    return "".join(chunks), sorted(unsupported)


def _replace_include(source: str, code: str) -> str:
    chunks = []
    cursor = 0

    for match in _SSE_INCLUDE.finditer(code):
        chunks.append(source[cursor:match.start("header")])
        chunks.append("arm_neon.h")
        cursor = match.end("header")

    chunks.append(source[cursor:])
    return "".join(chunks)


def map_sse_intrinsics(source: str) -> tuple[str, list[str]]:
    code = _code_only(source)
    translated, unsupported = _replace_identifiers(source, code)
    translated = _replace_include(translated, _code_only(translated))
    return translated, unsupported
