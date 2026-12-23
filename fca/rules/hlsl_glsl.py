from __future__ import annotations

import re

from fca.rules.glsl_precision import _COMMENT

_TYPES = re.compile(r"\b(float4x4|float2|float3|float4)\b")
_TYPE_NAMES = {"float2": "vec2", "float3": "vec3", "float4": "vec4", "float4x4": "mat4"}
_FUNCTIONS = re.compile(r"\b(lerp|frac)\b(?=\s*\()")
_FUNCTION_NAMES = {"lerp": "mix", "frac": "fract"}
_SATURATE = re.compile(r"\bsaturate\s*\(([^(),]+)\)")
_MUL = re.compile(r"\bmul\s*\(([^(),]+),([^(),]+)\)")


def _translate(code: str) -> str:
    code = _TYPES.sub(lambda match: _TYPE_NAMES[match.group(1)], code)
    code = _FUNCTIONS.sub(lambda match: _FUNCTION_NAMES[match.group(1)], code)
    code = _MUL.sub(lambda match: f"({match.group(2).strip()} * {match.group(1).strip()})", code)
    return _SATURATE.sub(lambda match: f"clamp({match.group(1).strip()}, 0.0, 1.0)", code)


def convert_hlsl_basic(source: str) -> str:
    chunks = []
    cursor = 0
    for comment in _COMMENT.finditer(source):
        chunks.append(_translate(source[cursor:comment.start()]))
        chunks.append(comment.group())
        cursor = comment.end()
    chunks.append(_translate(source[cursor:]))
    return "".join(chunks)
