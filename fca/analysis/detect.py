#important file
from __future__ import annotations

import posixpath
import re
import xml.etree.ElementTree as ET
from pathlib import Path, PureWindowsPath

from fca.analysis.features import collect_features
from fca.analysis.gradle import gradle_module, parse_gradle_settings
from fca.analysis.make_project import analyze_make_project
from fca.analysis.vcxproj import parse_vcxproj

_SOURCE_SUFFIXES = {".c": "C", ".h": None, ".cc": "C++", ".cpp": "C++",
                    ".cxx": "C++", ".hh": None, ".hpp": None, ".hxx": None}
_MANAGED_SUFFIXES = {".java": "Java", ".kt": "Kotlin"}
_IMPLEMENTATION_SUFFIXES = {".c", ".cc", ".cpp", ".cxx"}
_FEATURE_SUFFIXES = {".py", ".java", ".kt", ".csproj", ".vcxproj"}
_FEATURE_NAMES = {"build.gradle", "build.gradle.kts", "settings.gradle", "settings.gradle.kts", "meson.build"}
_HEADER_SUFFIXES = {".h", ".hh", ".hpp", ".hxx"}
_MAX_FILE = 2 * 1024 * 1024
_MAX_TOTAL = 32 * 1024 * 1024
_CMAKE_ROOT_VARIABLES = {
    "CMAKE_BINARY_DIR": ".",
    "CMAKE_CURRENT_BINARY_DIR": ".",
    "CMAKE_SOURCE_DIR": ".",
    "CMAKE_CURRENT_SOURCE_DIR": ".",
    "CMAKE_CURRENT_LIST_DIR": ".",
    "PROJECT_SOURCE_DIR": ".",
    "CMAKE_HOME_DIRECTORY": ".",
}
_CMAKE_FALSE_VALUES = {"", "0", "OFF", "NO", "FALSE", "N", "IGNORE", "NOTFOUND"}


def _code_only(text: str) -> str:
    pattern = r'//[^\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\''
    return re.sub(pattern, "", text)


def _windows_keys(code: str) -> set[str]:
    aliases = dict(re.findall(r"^[ \t]*#[ \t]*define[ \t]+(\w+)[ \t]+VK_([A-Z0-9_]+)[ \t]*$", code, re.M))
    used = re.sub(r"^[ \t]*#[ \t]*define\b.*$", "", code, flags=re.M)
    keys = set(re.findall(r"\bVK_([A-Z0-9_]+)\b", used))
    keys.update(key for alias, key in aliases.items() if re.search(rf"\b{re.escape(alias)}\b", used))
    return keys


def _cmake_calls(text: str):
    text = re.sub(r"#\[=*\[[\s\S]*?\]=*\]|#[^\n]*", "", text)
    cursor = 0
    call = re.compile(r"([A-Za-z_][A-Za-z0-9_]*)\s*\(")
    while match := call.search(text, cursor):
        start = match.end()
        depth = 1
        quoted = False
        escaped = False
        for end in range(start, len(text)):
            char = text[end]
            if escaped:
                escaped = False
            elif char == "\\" and quoted:
                escaped = True
            elif char == '"':
                quoted = not quoted
            elif not quoted and char == "(":
                depth += 1
            elif not quoted and char == ")":
                depth -= 1
                if depth == 0:
                    yield match.group(1).lower(), text[start:end]
                    cursor = end + 1
                    break
        else:
            return


def _words(args: str) -> list[str]:
    return [quoted or plain for quoted, plain in re.findall(r'"([^"\n]*)"|([^\s]+)', args)]


def _expand(word: str, variables: dict[str, str]) -> list[str]:
    match = re.fullmatch(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}", word)
    if match:
        value = variables.get(match.group(1))
        return value.split() if value else []
    return [] if "$" in word else [word]


