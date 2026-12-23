from __future__ import annotations

import os
import re
import shlex
import tempfile
from pathlib import Path

_PLUGIN_AGP = re.compile(r"\bid\s*(?:\(\s*)?['\"]com\.android\.(?:application|library)['\"]\s*\)?\s+version\s+['\"](8\.\d+(?:\.\d+)?)")
_CLASSPATH_AGP = re.compile(r"\bclasspath\s*(?:\(\s*)?['\"]com\.android\.tools\.build:gradle:(['\"]?)(8\.\d+(?:\.\d+)?)")


def _scripts(workspace: Path, module_paths: list[str]) -> list[Path]:
    directories = {workspace, *(workspace / module for module in module_paths)}
    paths = set()
    for directory in directories:
        if directory.is_dir():
            paths.update(directory.glob("*.gradle"))
            paths.update(directory.glob("*.gradle.kts"))
    return sorted(paths)


def _code(text: str) -> str:
    strings_and_comments = re.compile(r"'''(?:\\.|[^'\\])*'''|\"\"\"(?:\\.|[^\"\\])*\"\"\"|'(?:\\.|[^'\\])*'|\"(?:\\.|[^\"\\])*\"|//[^\n]*|/\*[\s\S]*?\*/")
    return strings_and_comments.sub(lambda match: re.sub(r"[^\n]", " ", match.group(0)), text)


def _has_android_plugin(text: str) -> bool:
    code = re.sub(r"//[^\n]*|/\*[\s\S]*?\*/", " ", text)
    return bool(re.search(r"\bid\s*(?:\(\s*)?['\"]com\.android\.(?:application|library)['\"]", code)
                or re.search(r"\bapply\s+plugin\s*:\s*['\"]com\.android\.(?:application|library)['\"]", code))


def _has_agp8(scripts: list[Path]) -> bool:
    for path in scripts:
        text = path.read_text(encoding="utf-8")
        code = re.sub(r"//[^\n]*|/\*[\s\S]*?\*/", " ", text)
        if _PLUGIN_AGP.search(code) or _CLASSPATH_AGP.search(code):
            return True
    return False


def _replace_matches(text: str, pattern: re.Pattern, replacement) -> str:
    matches = list(pattern.finditer(_code(text)))
    for match in reversed(matches):
        value = replacement(match)
        if value is not None:
            text = text[:match.start()] + value + text[match.end():]
    return text


def _replace_sdk(text: str) -> str:
    code = _code(text)
    spans = []
    sdk = re.compile(r"(?m)(^|[;{}\n])(\s*)(minSdkVersion|minSdk)\s*(?:=\s*)?(\d+)(?=\s*(?:[;\n}]|$))")
    for android_start, android_end in _named_blocks(code, "android", 0, len(code)):
        config = code[android_start:android_end]
        spans.extend((android_start + match.start(4), android_start + match.end(4))
                     for match in sdk.finditer(config) if int(match[4]) < 26)
    for start, end in reversed(spans):
        text = text[:start] + "26" + text[end:]
    return text


def _brace_end(code: str, opening: int) -> int | None:
    depth = 1
    for index in range(opening + 1, len(code)):
        if code[index] == "{":
            depth += 1
        elif code[index] == "}":
            depth -= 1
            if depth == 0:
                return index
    return None


def _named_blocks(code: str, name: str, start: int, end: int):
    for match in re.finditer(r"\b" + re.escape(name) + r"\s*\{", code[start:end]):
        opening = start + match.end() - 1
        closing = _brace_end(code[:end], opening)
        if closing is not None:
            yield opening + 1, closing


def _disable_minify(text: str) -> str:
    code = _code(text)
    spans = []
    for android_start, android_end in _named_blocks(code, "android", 0, len(code)):
        spans.extend(_named_blocks(code, "buildTypes", android_start, android_end))
    for start, end in reversed(spans):
        block = text[start:end]
        for key in ("minifyEnabled", "isMinifyEnabled", "shrinkResources", "isShrinkResources"):
            pattern = re.compile(r"\b(" + key + r"\s*(?:=\s*)?)true\b")
            block = _replace_matches(block, pattern, lambda m: m[1] + "false")
        text = text[:start] + block + text[end:]
    return text


def _safe_write(path: Path, content: str, root: Path) -> None:
    current = path
    while current != root.parent:
        if current.is_symlink():
            raise ValueError(f"Se rechaza editar a través de enlace simbólico: {current}")
        if current == root:
            break
        current = current.parent
    if path.stat().st_nlink > 1:
        raise ValueError(f"Se rechaza editar archivo con hard links: {path}")
    mode = path.stat().st_mode
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        stream.write(content)
    os.chmod(temporary, mode)
    os.replace(temporary, path)


def _java_properties(text: str):
    lines = text.splitlines(keepends=True)
    entries = []
    index = 0
    while index < len(lines):
        first = index
        logical = lines[index].rstrip("\r\n")
        index += 1
        while (len(logical) - len(logical.rstrip("\\"))) % 2 and index < len(lines):
            logical = logical[:-1] + lines[index].lstrip().rstrip("\r\n")
            index += 1
        stripped = logical.lstrip()
        if not stripped or stripped.startswith(("#", "!")):
            continue
        match = re.match(r"([^:= \t\f]+)\s*(?:[=:]\s*|\s+)(.*)$", stripped)
        if match:
            entries.append((match[1], match[2].strip(), first, index))
    return lines, entries


