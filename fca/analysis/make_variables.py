from __future__ import annotations

import re

_NAME = r"[A-Za-z0-9_.-]+"
_ASSIGNMENT = re.compile(rf"({_NAME})\s*(::=|:=|\?=|\+=|=)\s*(.*)")
_REFERENCE = re.compile(rf"({_NAME})(?::([^=\s]+)=([^\s]*))?")
_REFERENCE_START = re.compile(r"\$\$|\$[({]")
_COMMENT_TOKEN = re.compile(r"(\\*)#|\$\$|\$[({]")
_CONTINUATION = re.compile(r"(?<!\\)((?:\\\\)*)\\\r?\n")
_CONDITIONAL = re.compile(r"(ifdef|ifndef|ifeq|ifneq)(?:\s+(.+))?")
_QUOTED_COMPARISON = re.compile(r"(['\"])(.*?)\1\s+(['\"])(.*?)\3")
_DELIMITERS = {"(": ")", "{": "}"}


def _delimiter_end(text: str, start: int) -> int | None:
    openings = [text[start]]
    index = start + 1
    while index < len(text):
        char = text[index]
        if char == "$" and index + 1 < len(text):
            following = text[index + 1]
            if following in _DELIMITERS:
                openings.append(following)
                index += 2
                continue
            if following == "$":
                index += 2
                continue
        if char == openings[-1]:
            openings.append(char)
        elif char == _DELIMITERS[openings[-1]]:
            openings.pop()
            if not openings:
                return index
        index += 1
    return None


def _without_comment(line: str) -> str:
    parts = []
    index = 0
    while match := _COMMENT_TOKEN.search(line, index):
        parts.append(line[index:match.start()])
        backslashes = match[1]
        if backslashes is not None:
            parts.append(backslashes[:len(backslashes) // 2])
            if len(backslashes) % 2 == 0:
                return "".join(parts)
            parts.append("#")
        elif match[0] == "$$":
            parts.append(match[0])
        else:
            end = _delimiter_end(line, match.end() - 1)
            if end is not None:
                parts.append(line[match.start():end + 1])
                index = end + 1
                continue
            parts.append(match[0])
        index = match.end()
    parts.append(line[index:])
    return "".join(parts)


def _reference_value(reference: str, variables: dict[str, str]) -> str:
    match = _REFERENCE.fullmatch(reference)
    if match is None:
        return ""
    name, suffix, replacement = match.groups()
    value = variables.get(name, "")
    if suffix is None:
        return value
    return " ".join(
        word[:-len(suffix)] + replacement if word.endswith(suffix) else word
        for word in value.split()
    )


def _expand(value: str, variables: dict[str, str]) -> str:
    parts = []
    index = 0
    while match := _REFERENCE_START.search(value, index):
        if match[0] == "$$":
            parts.extend((value[index:match.start()], "$"))
            index = match.end()
            continue
        end = _delimiter_end(value, match.end() - 1)
        if end is None:
            break
        parts.append(value[index:match.start()])
        parts.append(_reference_value(value[match.end():end], variables))
        index = end + 1
    parts.append(value[index:])
    return "".join(parts)


def _comparison_arguments(arguments: str) -> tuple[str, str] | None:
    quoted = _QUOTED_COMPARISON.fullmatch(arguments)
    if quoted:
        return quoted[2], quoted[4]
    if not (arguments.startswith("(") and arguments.endswith(")")):
        return None

    operands = arguments[1:-1]
    index = 0
    while index < len(operands):
        if operands[index] == ",":
            return operands[:index], operands[index + 1:]
        if operands.startswith("$$", index):
            index += 2
            continue
        if operands.startswith(("$(", "${"), index):
            index += 1
        elif operands[index] != "(":
            index += 1
            continue
        end = _delimiter_end(operands, index)
        if end is None:
            return None
        index = end + 1
    return None


def _condition(directive: str, arguments: str, variables: dict[str, str]) -> bool:
    if directive in {"ifdef", "ifndef"}:
        name = _expand(arguments, variables).strip()
        defined = bool(variables.get(name))
        return defined == (directive == "ifdef")

    operands = _comparison_arguments(arguments)
    if operands is None:
        return False
    left, right = (_expand(operand, variables).strip() for operand in operands)
    return (left == right) == (directive == "ifeq")


def expand_make_variables(text: str, overrides: dict[str, str] | None = None) -> dict[str, str]:
    fixed = {name: " ".join(value.split()) for name, value in (overrides or {}).items()}
    variables: dict[str, str] = dict(fixed)
    conditionals: list[tuple[bool, bool]] = []
    active = True
    in_rule = False
    for raw in _CONTINUATION.sub(r"\1 ", text).splitlines():
        line = _without_comment(raw).strip()
        if raw.startswith("\t") and in_rule:
            continue
        if not line:
            continue
        assignment = _ASSIGNMENT.fullmatch(line)
        if assignment:
            in_rule = False
            name, operator, value = assignment.groups()
            if active and name not in fixed and (operator != "?=" or name not in variables):
                expanded = _expand(value, variables)
                if operator == "+=":
                    expanded = variables.get(name, "") + " " + expanded
                variables[name] = " ".join(expanded.split())
            continue

        conditional = _CONDITIONAL.fullmatch(line)
        if conditional:
            directive, arguments = conditional.groups()
            selected = active and _condition(directive, arguments or "", variables)
            conditionals.append((active, selected))
            active = selected
        elif line == "else" and conditionals:
            parent_active, selected = conditionals[-1]
            active = parent_active and not selected
        elif line == "endif" and conditionals:
            active, _ = conditionals.pop()
        else:
            in_rule = ":" in line
    return variables
