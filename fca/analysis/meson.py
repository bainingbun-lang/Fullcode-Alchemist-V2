from __future__ import annotations

import re

_STRING = re.compile(r"'''[\s\S]*?'''|'(?:\\.|[^'\\\n])*'")
_TOKEN = re.compile(r"'''[\s\S]*?'''|'(?:\\.|[^'\\\n])*'|#[^\n]*")
_PROJECT = re.compile(r"(?<![\w.])project\s*\(\s*'([^']*)'")
_EXECUTABLE = re.compile(r"(?<![\w.])executable\s*\(")
_DEPENDENCY = re.compile(r"(?<![\w.])dependency\s*\(\s*'([^']+)'")
_KEYWORD = re.compile(r"([A-Za-z_]\w*)\s*:(?!=)")


def _without_comments(text: str) -> str:
    return _TOKEN.sub(lambda match: " " if match.group().startswith("#") else match.group(), text)


def _strings(text: str) -> list[str]:
    return [match.group().strip("'") for match in _STRING.finditer(text) if len(match.group()) >= 2]


def _call_arguments(code: str, start: int) -> list[str] | None:
    arguments: list[str] = []
    current: list[str] = []
    depth = 0
    index = start
    while index < len(code):
        char = code[index]
        if char == "'":
            literal = _STRING.match(code, index)
            if literal:
                current.append(literal.group())
                index = literal.end()
                continue
        if char in "([{":
            depth += 1
        elif char in ")]}":
            if depth == 0:
                arguments.append("".join(current))
                return arguments
            depth -= 1
        elif char == "," and depth == 0:
            arguments.append("".join(current))
            current = []
            index += 1
            continue
        current.append(char)
        index += 1
    return None


def _executable(arguments: list[str]) -> dict | None:
    positional = []
    sources: list[str] = []
    for argument in arguments:
        text = argument.strip()
        keyword = _KEYWORD.match(text)
        if keyword is None:
            positional.append(text)
        elif keyword.group(1) == "sources":
            sources.extend(_strings(text[keyword.end():]))
    if not positional or _STRING.fullmatch(positional[0]) is None:
        return None
    for argument in positional[1:]:
        sources.extend(_strings(argument))
    return {"name": positional[0].strip("'"), "sources": list(dict.fromkeys(sources))}


def parse_meson(text: str) -> dict:
    code = _without_comments(text)
    project = _PROJECT.search(code)
    executables = []
    for call in _EXECUTABLE.finditer(code):
        arguments = _call_arguments(code, call.end())
        found = _executable(arguments) if arguments else None
        if found:
            executables.append(found)
    return {
        "project": project.group(1) if project else None,
        "executables": executables,
        "dependencies": sorted(set(_DEPENDENCY.findall(code))),
    }
