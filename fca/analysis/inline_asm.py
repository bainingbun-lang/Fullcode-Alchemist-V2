from __future__ import annotations

import re

_COMMENT = re.compile(r"//[^\n]*|/\*[\s\S]*?\*/")
_STRING = re.compile(r"\"(?:\\.|[^\"\\\n])*\"|'(?:\\.|[^'\\\n])*'")
_GCC = re.compile(r"(?<![\w.>])(?:__asm__|asm)(?:\s+(?:volatile|__volatile__|__volatile|inline|__inline__|goto))*\s*\(")
_MSVC = re.compile(r"(?<![\w.>])__asm\b(?!\s*\()")
_X86_REGISTER = re.compile(r"\b(?:[er]ax|xmm\d+)\b", re.IGNORECASE)
_ARM_HINT = re.compile(r"\b(?:ldr|str)(?:b|h|d|ex)?\b|\br0\b", re.IGNORECASE)
_MOV = re.compile(r"\bmov\w*\b", re.IGNORECASE)
_PAIRS = {"(": ")", "{": "}"}


def _blank(match: re.Match) -> str:
    return "".join(char if char == "\n" else " " for char in match.group())


def _closing(code: str, opening: int) -> int | None:
    opener = code[opening]
    closer = _PAIRS[opener]
    depth = 0
    for index in range(opening, len(code)):
        if code[index] == opener:
            depth += 1
        elif code[index] == closer:
            depth -= 1
            if depth == 0:
                return index
    return None


def _arch(body: str) -> str:
    if _X86_REGISTER.search(body):
        return "x86"
    if _ARM_HINT.search(body):
        return "arm"
    return "x86" if _MOV.search(body) else "desconocida"


def _msvc_body(blanked: str, text: str, start: int) -> str | None:
    cursor = start
    while cursor < len(blanked) and blanked[cursor] in " \t\r\n":
        cursor += 1
    if cursor >= len(blanked):
        return None
    if blanked[cursor] == "{":
        end = _closing(blanked, cursor)
        return text[cursor + 1:end] if end is not None else text[cursor + 1:]
    line_end = blanked.find("\n", start)
    line_end = len(blanked) if line_end == -1 else line_end
    return text[start:line_end] if blanked[start:line_end].strip() else None


def detect_inline_asm(source: str) -> list[dict]:
    text = _COMMENT.sub(_blank, source)
    blanked = _STRING.sub(_blank, text)
    found = []
    for match in _GCC.finditer(blanked):
        end = _closing(blanked, match.end() - 1)
        body = text[match.end():end] if end is not None else text[match.end():]
        found.append((match.start(), "gcc", body))
    for match in _MSVC.finditer(blanked):
        body = _msvc_body(blanked, text, match.end())
        if body is not None:
            found.append((match.start(), "msvc", body))
    return [
        {"line": blanked.count("\n", 0, start) + 1, "kind": kind, "arch": _arch(body)}
        for start, kind, body in sorted(found)
    ]
