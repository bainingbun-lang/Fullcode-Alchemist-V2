from __future__ import annotations

import shlex

from fca.analysis.make_objects import resolve_make_objects
from fca.analysis.make_programs import find_make_programs
from fca.analysis.make_variables import expand_make_variables

_FLAG_SUFFIXES = ("CPPFLAGS", "CFLAGS", "CXXFLAGS")
_LIBRARY_SUFFIXES = ("LIBS", "LDLIBS", "LDFLAGS")


def _words(variables: dict[str, str], suffixes: tuple[str, ...]) -> list[str]:
    found = []
    for name, value in variables.items():
        if not name.endswith(suffixes):
            continue
        try:
            found.extend(shlex.split(value))
        except ValueError:
            found.extend(value.split())
    return found


def _unique(items) -> list[str]:
    return list(dict.fromkeys(items))


def _clean_directory(path: str) -> str:
    return path[2:] if path.startswith("./") else path


def analyze_make_project(text: str, files: set[str], overrides: dict[str, str] | None = None) -> dict:
    overrides = dict(overrides or {})
    overrides.setdefault("UNAME_S", "Linux")
    variables = expand_make_variables(text, overrides, files)
    flags = _words(variables, _FLAG_SUFFIXES)
    defines = _unique(word[2:] for word in flags if word.startswith("-D") and len(word) > 2)
    include_dirs = _unique(_clean_directory(word[2:]) for word in flags if word.startswith("-I") and len(word) > 2)
    libraries = _unique(
        word[2:] for word in _words(variables, _LIBRARY_SUFFIXES) if word.startswith("-l") and len(word) > 2
    )
    targets = []
    for program in find_make_programs(text, overrides, files):
        resolved = resolve_make_objects(program["objects"], files)
        targets.append({
            "name": program["name"],
            "type": "executable",
            "sources": resolved["sources"],
            "missing_objects": resolved["missing"],
            "include_dirs": include_dirs,
            "defines": defines,
        })
    return {"targets": targets, "link_libraries": libraries}
