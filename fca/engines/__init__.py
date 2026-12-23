from __future__ import annotations

import os
from pathlib import Path

from fca.engines import pygame, renpy, rpgmaker

DETECTORS = (rpgmaker.detect, renpy.detect, pygame.detect)


def detect_engine(source: Path) -> dict | None:
    for detect in DETECTORS:
        found = detect(Path(source))
        if found:
            return found
    return None


def find_android_jar() -> Path | None:
    candidates = [Path(os.environ["ANDROID_JAR"])] if os.environ.get("ANDROID_JAR") else []
    sdk = Path(os.environ.get("ANDROID_HOME", Path.home() / "Android" / "Sdk"))
    candidates += sorted(sdk.glob("platforms/android-*/android.jar"), reverse=True)
    return next((path for path in candidates if path.is_file()), None)
