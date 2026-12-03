from __future__ import annotations

import re

from fca.rules.gles_unsupported import _code_only

_CONTROLLER_API = re.compile(
    r"\b(?:SDL_GameController[A-Za-z0-9_]*|SDL_IsGameController|"
    r"SDL_CONTROLLER_(?:BINDTYPE|TYPE)_[A-Z0-9_]+|SDL_INIT_GAMECONTROLLER)\b"
)
_JOYSTICK_API = re.compile(
    r"\b(?:SDL_Joystick[A-Za-z0-9_]*|SDL_JOYSTICK_[A-Z0-9_]+|"
    r"SDL_INIT_JOYSTICK)\b"
)
_CONTROLLER_BUTTON = re.compile(r"\bSDL_CONTROLLER_BUTTON_[A-Z0-9_]+\b")
_CONTROLLER_AXIS = re.compile(r"\bSDL_CONTROLLER_AXIS_[A-Z0-9_]+\b")
_GAMEPAD_EVENT = re.compile(
    r"\bSDL_(?:"
    r"CONTROLLER(?:AXISMOTION|BUTTONDOWN|BUTTONUP|DEVICEADDED|DEVICEREMOVED|"
    r"DEVICEREMAPPED|TOUCHPADDOWN|TOUCHPADMOTION|TOUCHPADUP|SENSORUPDATE)"
    r"|JOY(?:AXISMOTION|BALLMOTION|HATMOTION|BUTTONDOWN|BUTTONUP|DEVICEADDED|"
    r"DEVICEREMOVED|BATTERYUPDATED)"
    r")\b"
)


def detect_gamepad_input(source: str) -> dict:
    code = _code_only(source)
    buttons = sorted(set(_CONTROLLER_BUTTON.findall(code)))
    axes = sorted(set(_CONTROLLER_AXIS.findall(code)))
    events = sorted(set(_GAMEPAD_EVENT.findall(code)))
    has_controller = (
        _CONTROLLER_API.search(code) is not None
        or bool(buttons or axes)
        or any(event.startswith("SDL_CONTROLLER") for event in events)
    )
    has_joystick = (
        _JOYSTICK_API.search(code) is not None
        or any(event.startswith("SDL_JOY") for event in events)
    )
    if has_controller and has_joystick:
        api = "ambas"
    elif has_controller:
        api = "controller"
    elif has_joystick:
        api = "joystick"
    else:
        api = "ninguna"
    return {
        "api": api,
        "buttons": buttons,
        "axes": axes,
        "events": events,
    }
