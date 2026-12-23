from __future__ import annotations

import xml.etree.ElementTree as ET

_OUTPUT_TYPES = {"exe": "Exe", "winexe": "WinExe", "library": "Library"}


def _name(element: ET.Element) -> str:
    return element.tag.rpartition("}")[2]


def _texts(root: ET.Element, name: str) -> list[str]:
    return [(element.text or "").strip() for element in root.iter() if _name(element) == name]


def _frameworks(root: ET.Element) -> list[str]:
    values = _texts(root, "TargetFramework") + _texts(root, "TargetFrameworks")
    return list(dict.fromkeys(item.strip() for value in values for item in value.split(";") if item.strip()))


def _packages(root: ET.Element) -> list[dict]:
    found = {}
    for element in root.iter():
        if _name(element) != "PackageReference":
            continue
        name = (element.get("Include") or element.get("Update") or "").strip()
        if not name:
            continue
        version = element.get("Version")
        if version is None:
            version = next((child.text for child in element if _name(child) == "Version"), None)
        found.setdefault(name, (version or "").strip())
    return [{"name": name, "version": version} for name, version in found.items()]


def parse_csproj(xml_text: str) -> dict:
    root = ET.fromstring(xml_text)
    if _name(root) != "Project":
        return {"target_frameworks": [], "output_type": None, "packages": [], "uses_winforms": False}
    output = next((_OUTPUT_TYPES[text.lower()] for text in _texts(root, "OutputType") if text.lower() in _OUTPUT_TYPES), None)
    return {
        "target_frameworks": _frameworks(root),
        "output_type": output,
        "packages": _packages(root),
        "uses_winforms": any(text.lower() == "true" for text in _texts(root, "UseWindowsForms")),
    }
