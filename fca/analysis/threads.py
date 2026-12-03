from __future__ import annotations

import re

from fca.rules.gles_unsupported import _code_only

_THREAD_API = re.compile(
    r"(?<![A-Za-z0-9_])"
    r"(?:pthread_create|std::thread|SDL_CreateThread|CreateThread|std::async)"
    r"(?![A-Za-z0-9_])"
)
_SYNC_API = re.compile(
    r"(?<![A-Za-z0-9_])"
    r"(?:std::mutex|pthread_mutex_lock|SDL_LockMutex|CRITICAL_SECTION|std::atomic)"
    r"(?![A-Za-z0-9_])"
)


def detect_threads(source: str) -> dict:
    code = _code_only(source)
    return {
        "apis": sorted(set(_THREAD_API.findall(code))),
        "sync": sorted(set(_SYNC_API.findall(code))),
    }
