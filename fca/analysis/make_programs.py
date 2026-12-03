from __future__ import annotations

import re
import shlex
from collections.abc import Set
from itertools import chain

from fca.analysis.make_variables import (
    _CONTINUATION,
    _delimiter_end,
    _expand,
    _without_comment,
    expand_make_variables,
)

_RULE_TOKEN = re.compile(r"\\.|\$\$|\$[({]|::=|:=|::|[:=;]")
_CONDITIONAL = re.compile(r"(?:(?:else\s+)?(?:ifeq|ifneq|ifdef|ifndef)\s+.+|else|endif)")
_NON_PROGRAM_SUFFIXES = (".o", ".a", ".so", ".d")


def _rule_tokens(line: str):
    index = 0
    while match := _RULE_TOKEN.search(line, index):
        index = match.end()
        token = match[0]
        if token in {"$(", "${"}:
            end = _delimiter_end(line, index - 1)
            if end is None:
                return
            index = end + 1
        elif not token.startswith(("\\", "$")):
            yield match


def _rule_header(line: str, variables: dict[str, str], files: Set[str]) -> tuple[str, list[str]] | None:
    tokens = _rule_tokens(line)
    separator = next(tokens, None)
    if separator is None or separator[0] not in {":", "::"}:
        return None

    targets = _expand(line[:separator.start()], variables, files).split()
    if len(targets) != 1:
        return None
    name = targets[0]
    if "%" in name or name.endswith(_NON_PROGRAM_SUFFIXES):
        return None

    remainder = next(tokens, None)
    if remainder is not None and remainder[0] != ";":
        return None
    end = remainder.start() if remainder is not None else len(line)
    words = _expand(line[separator.end():end], variables, files).replace("|", " ").split()
    objects = list(dict.fromkeys(word for word in words if word.endswith(".o")))
    if objects:
        return name, objects
    return None


def _links_program(name: str, recipe: list[str]) -> bool:
    has_output = False
    for line in recipe:
        lexer = shlex.shlex(line, posix=True, punctuation_chars=True)
        lexer.whitespace_split = True
        lexer.commenters = ""
        try:
            words = list(lexer)
        except ValueError:
            return False
        if "-c" in words:
            return False
        if any(
            option == "-o" and output in {"$@", name}
            for option, output in zip(words, words[1:])
        ):
            has_output = True
    return has_output


def find_make_programs(
    text: str, overrides: dict[str, str] | None = None, files: Set[str] | None = None,
) -> list[dict]:
    files = files if files is not None else frozenset()
    variables = expand_make_variables(text, overrides, files)
    programs = {}
    header = None
    recipe: list[str] = []

    lines = _CONTINUATION.sub(r"\1 ", text).splitlines()
    for raw in chain(lines, (None,)):
        line = _without_comment(raw).strip() if raw is not None else ""
        if raw is not None:
            if raw.startswith("\t"):
                if header is not None:
                    expanded = _expand(line.replace("$$", "\0"), variables, files)
                    recipe.append(expanded.replace("\0", "$$"))
                continue
            if not line or _CONDITIONAL.fullmatch(line):
                continue
        if header is not None:
            name, objects = header
            if name not in programs and _links_program(name, recipe):
                programs[name] = {"name": name, "objects": objects}
        header = _rule_header(line, variables, files)
        recipe.clear()

    return list(programs.values())