def _inside_root(root: Path, path: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


def _cmake_path(word: str, variables: dict[str, str]) -> Path | None:
    def expand(text: str, resolving: frozenset[str]) -> str:
        def replace(match: re.Match) -> str:
            name = match.group(1)
            if name in resolving or (name not in variables and name not in _CMAKE_ROOT_VARIABLES):
                raise ValueError("Unresolved CMake path variable")
            value = _CMAKE_ROOT_VARIABLES.get(name, variables.get(name, ""))
            return expand(value, resolving | {name})

        expanded = re.sub(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}", replace, text)
        if "$" in expanded:
            raise ValueError("Unresolved CMake path expression")
        return expanded

    try:
        expanded = expand(word, frozenset())
    except ValueError:
        return None
    path = Path(expanded)
    if (not expanded or "\\" in expanded or "\x00" in expanded or path.is_absolute()
            or re.match(r"^[A-Za-z]:", expanded) or ".." in path.parts):
        return None
    parts = tuple(part for part in path.parts if part != ".")
    return Path(*parts) if parts else None


def _render_cmake_header(template: str, variables: dict[str, str], options: list[str]) -> str:
    if "COPYONLY" in {option.upper() for option in options}:
        return template

    def define01(match: re.Match) -> str:
        name = match.group(1)
        value = variables.get(name, "").strip()
        enabled = value.upper() not in _CMAKE_FALSE_VALUES and not value.upper().endswith("-NOTFOUND")
        return f"#define {name} {1 if enabled else 0}"

    rendered = re.sub(
        r"(?m)^[ \t]*#cmakedefine01[ \t]+([A-Za-z_][A-Za-z0-9_]*)[ \t]*(?=\r?$)",
        define01,
        template,
    )
    rendered = re.sub(r"@([A-Za-z_][A-Za-z0-9_]*)@",
                      lambda match: variables.get(match.group(1), ""), rendered)
    if "@ONLY" not in {option.upper() for option in options}:
        rendered = re.sub(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}",
                          lambda match: variables.get(match.group(1), ""), rendered)
    return rendered


def _generated_headers(root: Path, calls: list, variables: dict[str, str], base: str = "") -> dict[str, str]:
    generated = {}
    for command, args in calls:
        words = _words(args)
        if command != "configure_file" or len(words) < 2:
            continue
        source_name = _cmake_path(words[0], variables)
        output_name = _cmake_path(words[1], variables)
        if source_name is None or output_name is None or output_name.suffix.lower() not in _HEADER_SUFFIXES:
            continue
        source = root / base / source_name
        output = root / base / output_name
        if (not source.is_file() or source.stat().st_size > _MAX_FILE
                or not _inside_root(root, source) or not _inside_root(root, output)):
            continue
        template = source.read_text(encoding="utf-8", errors="replace")
        generated[(Path(base) / output_name).as_posix()] = _render_cmake_header(template, variables, words[2:])
    return generated


_CMAKE_SCOPES = ("PRIVATE", "PUBLIC", "INTERFACE", "SYSTEM", "BEFORE")


