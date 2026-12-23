from __future__ import annotations

import re

_TOKEN = re.compile(r"""'(?:\\.|[^'\\\n])*'|"(?:\\.|[^"\\\n])*"|//[^\n]*|/\*[\s\S]*?\*/""")
_PLUGIN = re.compile(r"""(?<![\w.])id\s*\(?\s*["']([^"'\s]+)["']|(?<![\w.])apply\s+plugin\s*:\s*["']([^"'\s]+)["']""")
_DEPENDENCY = re.compile(r"""(?<![\w.])(?:implementation|api|compileOnly)\s*\(?\s*["']([^"'\s]+)["']""")
_SOURCE_VERSION = re.compile(
    r"""(?<![\w.])sourceCompatibility\b\s*=?\s*(?:JavaVersion\.VERSION_([0-9_]+)|["']?([0-9]+(?:\.[0-9]+)?)["']?)"""
)
_ENUM_VERSION = re.compile(r"\bJavaVersion\.VERSION_([0-9_]+)\b")
_INCLUDE = re.compile(r"\binclude\b")
_MODULE = re.compile(r"['\"](:?[^'\"]+)['\"]")
_APPLICATION_ID = re.compile(r"\bapplicationId\s*(?:=\s*)?['\"]([^'\"]+)['\"]")
_ANDROID_PLUGIN = re.compile(r"\bid\s*\(?\s*['\"]com\.android\.application['\"]\)?(?:\s+version\s+['\"][^'\"]+['\"])?(?:\s+apply\s+(false|true))?")


def _without_comments(text: str) -> str:
    return _TOKEN.sub(lambda match: match.group() if match.group()[0] in "'\"" else " ", text)


def _unique(items) -> list[str]:
    return list(dict.fromkeys(items))


def _java_version(code: str) -> str | None:
    declared = _SOURCE_VERSION.search(code)
    if declared:
        return (declared.group(1) or declared.group(2)).replace("_", ".")
    named = _ENUM_VERSION.search(code)
    return named.group(1).replace("_", ".") if named else None


def parse_gradle(text: str) -> dict:
    code = _without_comments(text)
    return {
        "plugins": _unique(first or second for first, second in _PLUGIN.findall(code)),
        "dependencies": _unique(name for name in _DEPENDENCY.findall(code) if ":" in name),
        "java_version": _java_version(code),
    }


def parse_gradle_settings(text: str) -> list[str]:
    code = _without_comments(text)
    modules = []
    for match in _INCLUDE.finditer(code):
        tail = code[match.end():]
        if tail.lstrip().startswith("("):
            opening = tail.index("(")
            closing = tail.find(")", opening + 1)
            content = tail[opening + 1:closing if closing >= 0 else len(tail)]
        else:
            lines = tail.splitlines()
            selected = []
            for index, line in enumerate(lines):
                if index and line.strip() and not line.lstrip().startswith(("'", '"', ",")):
                    break
                selected.append(line)
            content = "\n".join(selected)
        modules.extend(_MODULE.findall(content))
    safe_modules = []
    for module in modules:
        segments = module.lstrip(":").split(":")
        if not segments or any(not re.fullmatch(r"[A-Za-z0-9_.-]+", part) or part in (".", "..") for part in segments):
            continue
        safe_modules.append(":" + ":".join(segments))
    return _unique(safe_modules)


def gradle_module(text: str) -> dict:
    parsed = parse_gradle(text)
    code = _without_comments(text)
    android_match = _ANDROID_PLUGIN.search(code)
    android_application = (
        "com.android.application" in parsed["plugins"] and android_match is None
    ) or (android_match is not None and android_match.group(1) != "false")
    identifier = _APPLICATION_ID.search(code)
    return {
        "plugins": parsed["plugins"],
        "dependencies": parsed["dependencies"],
        "android_application": android_application,
        "application_id": identifier.group(1) if identifier else None,
    }
