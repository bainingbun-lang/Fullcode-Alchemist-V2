from __future__ import annotations

import re
from pathlib import PurePath

from fca.analysis.detect import _cmake_calls, _words

_CXX_SOURCE_SUFFIXES = {".cc", ".cpp", ".cxx"}
_SUPPORTED_STANDARDS = {"11", "14", "17", "20", "23"}
_CXX_STANDARD_FEATURE = re.compile(r"cxx_std_(11|14|17|20|23)")


def detect_cxx(files: dict[str, str], cmake_text: str) -> dict:
    sources = sorted(
        name for name in files
        if PurePath(name).suffix.lower() in _CXX_SOURCE_SUFFIXES
    )

    requested_standards: list[str] = []
    for command, args in _cmake_calls(cmake_text):
        words = _words(args)
        if (command == "set" and len(words) >= 2
                and words[0] == "CMAKE_CXX_STANDARD"):
            requested_standards.append(words[1])
        elif command == "target_compile_features":
            requested_standards.extend(
                match.group(1)
                for word in words[1:]
                if (match := _CXX_STANDARD_FEATURE.fullmatch(word))
            )

    standards = [
        int(value) for value in requested_standards
        if value in _SUPPORTED_STANDARDS
    ]
    standard = max(standards, default=None)
    return {
        "is_cxx": bool(sources),
        "sources": sources,
        "standard": standard,
    }
