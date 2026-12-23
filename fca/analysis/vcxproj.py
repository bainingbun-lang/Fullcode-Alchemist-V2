from __future__ import annotations

from pathlib import PureWindowsPath
import xml.etree.ElementTree as ET

_MSBUILD_NAMESPACE = "http://schemas.microsoft.com/developer/msbuild/2003"
_CHARACTER_SET_DEFINES = {"Unicode": ("UNICODE", "_UNICODE"), "MultiByte": ("_MBCS",)}
_PROJECT_TAGS = {"Project", f"{{{_MSBUILD_NAMESPACE}}}Project"}
_WINDOWS_SYSTEM_LIBRARIES = {
    "advapi32.lib",
    "avrt.lib",
    "bcrypt.lib",
    "cabinet.lib",
    "cfgmgr32.lib",
    "comctl32.lib",
    "comdlg32.lib",
    "crypt32.lib",
    "d2d1.lib",
    "d3d11.lib",
    "d3d12.lib",
    "d3d9.lib",
    "dbghelp.lib",
    "dinput8.lib",
    "dnsapi.lib",
    "dsound.lib",
    "dwmapi.lib",
    "dxgi.lib",
    "dxguid.lib",
    "gdi32.lib",
    "gdiplus.lib",
    "glu32.lib",
    "hid.lib",
    "imm32.lib",
    "iphlpapi.lib",
    "kernel32.lib",
    "ksuser.lib",
    "mf.lib",
    "mfplat.lib",
    "mfreadwrite.lib",
    "mfuuid.lib",
    "msimg32.lib",
    "mswsock.lib",
    "ncrypt.lib",
    "netapi32.lib",
    "normaliz.lib",
    "odbc32.lib",
    "odbccp32.lib",
    "ole32.lib",
    "oleacc.lib",
    "oleaut32.lib",
    "opengl32.lib",
    "pdh.lib",
    "powrprof.lib",
    "psapi.lib",
    "rpcrt4.lib",
    "secur32.lib",
    "setupapi.lib",
    "shell32.lib",
    "shlwapi.lib",
    "user32.lib",
    "userenv.lib",
    "usp10.lib",
    "uuid.lib",
    "uxtheme.lib",
    "version.lib",
    "wbemuuid.lib",
    "winhttp.lib",
    "wininet.lib",
    "winmm.lib",
    "winspool.lib",
    "wintrust.lib",
    "wldap32.lib",
    "ws2_32.lib",
    "wsock32.lib",
    "wtsapi32.lib",
    "xinput.lib",
    "xinput1_3.lib",
    "xinput1_4.lib",
    "xinput9_1_0.lib",
}


def _elements(root: ET.Element, name: str) -> list[ET.Element]:
    accepted_tags = {name, f"{{{_MSBUILD_NAMESPACE}}}{name}"}
    return [element for element in root.iter() if element.tag in accepted_tags]


def _include_values(root: ET.Element, name: str) -> set[str]:
    values = set()
    for element in _elements(root, name):
        include = element.get("Include")
        if include and include.strip():
            values.add(include.strip())
    return values


def _is_metadata_reference(value: str) -> bool:
    return value.startswith("%(") and value.endswith(")")


def _setting_values(root: ET.Element, name: str) -> set[str]:
    values = set()
    for element in _elements(root, name):
        for entry in (element.text or "").split(";"):
            value = entry.strip()
            if value and not _is_metadata_reference(value):
                values.add(value)
    return values


def _first_text(root: ET.Element, name: str) -> str | None:
    for element in _elements(root, name):
        value = (element.text or "").strip()
        if value:
            return value
    return None


def _is_windows_system_library(value: str) -> bool:
    unquoted = value[1:-1] if value.startswith('"') and value.endswith('"') else value
    filename = PureWindowsPath(unquoted).name.casefold()
    return filename in _WINDOWS_SYSTEM_LIBRARIES


def parse_vcxproj(xml_text: str) -> dict:
    root = ET.fromstring(xml_text)
    if root.tag not in _PROJECT_TAGS:
        return {"configurations": [], "sources": [], "includes": [], "libs": [], "defines": [], "type": None, "name": None}

    dependencies = _setting_values(root, "AdditionalDependencies")
    libraries = {value for value in dependencies if not _is_windows_system_library(value)}
    return {
        "configurations": sorted(_include_values(root, "ProjectConfiguration")),
        "sources": sorted(_include_values(root, "ClCompile")),
        "includes": sorted(_setting_values(root, "AdditionalIncludeDirectories")),
        "libs": sorted(libraries),
        "defines": sorted({value for value in _setting_values(root, "PreprocessorDefinitions") if "$(" not in value}
                          | set(_CHARACTER_SET_DEFINES.get(_first_text(root, "CharacterSet"), ()))),
        "type": _first_text(root, "ConfigurationType"),
        "name": _first_text(root, "TargetName") or _first_text(root, "ProjectName") or _first_text(root, "RootNamespace"),
    }