def _cmake_directory(root: Path, base: str, text: str, variables: dict[str, str], texts: dict[str, str],
                     state: dict, inherited: list[str], visited: set[str]) -> None:
    directory = root / base
    calls = list(_cmake_calls(text))
    defines = list(inherited)
    subdirectories = []
    glob_specs = []
    for command, args in calls:
        words = _words(args)
        if command == "project" and words:
            variables["PROJECT_NAME"] = next(iter(_expand(words[0], variables)), words[0])
        elif command == "set" and len(words) > 1:
            cache_index = next((index for index, word in enumerate(words[1:], start=1)
                                if word.upper() == "CACHE"), len(words))
            variables[words[0]] = " ".join(words[1:cache_index])
        elif command == "file" and len(words) > 2 and words[0].upper() in ("GLOB", "GLOB_RECURSE"):
            glob_specs.append((words[1], [word for word in words[2:] if word.upper() not in ("CONFIGURE_DEPENDS", "FOLLOW_SYMLINKS")],
                               words[0].upper() == "GLOB_RECURSE"))
        elif command == "find_package" and words:
            state["dependencies"].add(words[0])
        elif command == "add_definitions":
            defines.extend(word[2:] for word in words if word.startswith("-D") and len(word) > 2)
        elif command == "add_subdirectory" and words:
            subdirectories.append(words[0])

    for variable, patterns, recursive in glob_specs:
        expanded = []
        for pattern in patterns:
            relative = _cmake_path(pattern, variables)
            if relative is None:
                continue
            if not recursive:
                matches = directory.glob(relative.as_posix())
            elif relative.parent == Path("."):
                matches = directory.rglob(relative.name)
            else:
                matches = directory.glob(f"{relative.parent.as_posix()}/**/{relative.name}")
            expanded.extend(p.relative_to(directory).as_posix() for p in matches if p.is_file() and _inside_root(root, p))
        variables[variable] = " ".join(sorted(set(expanded)))

    state["generated_headers"].update(_generated_headers(root, calls, variables, base))

    targets = state["targets"]
    first_local = len(targets)
    for command, args in calls:
        words = _words(args)
        if command in ("add_executable", "add_library") and words:
            target = next(iter(_expand(words[0], variables)), words[0])
            sources_for_target = []
            for word in words[1:]:
                for source in _expand(word, variables):
                    path = directory / source
                    if path.is_file() and _inside_root(root, path) and path.suffix.lower() in _SOURCE_SUFFIXES:
                        sources_for_target.append(path.relative_to(root).as_posix())
            existing = next((item for item in targets if item["name"] == target), None)
            if existing:
                existing["sources"] = sorted(set(existing["sources"]) | set(sources_for_target))
                continue
            targets.append({"name": target, "type": "executable" if command == "add_executable" else "library",
                            "sources": sorted(set(sources_for_target)), "include_dirs": []})
        elif command == "target_include_directories" and len(words) > 1:
            target_name = next(iter(_expand(words[0], variables)), words[0])
            target = next((item for item in targets if item["name"] == target_name), None)
            if target:
                for word in words[1:]:
                    if word.upper() in _CMAKE_SCOPES:
                        continue
                    for include in _expand(word, variables):
                        path = directory / include
                        if path.is_dir() and _inside_root(root, path):
                            target["include_dirs"].append(path.relative_to(root).as_posix())
                target["include_dirs"] = sorted(set(target["include_dirs"]))
        elif command == "target_compile_definitions" and len(words) > 1:
            target_name = next(iter(_expand(words[0], variables)), words[0])
            target = next((item for item in targets if item["name"] == target_name), None)
            if target:
                target.setdefault("defines", []).extend(word for word in words[1:] if word.upper() not in _CMAKE_SCOPES)
        elif command == "target_link_libraries" and len(words) > 1:
            state["link_libraries"].update(word for word in words[1:] if not word.startswith(("${", "$<"))
                                           and word.upper() not in ("PRIVATE", "PUBLIC", "INTERFACE", "DEBUG", "RELEASE"))
    for item in targets[first_local:]:
        merged = list(dict.fromkeys([*defines, *item.get("defines", [])]))
        if merged:
            item["defines"] = merged

    for word in subdirectories:
        for name in _expand(word, variables):
            child = Path(base) / name
            key = (child / "CMakeLists.txt").as_posix()
            if (Path(name).is_absolute() or ".." in Path(name).parts or "$" in name
                    or key not in texts or child.as_posix() in visited):
                continue
            visited.add(child.as_posix())
            _cmake_directory(root, child.as_posix(), texts[key], dict(variables), texts, state, defines, visited)


def _msbuild_target(root: Path, project_path: Path, parsed: dict) -> dict:
    base = project_path.parent

    def resolve(value: str) -> Path | None:
        relative = PureWindowsPath(value.replace("$(ProjectDir)", "")).as_posix()
        if "$(" in relative or relative.startswith("/") or ".." in Path(relative).parts:
            return None
        return base / relative

    sources = []
    for name in parsed["sources"]:
        path = resolve(name)
        if path is not None and path.is_file() and path.suffix.lower() in _SOURCE_SUFFIXES and _inside_root(root, path):
            sources.append(path.relative_to(root).as_posix())
    include_dirs = []
    for name in parsed["includes"]:
        path = resolve(name)
        if path is not None and path.is_dir() and _inside_root(root, path):
            include_dirs.append(path.relative_to(root).as_posix())
    return {
        "name": parsed["name"] or project_path.stem,
        "type": "executable" if parsed["type"] in (None, "Application") else "library",
        "sources": sorted(set(sources)),
        "include_dirs": sorted(set(include_dirs)),
        "defines": parsed["defines"],
    }


