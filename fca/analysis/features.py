from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import PurePosixPath

from fca.analysis.audio import detect_audio
from fca.analysis.capture import detect_capture
from fca.analysis.csproj import parse_csproj
from fca.analysis.directx import detect_directx
from fca.analysis.gamepad_input import detect_gamepad_input
from fca.analysis.gradle import parse_gradle
from fca.analysis.inline_asm import detect_inline_asm
from fca.analysis.lifecycle import detect_lifecycle
from fca.analysis.makefile import parse_makefile
from fca.analysis.memory_hints import detect_memory_hints
from fca.analysis.meson import parse_meson
from fca.analysis.mouse_input import detect_mouse_input
from fca.analysis.networking import detect_networking
from fca.analysis.paths import find_hardcoded_paths
from fca.analysis.pygame_detect import detect_pygame
from fca.analysis.registry import detect_registry
from fca.analysis.sensors import detect_sensors
from fca.analysis.swing import detect_swing
from fca.analysis.threads import detect_threads
from fca.analysis.timers import detect_timers
from fca.analysis.vcxproj import parse_vcxproj
from fca.analysis.win32 import detect_win32
from fca.analysis.window_config import detect_window_config
from fca.analysis.windows_input import detect_windows_input

_C_SUFFIXES = {".c", ".h", ".cc", ".cpp", ".cxx", ".hh", ".hpp", ".hxx"}
_C_DETECTORS = (
    ("audio", detect_audio),
    ("capture", detect_capture),
    ("directx", detect_directx),
    ("gamepad_input", detect_gamepad_input),
    ("hardcoded_paths", find_hardcoded_paths),
    ("inline_asm", detect_inline_asm),
    ("lifecycle", detect_lifecycle),
    ("memory_hints", detect_memory_hints),
    ("mouse_input", detect_mouse_input),
    ("networking", detect_networking),
    ("registry", detect_registry),
    ("sensors", detect_sensors),
    ("threads", detect_threads),
    ("timers", detect_timers),
    ("win32", detect_win32),
    ("window_config", detect_window_config),
    ("windows_input", detect_windows_input),
)
_BY_NAME = {
    "makefile": (("makefile", parse_makefile),),
    "gnumakefile": (("makefile", parse_makefile),),
    "build.gradle": (("gradle", parse_gradle),),
    "build.gradle.kts": (("gradle", parse_gradle),),
    "meson.build": (("meson", parse_meson),),
}
_BY_SUFFIX = {
    ".py": (("pygame", detect_pygame),),
    ".java": (("swing", detect_swing),),
    ".csproj": (("csproj", parse_csproj),),
    ".vcxproj": (("vcxproj", parse_vcxproj),),
}


def _empty_result(detector):
    try:
        return detector("")
    except ET.ParseError:
        return detector("<Other/>")


_EMPTY = {detector: _empty_result(detector) for group in (_C_DETECTORS, *_BY_NAME.values(), *_BY_SUFFIX.values()) for _, detector in group}


def _detectors(path: str):
    pure = PurePosixPath(path)
    if pure.suffix.lower() in _C_SUFFIXES:
        return _C_DETECTORS
    return _BY_NAME.get(pure.name.lower()) or _BY_SUFFIX.get(pure.suffix.lower(), ())


def collect_features(files) -> dict:
    found: dict[str, dict] = {}
    for path, text in files:
        for feature, detector in _detectors(path):
            try:
                result = detector(text)
            except ET.ParseError:
                continue
            if result != _EMPTY[detector]:
                found.setdefault(feature, {})[path] = result
    return {feature: dict(sorted(by_path.items())) for feature, by_path in sorted(found.items())}
