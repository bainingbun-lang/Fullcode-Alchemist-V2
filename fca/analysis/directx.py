from __future__ import annotations

import re

_COMMENT = re.compile(r"//[^\n]*|/\*[\s\S]*?\*/")
_STRING = re.compile(r"\"(?:\\.|[^\"\\\n])*\"|'(?:\\.|[^'\\\n])*'")
_INCLUDE = re.compile(r"^[ \t]*#[ \t]*include[ \t]*[<\"]([^>\"\n]+)[>\"]", re.MULTILINE)
_HEADER_VERSIONS = {
    "d3d9.h": 9,
    "d3d11.h": 11,
    "d3d12.h": 12,
    "dxgi.h": None,
    "d3dcompiler.h": None,
}
_API_VERSIONS = {
    "D3D11CreateDevice": 11,
    "Direct3DCreate9": 9,
    "D3D12CreateDevice": 12,
    "CreateDXGIFactory": None,
}
_API = re.compile(r"(?<![\w.>])(" + "|".join(_API_VERSIONS) + r")\b")


def _blank(match: re.Match) -> str:
    return "".join(char if char == "\n" else " " for char in match.group())


def detect_directx(source: str) -> dict:
    code = _COMMENT.sub(_blank, source)
    headers = {
        name
        for path in _INCLUDE.findall(code)
        for name in [re.split(r"[\\/]", path.strip())[-1].lower()]
        if name in _HEADER_VERSIONS
    }
    apis = set(_API.findall(_STRING.sub(_blank, code)))
    versions = [_HEADER_VERSIONS[name] for name in headers] + [_API_VERSIONS[name] for name in apis]
    known = [version for version in versions if version is not None]
    return {"version": max(known) if known else None, "headers": sorted(headers), "apis": sorted(apis)}
