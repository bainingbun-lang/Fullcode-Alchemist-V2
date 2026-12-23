from __future__ import annotations

import re

_IGNORED = re.compile(
    r"//[^\n]*|/\*[\s\S]*?\*/|\"(?:\\.|[^\"\\\n])*\"|'(?:\\.|[^'\\\n])*'"
)
_APIS = (
    ("SDL_GetTicks", r"(?<![\w.])SDL_GetTicks\b"),
    ("SDL_GetPerformanceCounter", r"(?<![\w.])SDL_GetPerformanceCounter\b"),
    ("SDL_AddTimer", r"(?<![\w.])SDL_AddTimer\b"),
    ("SDL_Delay", r"(?<![\w.])SDL_Delay\b"),
    ("std::chrono", r"(?<![\w.])std\s*::\s*chrono\b"),
    ("QueryPerformanceCounter", r"(?<![\w.])QueryPerformanceCounter\b"),
    ("Sleep", r"(?<![\w.:>])Sleep\s*\("),
    ("usleep", r"(?<![\w.>])usleep\s*\("),
    ("clock_gettime", r"(?<![\w.>])clock_gettime\s*\("),
)
_FIXED_STEP = re.compile(r"(?<![\w.])(?:16\.6\d*f?|16(?:\.0+)?f?|1000(?:\.0+)?f?\s*/\s*60(?:\.0+)?f?)(?![\w.])")
_CLOCK_CALL = re.compile(r"[A-Za-z_]\w*(?:Delay|Ticks)\w*")


def _blank(match: re.Match) -> str:
    return "".join(char if char == "\n" else " " for char in match.group())


def detect_timers(source: str) -> dict:
    code = _IGNORED.sub(_blank, source)
    apis = [name for name, pattern in _APIS if re.search(pattern, code)]
    fixed_step = any(
        _CLOCK_CALL.search(line) and _FIXED_STEP.search(line) for line in code.splitlines()
    )
    return {"apis": apis, "uses_fixed_step": fixed_step}
