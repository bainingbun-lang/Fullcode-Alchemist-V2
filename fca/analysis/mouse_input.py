from __future__ import annotations

import re

from fca.rules.gles_unsupported import _code_only

_MOUSE_EVENT = re.compile(r"\bSDL_MOUSE(?:MOTION|BUTTONDOWN|BUTTONUP|WHEEL)\b")
_MOUSE_BUTTON = re.compile(r"\bSDL_BUTTON_(?:LEFT|RIGHT|MIDDLE)\b")
_POLLED_STATE = re.compile(r"\bSDL_Get(?:Relative)?MouseState\s*\(")


def detect_mouse_input(source: str) -> dict:
    code = _code_only(source)
    return {
        "events": sorted(set(_MOUSE_EVENT.findall(code))),
        "buttons": sorted(set(_MOUSE_BUTTON.findall(code))),
        "polled": _POLLED_STATE.search(code) is not None,
    }
