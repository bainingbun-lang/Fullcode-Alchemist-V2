from __future__ import annotations

import re

_LITERAL = re.compile(r"'''[\s\S]*?'''|\"\"\"[\s\S]*?\"\"\"|'(?:\\.|[^'\\\n])*'|\"(?:\\.|[^\"\\\n])*\"|#[^\n]*")
_IMPORT = re.compile(r"^[ \t]*import[ \t]+([^\n;]+)", re.MULTILINE)
_FROM_IMPORT = re.compile(r"^[ \t]*from[ \t]+pygame(\.[\w.]+)?[ \t]+import[ \t]+([^\n;]+)", re.MULTILINE)
_EVENT_NAMES = (
    "QUIT", "KEYDOWN", "KEYUP", "MOUSEMOTION", "MOUSEBUTTONDOWN", "MOUSEBUTTONUP", "MOUSEWHEEL",
    "JOYAXISMOTION", "JOYBUTTONDOWN", "JOYBUTTONUP", "JOYHATMOTION", "FINGERDOWN", "FINGERUP",
    "FINGERMOTION", "VIDEORESIZE", "ACTIVEEVENT", "USEREVENT", "TEXTINPUT",
)
_BARE_EVENT = re.compile(r"(?<![\w.])(" + "|".join(_EVENT_NAMES) + r")\b")


def _blank(match: re.Match) -> str:
    return "".join(char if char == "\n" else " " for char in match.group())


def _aliases(code: str) -> set[str]:
    names: set[str] = set()
    for match in _IMPORT.finditer(code):
        for item in match.group(1).split(","):
            parts = item.split()
            if parts and parts[0] == "pygame":
                names.add(parts[2] if len(parts) == 3 and parts[1] == "as" else "pygame")
    return names


def _prefix(names: set[str]) -> str:
    return "(?<![\\w.])(?:" + "|".join(re.escape(name) for name in sorted(names)) + ")"


def detect_pygame(source: str) -> dict:
    code = _LITERAL.sub(_blank, source)
    names = _aliases(code)
    imports = list(_FROM_IMPORT.finditer(code))
    result = {"uses_pygame": bool(names or imports), "display_size": None, "events": [], "uses_mixer": False}
    if not result["uses_pygame"]:
        return result

    events = set()
    if names:
        prefix = _prefix(names)
        size = re.search(prefix + r"\.display\.set_mode\s*\(\s*[(\[]\s*(\d+)\s*,\s*(\d+)\s*[)\]]", code)
        if size:
            result["display_size"] = (int(size.group(1)), int(size.group(2)))
        events.update(re.findall(prefix + r"\.(" + "|".join(_EVENT_NAMES) + r")\b", code))
        result["uses_mixer"] = re.search(prefix + r"\.mixer\b", code) is not None
    for imported in imports:
        module, items = imported.group(1), imported.group(2)
        if module == ".locals" and (items.strip().startswith("*") or _BARE_EVENT.search(items)):
            events.update(_BARE_EVENT.findall(code))
        if module is None and re.search(r"\bmixer\b", items):
            result["uses_mixer"] = True
        if module is not None and module.startswith(".mixer"):
            result["uses_mixer"] = True
    result["events"] = sorted(f"pygame.{name}" for name in events)
    return result
