from __future__ import annotations

_COLLIDING_MACROS = ("PASS_MAX",)


def compat_header() -> str:
    lines = ["#include <limits.h>"]
    lines.extend(f"#undef {name}" for name in _COLLIDING_MACROS)
    return "\n".join(lines) + "\n"