def gradle_access_args(text: str) -> list[str]:
    _, entries = _java_properties(text)
    effective = {}
    for key, value, _, _ in entries:
        if key in ("org.gradle.jvmargs", "fca.gradle.jvmAccessArgs"):
            effective[key] = value
    result = []
    for key in ("org.gradle.jvmargs", "fca.gradle.jvmAccessArgs"):
        try:
            tokens = shlex.split(effective.get(key, ""))
        except ValueError as error:
            raise ValueError(f"No se pudo leer gradle.properties: {error}") from error
        index = 0
        while index < len(tokens):
            token = tokens[index]
            if token in ("--add-opens", "--add-exports") and index + 1 < len(tokens):
                token = token + "=" + tokens[index + 1]
                index += 1
            if token.startswith(("--add-opens=", "--add-exports=")):
                value = token.partition("=")[2]
                if "/" in value and "=" in value and token not in result:
                    result.append(token)
            index += 1
    return result


def rewrite_jvm_properties(text: str, client_arguments: list[str], access_arguments: list[str]) -> str:
    lines, entries = _java_properties(text)
    jvm = [entry for entry in entries if entry[0] == "org.gradle.jvmargs"]
    access = [entry for entry in entries if entry[0] == "fca.gradle.jvmAccessArgs"]
    if not jvm and not access:
        return text
    if len(jvm) == 1:
        try:
            if shlex.split(jvm[0][1]) == client_arguments:
                return text
        except ValueError as error:
            raise ValueError(f"No se pudo leer gradle.properties: {error}") from error
    skip = {line for key, _, first, end in entries if key in ("org.gradle.jvmargs", "fca.gradle.jvmAccessArgs")
            for line in range(first, end)}
    insertion = (jvm or access)[0][2]
    property_line = "fca.gradle.jvmAccessArgs=" + " ".join(access_arguments) + "\n" if access_arguments else None
    output = []
    for index, line in enumerate(lines):
        if index == insertion and property_line:
            output.append(property_line)
        if index not in skip:
            output.append(line)
    return "".join(output)


def normalize_jvmargs(workspace: Path, client_arguments: list[str], access_arguments: list[str]) -> None:
    path = Path(workspace) / "gradle.properties"
    if not path.is_file():
        return
    updated = rewrite_jvm_properties(path.read_text(encoding="latin-1"), client_arguments, access_arguments)
    if updated == path.read_text(encoding="latin-1"):
        return
    if path.is_symlink():
        raise ValueError(f"Se rechaza editar archivo enlazado: {path}")
    _safe_write(path, updated, Path(workspace).resolve())


def rewrite_wrapper_properties(text: str) -> str:
    _, entries = _java_properties(text)
    urls = [entry for entry in entries if entry[0] == "distributionUrl"]
    if not urls:
        return text
    version = re.search(r"gradle-(\d+)\.", urls[-1][1])
    if not version or int(version[1]) < 9:
        return text
    updated = re.sub(r"(?m)^distributionUrl=.*$",
                     "distributionUrl=https\\://services.gradle.org/distributions/gradle-8.13-bin.zip", text)
    checksum = "distributionSha256Sum=20f1b1176237254a6fc204d8434196fa11a4cfb387567519c61556e8710aed78"
    updated = re.sub(r"(?m)^distributionSha256Sum=.*$", checksum, updated)
    if not re.search(r"(?m)^distributionSha256Sum=", updated):
        updated += ("" if updated.endswith("\n") else "\n") + checksum + "\n"
    return updated


def adjust_gradle_workspace(workspace: Path, *, module_paths: list[str], wrapper_selected: bool,
                            min_sdk_fix: bool = True, no_minify: bool = False) -> None:
    original = Path(workspace).absolute()
    if original.is_symlink():
        raise ValueError(f"Se rechaza editar directorio enlazado: {original}")
    current = original
    while current != current.parent:
        if current.is_symlink():
            raise ValueError(f"Se rechaza editar a través de enlace simbólico: {current}")
        current = current.parent
    root = original.resolve()
    scripts = _scripts(root, module_paths)
    properties = root / "gradle/wrapper/gradle-wrapper.properties"
    if wrapper_selected and properties.is_file() and _has_agp8(scripts):
        content = properties.read_text(encoding="utf-8")
        updated = rewrite_wrapper_properties(content)
        if updated != content:
            if properties.is_symlink():
                raise ValueError(f"Se rechaza editar archivo enlazado: {properties}")
            _safe_write(properties, updated, root)
    for path in scripts:
        content = path.read_text(encoding="utf-8")
        updated = content
        if min_sdk_fix and _has_android_plugin(content):
            updated = _replace_sdk(updated)
        if no_minify:
            updated = _disable_minify(updated)
        if updated != content:
            _safe_write(path, updated, root)
