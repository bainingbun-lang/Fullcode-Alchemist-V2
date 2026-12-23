from __future__ import annotations

_SOURCE_EXTENSIONS = (".c", ".cc", ".cpp", ".cxx")


def _without_current_directory_prefix(path: str) -> str:
    return path.removeprefix("./")


def resolve_make_objects(objects: list[str], files: set[str]) -> dict:
    available_files = {_without_current_directory_prefix(path) for path in files}
    sources = set()
    missing = []

    for word in objects:
        object_path = _without_current_directory_prefix(word)
        if object_path.endswith(_SOURCE_EXTENSIONS):
            if object_path in available_files:
                sources.add(object_path)
            else:
                missing.append(object_path)
            continue
        if not object_path.endswith(".o"):
            continue
        source_stem = object_path[:-2]
        for extension in _SOURCE_EXTENSIONS:
            source_path = source_stem + extension
            if source_path in available_files:
                sources.add(source_path)
                break
        else:
            missing.append(object_path)

    return {"sources": sorted(sources), "missing": sorted(missing)}
