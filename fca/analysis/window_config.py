from __future__ import annotations

import re

_IGNORED = re.compile(
    r"//[^\n]*|/\*[\s\S]*?\*/|\"(?:\\.|[^\"\\\n])*\"|'(?:\\.|[^'\\\n])*'"
)
_CREATE_WINDOW = re.compile(r"(?<![\w.])SDL_CreateWindow\s*\(")
_FLAG = re.compile(
    r"(?<![\w])SDL_WINDOW_(RESIZABLE|FULLSCREEN_DESKTOP|FULLSCREEN|ALLOW_HIGHDPI|OPENGL)\b"
)
_INTEGER = re.compile(r"\(?\s*(\d+)\s*\)?")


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


def _size(code: str) -> tuple[int, int] | None:
    for call in _CREATE_WINDOW.finditer(code):
        arguments = _arguments(code, call.end())
        if arguments is None or len(arguments) < 5:
            continue
        width, height = (_INTEGER.fullmatch(argument.strip()) for argument in arguments[3:5])
        if width and height:
            return int(width.group(1)), int(height.group(1))
    return None


def detect_window_config(source: str) -> dict:
    code = _IGNORED.sub(_blank, source)
    size = _size(code)
    orientation = None
    if size:
        orientation = "landscape" if size[0] > size[1] else "portrait" if size[0] < size[1] else None
    return {
        "flags": sorted({f"SDL_WINDOW_{name}" for name in _FLAG.findall(code)}),
        "size": size,
        "orientation": orientation,
    }
