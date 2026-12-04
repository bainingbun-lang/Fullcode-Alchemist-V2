from __future__ import annotations

import re
from collections.abc import Set
from fnmatch import fnmatchcase

_NAME = r"[A-Za-z0-9_.-]+"
_ASSIGNMENT = re.compile(rf"({_NAME})\s*(::=|:=|\?=|\+=|=)\s*(.*)")
_REFERENCE = re.compile(rf"({_NAME})(?::([^=\s]+)=([^\s]*))?")
_REFERENCE_START = re.compile(r"\$\$|\$[({]")
_COMMENT_TOKEN = re.compile(r"(\\*)#|\$\$|\$[({]")
_CONTINUATION = re.compile(r"(?<!\\)((?:\\\\)*)\\\r?\n")
_CONDITIONAL = re.compile(r"(ifdef|ifndef|ifeq|ifneq)(?:\s+(.+))?")
_QUOTED_COMPARISON = re.compile(r"(['\"])(.*?)\1\s+(['\"])(.*?)\3")
_DELIMITERS = {"(": ")", "{": "}"}

_FUNCTION_START = re.compile(r"([a-z-]+)[ \t]+")
_FUNCTION_ARGUMENTS = {
    "wildcard": 1, "patsubst": 3, "subst": 3, "addprefix": 2, "addsuffix": 2,
    "notdir": 1, "dir": 1, "basename": 1, "suffix": 1, "filter": 2, "filter-out": 2,
    "sort": 1, "strip": 1, "word": 2, "words": 1, "firstword": 1, "lastword": 1,
    "if": 3, "or": None, "and": None, "findstring": 2, "foreach": 3,
}
_PERCENT = re.compile(r"(\\*)%")


def _function_start(text: str, start: int = 0) -> re.Match[str] | None:
    match = _FUNCTION_START.match(text, start)
    if match and match[1] in _FUNCTION_ARGUMENTS:
        return match
    return None


def _delimiter_end(text: str, start: int, mixed: bool = False) -> int | None:
    openings = [(text[start], mixed or _function_start(text, start + 1) is not None)]
    index = start + 1
    while index < len(text):
        char = text[index]
        if char == "$" and index + 1 < len(text):
            following = text[index + 1]
            if following in _DELIMITERS:
                openings.append((following, _function_start(text, index + 2) is not None))
                index += 2
                continue
            if following == "$":
                index += 2
                continue
        opening, mixed = openings[-1]
        if char == opening or (mixed and char in _DELIMITERS):
            openings.append((char, mixed))
        elif char == _DELIMITERS[opening]:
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
    if "%" in suffix:
        return _patsubst(suffix, replacement, value)
    return " ".join(
        word[:-len(suffix)] + replacement if word.endswith(suffix) else word
        for word in value.split()
    )


def _split_function_arguments(text: str, maximum: int | None) -> list[str]:
    arguments = []
    start = index = 0
    while index < len(text) and (maximum is None or len(arguments) < maximum - 1):
        char = text[index]
        if char == ",":
            arguments.append(text[start:index])
            start = index + 1
        elif char in _DELIMITERS:
            end = _delimiter_end(text, index, mixed=True)
            if end is None:
                break
            index = end
        index += 1
    arguments.append(text[start:])
    return arguments


def _wildcard(patterns: str, files: Set[str]) -> str:
    matches = []
    for pattern in patterns.split():
        if not any(mark in pattern for mark in "*?["):
            if pattern in files:
                matches.append(pattern)
            continue
        segments = pattern.split("/")
        matches.extend(sorted(
            path for path in files
            if path.count("/") == len(segments) - 1
            and all(fnmatchcase(segment, glob) for segment, glob in zip(path.split("/"), segments))
        ))
    return " ".join(matches)


