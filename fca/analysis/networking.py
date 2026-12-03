from __future__ import annotations

import re

from fca.rules.gles_unsupported import _code_only

_NETWORK_CALL = re.compile(
    r"(?<![A-Za-z0-9_])"
    r"(?P<api>socket|connect|bind|listen|WSAStartup|SDLNet_Init|curl_easy_init)"
    r"(?![A-Za-z0-9_])\s*\("
)
_QUALIFIED_ACCESS = re.compile(
    r"(?:[A-Za-z_][A-Za-z0-9_]*::|\.|->)\s*$"
)


def detect_networking(source: str) -> dict:
    code = _code_only(source)
    apis = sorted({
        match.group("api")
        for match in _NETWORK_CALL.finditer(code)
        if _QUALIFIED_ACCESS.search(code, 0, match.start()) is None
    })
    return {
        "apis": apis,
        "needs_internet": bool(apis),
    }
