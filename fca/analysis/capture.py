from __future__ import annotations

import re

from fca.rules.gles_unsupported import _code_only

_CAPTURE_CALL = re.compile(
    r"(?<![A-Za-z0-9_])"
    r"(?P<name>SDL_OpenAudioDevice|SDL_GetAudioDeviceName|SDL_PauseAudioDevice)"
    r"\s*\("
)
_ASSIGNMENT = re.compile(
    r"(?P<device>[A-Za-z_]\w*(?:\s*(?:\.|->)\s*[A-Za-z_]\w*)*)"
    r"\s*=\s*\Z"
)
_INTEGER = re.compile(
    r"(?P<sign>[+-]?)"
    r"(?P<digits>0[xX][0-9A-Fa-f]+|0[bB][01]+|[0-9]+)"
    r"(?:[uU](?:[lL]{1,2})?|[lL]{1,2}[uU]?)?\Z"
)
_TRUE_VALUES = {"SDL_TRUE", "true"}
_FALSE_VALUES = {"SDL_FALSE", "false"}


def _matching_parenthesis(code: str, start: int) -> int | None:
    depth = 1
    for position in range(start, len(code)):
        if code[position] == "(":
            depth += 1
        elif code[position] == ")":
            depth -= 1
            if depth == 0:
                return position
    return None


def _calls(code: str):
    for match in _CAPTURE_CALL.finditer(code):
        end = _matching_parenthesis(code, match.end())
        if end is not None:
            yield match.group("name"), code[match.end():end], match.start()


def _split_arguments(arguments: str) -> list[str]:
    if not arguments.strip():
        return []
    result = []
    stack = []
    start = 0
    closing = {")": "(", "]": "[", "}": "{"}
    for position, char in enumerate(arguments):
        if char in "([{":
            stack.append(char)
        elif char in closing:
            if not stack or stack.pop() != closing[char]:
                return []
        elif char == "," and not stack:
            result.append(arguments[start:position].strip())
            start = position + 1
    if stack:
        return []
    result.append(arguments[start:].strip())
    return result


def _strip_outer_parentheses(expression: str) -> str:
    value = expression.strip()
    while value.startswith("(") and value.endswith(")"):
        depth = 0
        enclosing = True
        for position, char in enumerate(value):
            if char == "(":
                depth += 1
            elif char == ")":
                depth -= 1
                if depth == 0 and position != len(value) - 1:
                    enclosing = False
                    break
        if not enclosing or depth != 0:
            break
        value = value[1:-1].strip()
    return value


def _integer_value(expression: str) -> int | None:
    value = _strip_outer_parentheses(expression)
    if value in _TRUE_VALUES:
        return 1
    if value in _FALSE_VALUES:
        return 0
    match = _INTEGER.fullmatch(value)
    if match is None:
        return None
    digits = match.group("digits")
    base = 16 if digits.startswith(("0x", "0X")) else 2 if digits.startswith(("0b", "0B")) else 10
    number = int(digits, base)
    return -number if match.group("sign") == "-" else number


def _assigned_device(code: str, call_start: int) -> str | None:
    match = _ASSIGNMENT.search(code[:call_start])
    if match is None:
        return None
    return re.sub(r"\s+", "", match.group("device"))


def _pause_device(expression: str) -> str:
    return re.sub(r"\s+", "", _strip_outer_parentheses(expression))


def detect_capture(source: str) -> dict:
    code = _code_only(source)
    calls = set()
    capture_devices = set()

    for name, argument_text, call_start in _calls(code):
        arguments = _split_arguments(argument_text)
        if name == "SDL_OpenAudioDevice":
            device = _assigned_device(code, call_start)
            is_capture = len(arguments) >= 2 and _integer_value(arguments[1]) not in (None, 0)
            if is_capture:
                calls.add(name)
                if device is not None:
                    capture_devices.add(device)
            elif device is not None:
                capture_devices.discard(device)
        elif name == "SDL_GetAudioDeviceName":
            if len(arguments) >= 2 and _integer_value(arguments[1]) == 1:
                calls.add(name)
        elif arguments and _pause_device(arguments[0]) in capture_devices:
            calls.add(name)

    ordered_calls = sorted(calls)
    return {"uses_capture": bool(ordered_calls), "calls": ordered_calls}