def _percent_parts(pattern: str) -> tuple[str, str | None]:
    prefix = []
    start = 0
    for match in _PERCENT.finditer(pattern):
        backslashes = match[1]
        prefix.extend((pattern[start:match.start()], backslashes[:len(backslashes) // 2]))
        start = match.end()
        if len(backslashes) % 2 == 0:
            return "".join(prefix), pattern[start:]
        prefix.append("%")
    prefix.append(pattern[start:])
    return "".join(prefix), None


def _pattern_stem(word: str, pattern: tuple[str, str | None]) -> str | None:
    prefix, suffix = pattern
    if suffix is None:
        return "" if word == prefix else None
    if len(word) >= len(prefix) + len(suffix) and word.startswith(prefix) and word.endswith(suffix):
        return word[len(prefix):len(word) - len(suffix)]
    return None


def _patsubst(pattern: str, replacement: str, words: str) -> str:
    match = _percent_parts(pattern)
    prefix, suffix = _percent_parts(replacement) if match[1] is not None else (replacement, None)
    result = []
    for word in words.split():
        stem = _pattern_stem(word, match)
        if stem is None:
            result.append(word)
        else:
            result.append(prefix if suffix is None else prefix + stem + suffix)
    return " ".join(result)


def _filter(patterns: str, words: str, *, keep_matches: bool) -> str:
    parsed = [_percent_parts(pattern) for pattern in patterns.split()]
    return " ".join(
        word for word in words.split()
        if any(_pattern_stem(word, pattern) is not None for pattern in parsed) == keep_matches
    )


def _path_function(name: str, paths: str) -> str:
    result = []
    for path in paths.split():
        directory, slash, filename = path.rpartition("/")
        stem, dot, extension = filename.rpartition(".")
        match name:
            case "notdir":
                result.append(filename)
            case "dir":
                result.append(directory + slash or "./")
            case "basename":
                result.append(directory + slash + (stem if dot else filename))
            case "suffix":
                result.append(dot + extension if dot else "")
    return " ".join(result)


def _word_at(position: str, words: list[str]) -> str:
    position = position.strip().lstrip("0")
    if not re.fullmatch(r"[0-9]+", position) or len(position) > len(str(len(words))):
        return ""
    index = int(position) - 1
    return words[index] if index < len(words) else ""


def _expanded_function(name: str, arguments: list[str], files: Set[str]) -> str:
    first = arguments[0]
    match name:
        case "wildcard":
            return _wildcard(first, files)
        case "patsubst":
            return _patsubst(*arguments)
        case "subst":
            old, new, text = arguments
            return text.replace(old, new) if old else text + new
        case "addprefix":
            return " ".join(first + word for word in arguments[1].split())
        case "addsuffix":
            return " ".join(word + first for word in arguments[1].split())
        case "notdir" | "dir" | "basename" | "suffix":
            return _path_function(name, first)
        case "filter" | "filter-out":
            return _filter(*arguments, keep_matches=name == "filter")
        case "sort":
            return " ".join(sorted(set(first.split())))
        case "strip":
            return first
        case "word":
            return _word_at(first, arguments[1].split())
        case "words":
            return str(len(first.split()))
        case "firstword":
            return next(iter(first.split()), "")
        case "lastword":
            return next(reversed(first.split()), "")
        case "findstring":
            return first if first in arguments[1] else ""
    return ""


def _function_value(name: str, text: str, variables: dict[str, str], files: Set[str]) -> str:
    maximum = _FUNCTION_ARGUMENTS[name]
    arguments = _split_function_arguments(text, maximum)
    minimum = 2 if name == "if" else maximum
    if minimum is not None and len(arguments) < minimum:
        return ""

    if name == "foreach":
        binding = _expand(arguments[0], variables, files).strip()
        words = _expand(arguments[1], variables, files).split()
        return " ".join(_expand(arguments[2], variables | {binding: word}, files) for word in words)

    if name == "if":
        condition = _expand(arguments[0].strip(), variables, files)
        if condition:
            return _expand(arguments[1], variables, files)
        branch = arguments[2] if len(arguments) == 3 else ""
        return _expand(branch, variables, files)

    if name in {"or", "and"}:
        for argument in arguments:
            value = _expand(argument, variables, files)
            if bool(value) == (name == "or"):
                break
        return value

    expanded = [_expand(argument, variables, files) for argument in arguments]
    return _expanded_function(name, expanded, files)


def _expand(value: str, variables: dict[str, str], files: Set[str] = frozenset()) -> str:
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
        reference = value[match.end():end]
        function = _function_start(reference)
        if function:
            result = _function_value(function[1], reference[function.end():], variables, files)
            parts.append(" ".join(result.split()))
        else:
            parts.append(_reference_value(reference, variables))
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


def _condition(directive: str, arguments: str, variables: dict[str, str], files: Set[str]) -> bool:
    if directive in {"ifdef", "ifndef"}:
        name = _expand(arguments, variables, files).strip()
        defined = bool(variables.get(name))
        return defined == (directive == "ifdef")

    operands = _comparison_arguments(arguments)
    if operands is None:
        return False
    left, right = (_expand(operand, variables, files).strip() for operand in operands)
    return (left == right) == (directive == "ifeq")


def expand_make_variables(
    text: str, overrides: dict[str, str] | None = None, files: Set[str] | None = None,
) -> dict[str, str]:
    files = files if files is not None else frozenset()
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
                expanded = _expand(value, variables, files)
                if operator == "+=":
                    expanded = variables.get(name, "") + " " + expanded
                variables[name] = " ".join(expanded.split())
            continue

        conditional = _CONDITIONAL.fullmatch(line)
        if conditional:
            directive, arguments = conditional.groups()
            selected = active and _condition(directive, arguments or "", variables, files)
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
