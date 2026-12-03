from __future__ import annotations

import re

from fca.rules.gles_unsupported import _code_only

_BACKGROUND_EVENTS = frozenset({
    "SDL_APP_DIDENTERBACKGROUND",
    "SDL_APP_WILLENTERBACKGROUND",
    "SDL_WINDOWEVENT_MINIMIZED",
})
_LIFECYCLE_EVENT = re.compile(
    r"\bSDL_(?:APP_(?:TERMINATING|LOWMEMORY|WILLENTERBACKGROUND|"
    r"DIDENTERBACKGROUND|WILLENTERFOREGROUND|DIDENTERFOREGROUND)"
    r"|WINDOWEVENT_MINIMIZED)\b"
)


def detect_lifecycle(source: str) -> dict:
    code = _code_only(source)
    events = sorted(set(_LIFECYCLE_EVENT.findall(code)))
    handled = set(events)
    return {
        "events": events,
        "handles_pause": not handled.isdisjoint(_BACKGROUND_EVENTS),
        "missing": sorted(_BACKGROUND_EVENTS.difference(handled)),
    }
