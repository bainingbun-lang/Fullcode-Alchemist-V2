from __future__ import annotations

import re

from fca.analysis.detect import _cmake_calls, _words

_NUMERIC_VERSION = re.compile(r"[0-9]+(?:\.[0-9]+)*")
_COMPONENT_MARKERS = {"COMPONENTS", "OPTIONAL_COMPONENTS"}
_COMPONENT_TERMINATORS = {"QUIET", "REQUIRED"}


def _package_details(words: list[str]) -> dict:
    version = None
    if len(words) > 1 and _NUMERIC_VERSION.fullmatch(words[1]):
        version = words[1]

    components = []
    reading_components = False
    for word in words[1:]:
        keyword = word.upper()
        if keyword in _COMPONENT_MARKERS:
            reading_components = True
        elif keyword in _COMPONENT_TERMINATORS:
            reading_components = False
        elif reading_components:
            components.append(word)

    return {
        "name": words[0],
        "required": any(word.upper() == "REQUIRED" for word in words[1:]),
        "components": sorted(components),
        "version": version,
    }


def parse_find_package(cmake_text: str) -> list[dict]:
    packages = []
    for command, args in _cmake_calls(cmake_text):
        if command != "find_package":
            continue
        words = _words(args)
        if words:
            packages.append(_package_details(words))
    return packages
