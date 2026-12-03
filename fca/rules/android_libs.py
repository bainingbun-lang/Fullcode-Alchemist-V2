from __future__ import annotations

_DESKTOP_GL_LIBRARIES = frozenset({"GL", "OpenGL", "opengl32", "GLEW"})
_GLES2_LINK_LIBRARIES = ("GLESv2", "EGL")


def map_link_libraries(libs: list[str]) -> dict[str, list[str]]:
    android = []
    dropped = []

    for library in libs:
        if library == "SDL2main":
            dropped.append(library)
            continue

        replacements = (
            _GLES2_LINK_LIBRARIES
            if library in _DESKTOP_GL_LIBRARIES
            else (library,)
        )
        for replacement in replacements:
            if replacement not in android:
                android.append(replacement)

    return {"android": android, "dropped": dropped}