def analyze_project(root: Path, make_vars: dict[str, str] | None = None) -> dict:
    root = Path(root)
    if not root.is_dir():
        raise ValueError(f"Project root is not a directory: {root}")

    files = []
    extras = []
    total = 0
    extra_total = 0
    for path in sorted(root.rglob("*")):
        if not path.is_file() or ".git" in path.relative_to(root).parts:
            continue
        suffix = path.suffix.lower()
        name = path.name.lower()
        primary = suffix in _SOURCE_SUFFIXES or name in ("cmakelists.txt", "makefile", "gnumakefile")
        if not primary and suffix not in _FEATURE_SUFFIXES and name not in _FEATURE_NAMES:
            continue
        size = path.stat().st_size
        if size > _MAX_FILE or (total if primary else extra_total) + size > _MAX_TOTAL:
            continue
        if primary:
            total += size
        else:
            extra_total += size
        (files if primary else extras).append((path, path.read_text(encoding="utf-8", errors="replace")))

    sources = [path.relative_to(root).as_posix() for path, _ in files if path.suffix.lower() in _SOURCE_SUFFIXES]
    managed_sources = sorted(path.relative_to(root).as_posix() for path, _ in extras
                             if path.suffix.lower() in _MANAGED_SUFFIXES)
    languages = sorted(
        {_SOURCE_SUFFIXES[Path(name).suffix.lower()] for name in sources
         if Path(name).suffix.lower() in _IMPLEMENTATION_SUFFIXES}
        | {_MANAGED_SUFFIXES[Path(name).suffix.lower()] for name in managed_sources}
    )
    build_systems = []
    cmake_file = next((text for path, text in files if path.name.lower() == "cmakelists.txt"), None)
    if cmake_file is not None:
        build_systems.append("CMake")
    makefiles = [(path, text) for path, text in files if path.name.lower() in ("makefile", "gnumakefile")]
    makefiles.sort(key=lambda item: (item[0].parent != root, item[0].as_posix()))
    if makefiles:
        build_systems.append("Make")

    variables = {}
    targets = []
    dependencies = set()
    link_libraries = set()
    glob_specs = []
    generated_headers = {}
    if cmake_file is not None:
        cmake_texts = {path.relative_to(root).as_posix(): text for path, text in files if path.name.lower() == "cmakelists.txt"}
        state = {"targets": targets, "dependencies": dependencies, "link_libraries": link_libraries,
                 "generated_headers": generated_headers}
        _cmake_directory(root, "", cmake_file, variables, cmake_texts, state, [], set())

    made_make_targets = False
    if cmake_file is None:
        known = [path.relative_to(root).as_posix() for path, _ in files]
        for makefile_path, makefile_text in makefiles:
            base = makefile_path.parent.relative_to(root).as_posix()
            prefix = "" if base == "." else base + "/"
            local_files = {posixpath.relpath(name, base) if base != "." else name for name in known}
            made = analyze_make_project(makefile_text, local_files, make_vars)
            for item in made["targets"]:
                item["sources"] = sorted(posixpath.normpath(posixpath.join(prefix, source))
                                          for source in item["sources"])
                item["missing_objects"] = sorted(posixpath.normpath(posixpath.join(prefix, object_name))
                                                  for object_name in item["missing_objects"])
                include_dirs = set()
                for name in item["include_dirs"]:
                    relative = posixpath.normpath(posixpath.join(prefix, name))
                    path = root / relative
                    if path.is_dir() and _inside_root(root, path):
                        include_dirs.add(relative)
                item["include_dirs"] = sorted(include_dirs)
                if not any(existing["name"] == item["name"] for existing in targets):
                    targets.append(item)
                    made_make_targets = True
            link_libraries.update(made["link_libraries"])

    projects = sorted((path, text) for path, text in extras if path.suffix.lower() == ".vcxproj")
    if cmake_file is None and not made_make_targets and projects:
        build_systems.append("MSBuild")
        for project_path, text in projects:
            try:
                parsed = parse_vcxproj(text)
            except ET.ParseError:
                continue
            targets.append(_msbuild_target(root, project_path, parsed))
            link_libraries.update(parsed["libs"])

    all_code = "\n".join(_code_only(text) for path, text in files if path.suffix.lower() in _SOURCE_SUFFIXES)
    sdl_api = sorted(set(re.findall(r"\b(SDL_[A-Za-z0-9_]+|SDLK_[A-Za-z0-9_]+)\b", all_code)))
    input_keys = sorted(set(re.findall(r"\bSDLK_([A-Za-z0-9_]+)\b", all_code)) | _windows_keys(all_code))
    if re.search(r"\bSDL_PollEvent\s*\(", all_code):
        input = {"events": ["SDL_PollEvent"], "keys": input_keys}
    elif sdl_api:
        input = {"events": [], "keys": input_keys}
    else:
        input = {"events": [], "keys": input_keys}

    gradle_scripts = [(path, text) for path, text in extras
                      if path.name.lower() in ("build.gradle", "build.gradle.kts")]
    settings = [(path, text) for path, text in extras
                if path.name.lower() in ("settings.gradle", "settings.gradle.kts")]
    gradle_info = None
    if gradle_scripts or settings or any((root / name).is_file() for name in ("gradlew", "gradlew.bat")):
        if "Gradle" not in build_systems:
            build_systems.append("Gradle")
        declared = []
        for _, text in settings:
            declared.extend(parse_gradle_settings(text))
        declared = list(dict.fromkeys(declared))
        script_by_dir = {path.parent.relative_to(root).as_posix(): text for path, text in gradle_scripts}
        module_paths = {}
        for module in declared:
            rel = module.lstrip(":").replace(":", "/") or "."
            module_paths[module] = rel
        for path, _ in gradle_scripts:
            rel_dir = path.parent.relative_to(root).as_posix()
            module = ":" if rel_dir == "." else ":" + rel_dir.replace("/", ":")
            module_paths.setdefault(module, rel_dir)
        modules = []
        frameworks = set()
        android_modules = []
        for module, rel_dir in sorted(module_paths.items()):
            module_root = root / rel_dir
            if not module_root.is_dir() or not _inside_root(root, module_root):
                continue
            gradle_path = script_by_dir.get(rel_dir, "")
            module_data = gradle_module(gradle_path)
            if rel_dir == ".":
                child_dirs = [path for path in module_paths.values() if path != "."]
                module_sources = sorted(path for path in sources + managed_sources
                                        if not any(path.startswith(child.rstrip("/") + "/") for child in child_dirs))
            else:
                module_sources = sorted(path for path in sources + managed_sources
                                        if posixpath.dirname(path) == rel_dir or path.startswith(rel_dir.rstrip("/") + "/"))
            if any(dep.startswith("com.badlogicgames.gdx:") for dep in module_data["dependencies"]):
                frameworks.add("libGDX")
            manifest = root / rel_dir / "src/main/AndroidManifest.xml"
            if not manifest.is_file() or manifest.is_symlink() or not _inside_root(root, manifest):
                legacy = root / rel_dir / "AndroidManifest.xml"
                manifest = legacy if legacy.is_file() and not legacy.is_symlink() and _inside_root(root, legacy) else None
            if module_data["android_application"]:
                android_modules.append(module)
            target_type = "android-application" if module_data["android_application"] else "gradle-module"
            modules.append({"name": module, "path": rel_dir, "type": target_type,
                            "plugins": module_data["plugins"], "android_application": module_data["android_application"],
                            "application_id": module_data["application_id"],
                            "manifest": manifest.relative_to(root).as_posix() if manifest else None,
                            "sources": module_sources})
            targets.append({"name": module, "type": target_type, "sources": module_sources,
                            "path": rel_dir})
        gradle_info = {"modules": modules, "android_modules": android_modules,
                       "frameworks": sorted(frameworks),
                       "scripts": sorted(path.relative_to(root).as_posix() for path, _ in gradle_scripts)}

    return {"schema_version": 1, "build_systems": build_systems, "languages": languages,
            "gradle": gradle_info,
            "targets": targets, "dependencies": sorted(dependencies), "link_libraries": sorted(link_libraries), "input": input,
            "source_files": sorted(sources),
            "managed_source_files": managed_sources,
            "generated_headers": generated_headers,
            "features": collect_features((path.relative_to(root).as_posix(), text) for path, text in files + extras)}
