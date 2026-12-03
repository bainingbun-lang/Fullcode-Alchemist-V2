from __future__ import annotations

import re

from fca.rules.gles_unsupported import _code_only

_VERSION_DIRECTIVE = re.compile(
    r"""
    (?:(?<=\n)|(?<=\r)|\A)
    (?P<prefix>[ \t]*\#[ \t]*version[ \t]+)
    (?P<number>[0-9]+)
    (?:[ \t]+(?P<profile>[A-Za-z]+))?
    (?P<trailing>[ \t]*)
    (?=\r\n|\n|\r|\Z)
    """,
    re.VERBOSE,
)
_GLES_VERSION = "300 es"


def _next_line_offset(source: str, offset: int) -> int:
    if source.startswith("\r\n", offset):
        return offset + 2
    if offset < len(source) and source[offset] in "\r\n":
        return offset + 1
    return offset


def adapt_glsl_version(source: str) -> str:
    version = _VERSION_DIRECTIVE.search(_code_only(source))
    if version is None:
        return source

    number = version.group("number")
    profile = version.group("profile")
    if profile == "es":
        return source

    if number == "120" and profile is None:
        following_line = _next_line_offset(source, version.end())
        return source[:version.start()] + source[following_line:]

    if number != "330" or profile not in (None, "core"):
        return source

    replacement = (
        f"{version.group('prefix')}{_GLES_VERSION}{version.group('trailing')}"
    )
    return source[:version.start()] + replacement + source[version.end():]
