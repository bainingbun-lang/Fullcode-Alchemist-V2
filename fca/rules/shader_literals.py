from __future__ import annotations

from fca.analysis.shader_extract import _shaders
from fca.rules.glsl_outputs import adapt_fragment_output
from fca.rules.glsl_precision import adapt_precision
from fca.rules.glsl_qualifiers import adapt_qualifiers
from fca.rules.glsl_version import adapt_glsl_version

_ESCAPES = {"\\": "\\\\", '"': '\\"', "\t": "\\t", "\r": "\\r", "\n": "\\n"}


def _adapt(text: str, stage: str) -> str:
    text = adapt_glsl_version(text)
    text = adapt_qualifiers(text, stage)
    text = adapt_precision(text, stage)
    return adapt_fragment_output(text)


def _literal(text: str, indent: str) -> str:
    pieces = [piece + "\n" for piece in text.split("\n")]
    pieces[-1] = pieces[-1][:-1]
    quoted = ('"' + "".join(_ESCAPES.get(char, char) for char in piece) + '"' for piece in pieces if piece)
    return ("\n" + indent).join(quoted)


def adapt_shader_literals(source: str) -> tuple[str, int]:
    changed = 0
    for shader in sorted(_shaders(source), key=lambda item: item["span"][0], reverse=True):
        adapted = _adapt(shader["text"], shader["stage"])
        if adapted == shader["text"]:
            continue
        start, end = shader["span"]
        line_start = source.rfind("\n", 0, start) + 1
        indent = source[line_start:start] if not source[line_start:start].strip() else " " * len(source[line_start:start])
        source = source[:start] + _literal(adapted, indent) + source[end:]
        changed += 1
    return source, changed
