from __future__ import annotations

_KEY_REGIONS = {
    "LEFT": "izquierda",
    "RIGHT": "derecha",
    "UP": "arriba",
    "DOWN": "abajo",
    "SPACE": "accion",
    "RETURN": "accion",
    "ESCAPE": "salir",
}
_FIXED_KEY_ORDER = ("LEFT", "RIGHT", "UP", "DOWN", "SPACE", "RETURN")
_ASCII_UPPERCASE = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZ")


def map_keys_to_controls(keys: list[str]) -> list[dict]:
    unique_keys = set(keys)
    ordered_keys = [key for key in _FIXED_KEY_ORDER if key in unique_keys]
    ordered_keys.extend(sorted(unique_keys & _ASCII_UPPERCASE))
    if "ESCAPE" in unique_keys:
        ordered_keys.append("ESCAPE")

    return [
        {
            "key": key,
            "label": key,
            "region": _KEY_REGIONS.get(key, "accion"),
            "order": order,
        }
        for order, key in enumerate(ordered_keys)
    ]
