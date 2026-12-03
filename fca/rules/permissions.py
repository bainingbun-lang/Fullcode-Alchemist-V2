from __future__ import annotations

_PERMISSIONS = (
    ("network", ("android.permission.INTERNET",)),
    ("capture", ("android.permission.RECORD_AUDIO",)),
    (
        "external_storage",
        ("android.permission.READ_EXTERNAL_STORAGE", "android.permission.WRITE_EXTERNAL_STORAGE"),
    ),
)


def infer_permissions(features: dict) -> list[str]:
    found = []
    for feature, permissions in _PERMISSIONS:
        if features.get(feature) is True:
            found.extend(permissions)
    return list(dict.fromkeys(found))


def manifest_permissions_xml(perms) -> str:
    unique = list(dict.fromkeys(perms))
    return "".join(f'    <uses-permission android:name="{name}" />\n' for name in unique)
