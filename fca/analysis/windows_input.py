from __future__ import annotations

import re

from fca.rules.gles_unsupported import _code_only

_INPUT_FUNCTION = re.compile(
    r"(?<![A-Za-z0-9_])"
    r"(?:XInputGetState|XInputSetState|DirectInput8Create|GetAsyncKeyState)"
    r"(?![A-Za-z0-9_])"
)
_XINPUT_BUTTON = re.compile(
    r"(?<![A-Za-z0-9_])XINPUT_GAMEPAD_[A-Z0-9_]+(?![A-Za-z0-9_])"
)
_XINPUT_FUNCTIONS = frozenset({"XInputGetState", "XInputSetState"})
_DIRECTINPUT_FUNCTIONS = frozenset({"DirectInput8Create", "GetAsyncKeyState"})


def detect_windows_input(source: str) -> dict:
    code = _code_only(source)
    functions = sorted(set(_INPUT_FUNCTION.findall(code)))
    buttons = sorted(set(_XINPUT_BUTTON.findall(code)))
    has_xinput = bool(buttons) or not _XINPUT_FUNCTIONS.isdisjoint(functions)
    has_directinput = not _DIRECTINPUT_FUNCTIONS.isdisjoint(functions)
    if has_xinput and has_directinput:
        api = "ambas"
    elif has_xinput:
        api = "xinput"
    elif has_directinput:
        api = "directinput"
    else:
        api = "ninguna"
    return {
        "api": api,
        "functions": functions,
        "buttons": buttons,
    }
