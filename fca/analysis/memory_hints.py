from __future__ import annotations

import re

_IGNORED = re.compile(
    r"//[^\n]*|/\*[\s\S]*?\*/|\"(?:\\.|[^\"\\\n])*\"|'(?:\\.|[^'\\\n])*'"
)
_CALL = re.compile(
    r"(?<![\w.>])(malloc|calloc|realloc|VirtualAlloc(?:Ex)?|mmap|aligned_alloc)\s*\("
)
_LIMIT = 1048576
_INTEGER = re.compile(r"(0[xX][0-9a-fA-F]+|\d+)[uUlL]*")


def _blank(match: re.Match) -> str:
    return "".join(char if char == "\n" else " " for char in match.group())


def _arguments(code: str, start: int) -> list[str] | None:
    arguments: list[str] = []
    current: list[str] = []
    depth = 0
    for index in range(start, len(code)):
        char = code[index]
        if char in "([{":
            depth += 1
        elif char in ")]}":
            if depth == 0:
                arguments.append("".join(current))
                return arguments
            depth -= 1
        elif char == "," and depth == 0:
            arguments.append("".join(current))
            current = []
            continue
        current.append(char)
    return None


def _value(expression: str) -> int | None:
    total = None
    for shifted in expression.replace("(", " ").replace(")", " ").split("<<"):
        product = 1
        for factor in shifted.split("*"):
            number = _INTEGER.fullmatch(factor.strip())
            if number is None:
                return None
            product *= int(number.group(1), 0)
        total = product if total is None else total << product
    return total


def _is_large(name: str, arguments: list[str]) -> bool:
    if name == "malloc" and len(arguments) == 1:
        size = _value(arguments[0])
    elif name == "calloc" and len(arguments) == 2:
        first, second = _value(arguments[0]), _value(arguments[1])
        size = first * second if first is not None and second is not None else None
    elif name == "realloc" and len(arguments) == 2:
        size = _value(arguments[1])
    else:
        return False
    return size is not None and size > _LIMIT


def detect_memory_hints(source: str) -> list[dict]:
    code = _IGNORED.sub(_blank, source)
    hints = []
    for call in _CALL.finditer(code):
        name = call.group(1)
        line = code.count("\n", 0, call.start()) + 1
        if name.startswith("VirtualAlloc"):
            kind = "virtualalloc"
        elif name in ("mmap", "aligned_alloc"):
            kind = name
        else:
            arguments = _arguments(code, call.end())
            if arguments is None or not _is_large(name, arguments):
                continue
            kind = "malloc_grande"
        hints.append({"line": line, "kind": kind, "api": name})
    return hints
