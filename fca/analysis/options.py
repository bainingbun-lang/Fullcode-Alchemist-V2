from __future__ import annotations

from fca.analysis.detect import _CMAKE_FALSE_VALUES, _cmake_calls, _words


def _enabled(value: str) -> bool:
    normalized = value.upper()
    return normalized not in _CMAKE_FALSE_VALUES and not normalized.endswith("-NOTFOUND")


def _option_details(words: list[str]) -> dict | None:
    if len(words) == 2:
        default = False
    elif len(words) == 3:
        default = _enabled(words[2])
    else:
        return None
    return {"default": default, "description": words[1]}


def _cached_bool_details(words: list[str]) -> dict | None:
    if (len(words) < 5 or words[2].upper() != "CACHE"
            or words[3].upper() != "BOOL"):
        return None
    return {"default": _enabled(words[1]), "description": words[4]}


def parse_options(cmake_text: str) -> dict[str, dict]:
    options = {}
    for command, args in _cmake_calls(cmake_text):
        words = _words(args)
        if command == "option":
            details = _option_details(words)
        elif command == "set":
            details = _cached_bool_details(words)
        else:
            continue
        if details is not None:
            options[words[0]] = details
    return options
