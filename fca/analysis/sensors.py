from __future__ import annotations

import re

from fca.rules.gles_unsupported import _code_only

_SENSOR_KIND = re.compile(
    r"(?<![A-Za-z0-9_])"
    r"SDL_SENSOR_(?:ACCEL|GYRO)(?:_[LR])?"
    r"(?![A-Za-z0-9_])"
)
_SENSOR_CALL = re.compile(
    r"(?<![A-Za-z0-9_])"
    r"(?P<name>SDL_NumSensors|SDL_SensorOpen|SDL_SensorGetData)"
    r"(?![A-Za-z0-9_])\s*\("
)


def detect_sensors(source: str) -> dict:
    code = _code_only(source)
    kinds = sorted(set(_SENSOR_KIND.findall(code)))
    calls = sorted({match.group("name") for match in _SENSOR_CALL.finditer(code)})
    return {
        "uses_sensors": bool(kinds or calls),
        "kinds": kinds,
        "calls": calls,
    }
