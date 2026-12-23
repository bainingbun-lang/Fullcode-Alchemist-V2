from __future__ import annotations

import re
import shlex
from collections.abc import Set
from itertools import chain

from fca.analysis.make_objects import _SOURCE_EXTENSIONS
from fca.analysis.make_variables import (
    _CONTINUATION,
    _delimiter_end,
    _expand,
    _without_comment,
    _condition,
    _percent_parts,
    _pattern_stem,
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


def _rule_header(
    line: str, variables: dict[str, str], files: Set[str],
) -> tuple[str, list[str], bool, list[str] | None] | None:
    tokens = _rule_tokens(line)
    separator = next(tokens, None)
    if separator is None or separator[0] not in {":", "::"}:
        return None

    targets = _expand(line[:separator.start()], variables, files).split()
    if not targets:
        return None
    remainder = next(tokens, None)
    static_targets = None
    if remainder is not None and remainder[0] == ":":
        patterns = _expand(line[separator.end():remainder.start()], variables, files).split()
        if len(patterns) != 1 or "%" not in patterns[0]:
            return None
        name = patterns[0]
        static_targets = targets
        dependency_start = remainder.end()
        end_token = next(tokens, None)
        pattern = True
    else:
        if len(targets) != 1:
            return None
        name = targets[0]
        pattern = "%" in name
        if not pattern and name.endswith(_NON_PROGRAM_SUFFIXES):
            return None
        dependency_start = separator.end()
        end_token = remainder

    if end_token is not None and end_token[0] != ";":
        return None
    dependency_end = end_token.start() if end_token is not None else len(line)
    words = _expand(line[dependency_start:dependency_end], variables, files).replace("|", " ").split()
    inputs = list(dict.fromkeys(
        word for word in words if word.endswith(".o") or pattern and word.endswith(_SOURCE_EXTENSIONS)
    ))
    if pattern and inputs:
        return name, inputs, True, static_targets
    if inputs:
        return name, inputs, False, None
    return None


def _pattern_matches(word: str, pattern: str) -> str | None:
    return _pattern_stem(word, _percent_parts(pattern))


def _pattern_programs(
    target_pattern: str, prerequisites: list[str], files: Set[str], target_names: list[str] | None = None,
) -> dict[str, list[str]]:
    programs: dict[str, list[str]] = {}
    object_prerequisites = [word for word in prerequisites if word.endswith(".o")]
    for prerequisite in prerequisites:
        if "%" in prerequisite:
            candidates = (
                (path, _pattern_matches(path, prerequisite)) for path in sorted(files)
                if prerequisite.startswith("../") or not path.startswith("../")
            )
        else:
            candidates = ((path, path.rsplit(".", 1)[0]) for path in sorted(files) if path == prerequisite)
        for source, stem in candidates:
            if stem is None or not source.endswith(_SOURCE_EXTENSIONS):
                continue
            target = target_pattern.replace("%", stem, 1)
            if target.endswith(_NON_PROGRAM_SUFFIXES):
                continue
            if target_names is None or target in target_names:
                programs.setdefault(target, []).extend([source, *object_prerequisites])
    return {name: list(dict.fromkeys(sources)) for name, sources in programs.items()}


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
    overrides = dict(overrides or {})
    overrides.setdefault("UNAME_S", "Linux")
    variables = expand_make_variables(text, overrides, files)
    programs = {}
    header = None
    recipe: list[tuple[str, bool]] = []
    header_active = True
    conditional_stack = []
    active = True

    def finish_rule() -> None:
        if header is None:
            return
        name, inputs, pattern, target_names = header
        if pattern and not header_active:
            return
        recipe_lines = [line for line, selected in recipe if selected or not pattern]
        if pattern:
            for program_name, sources in sorted(
                _pattern_programs(name, inputs, files, target_names).items()
            ):
                if program_name not in programs and _links_program(program_name, recipe_lines):
                    programs[program_name] = {"name": program_name, "objects": sources}
        elif name not in programs and _links_program(name, recipe_lines):
            programs[name] = {"name": name, "objects": inputs}

    lines = _CONTINUATION.sub(r"\1 ", text).splitlines()
    for raw in chain(lines, (None,)):
        line = _without_comment(raw).strip() if raw is not None else ""
        if raw is not None and raw.startswith("\t"):
            if header is not None:
                expanded = _expand(line.replace("$$", "\0"), variables, files)
                recipe.append((expanded.replace("\0", "$$"), active))
            continue
        if raw is not None and _CONDITIONAL.fullmatch(line):
            if line == "else" or line.startswith("else "):
                if conditional_stack:
                    parent, selected = conditional_stack[-1]
                    branch = re.fullmatch(r"else\s+(ifeq|ifneq|ifdef|ifndef)\s+(.+)", line)
                    if branch:
                        branch_selected = _condition(branch[1], branch[2], variables, files)
                        active = parent and not selected and branch_selected
                        conditional_stack[-1] = (parent, selected or branch_selected)
                    else:
                        active = parent and not selected
            elif line == "endif":
                if conditional_stack:
                    active, _ = conditional_stack.pop()
            else:
                branch = re.fullmatch(r"(ifeq|ifneq|ifdef|ifndef)\s+(.+)", line)
                selected = active and branch is not None and _condition(branch[1], branch[2], variables, files)
                conditional_stack.append((active, selected))
                active = selected
            continue
        if raw is not None and not line:
            continue
        finish_rule()
        header = None
        recipe.clear()
        if raw is None or raw.startswith("\t"):
            continue
        header = _rule_header(line, variables, files)
        header_active = active

    return list(programs.values())
