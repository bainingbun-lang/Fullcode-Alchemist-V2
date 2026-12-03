from __future__ import annotations

import re

_IGNORED = re.compile(
    r"//[^\n]*|/\*[\s\S]*?\*/|\"\"\"[\s\S]*?\"\"\"|\"(?:\\.|[^\"\\\n])*\"|'(?:\\.|[^'\\\n])*'"
)
_SWING_IMPORT = re.compile(r"^[ \t]*import[ \t]+(?:static[ \t]+)?javax\.swing\b", re.MULTILINE)
_AWT_IMPORT = re.compile(r"^[ \t]*import[ \t]+(?:static[ \t]+)?java\.awt\b", re.MULTILINE)
_SWING_CLASSES = (
    "JFrame", "JPanel", "JButton", "JLabel", "JTextField", "JTextArea", "JDialog", "JMenuBar",
    "JScrollPane", "JComponent", "JApplet", "JWindow",
)
_AWT_CLASSES = ("Canvas", "Frame", "Panel", "Applet", "Graphics", "Graphics2D")
_CLASS_NAMES = _SWING_CLASSES + _AWT_CLASSES
_CLASS_USE = re.compile(r"(?<![\w.])(" + "|".join(_CLASS_NAMES) + r")\b")
_STRUCTURE = re.compile(
    r"(?<![\w.])(?:class|interface|enum|record)[ \t\r\n]+([A-Za-z_]\w*)|(\{)|(\})|"
    r"(?<![\w.])public\s+static\s+void\s+main\s*\(\s*(?:final\s+)?String\s*(?:\[\s*\]\s*\w+|\w+\s*\[\s*\]|\.\.\.\s*\w+)\s*\)"
)


def _blank(match: re.Match) -> str:
    return "".join(char if char == "\n" else " " for char in match.group())


def _main_class(code: str) -> str | None:
    stack: list[str | None] = []
    pending = None
    for token in _STRUCTURE.finditer(code):
        if token.group(1):
            pending = token.group(1)
        elif token.group(2):
            stack.append(pending)
            pending = None
        elif token.group(3):
            if stack:
                stack.pop()
        else:
            return next((name for name in reversed(stack) if name), None)
    return None


def detect_swing(source: str) -> dict:
    code = _IGNORED.sub(_blank, source)
    classes = sorted(set(_CLASS_USE.findall(code)))
    swing = _SWING_IMPORT.search(code) is not None or any(name in _SWING_CLASSES for name in classes)
    awt = _AWT_IMPORT.search(code) is not None or any(name in _AWT_CLASSES for name in classes)
    toolkit = "ambos" if swing and awt else "swing" if swing else "awt" if awt else "ninguno"
    return {"toolkit": toolkit, "classes": classes, "main_class": _main_class(code)}
