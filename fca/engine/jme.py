"""Desktop jMonkeyEngine (Java) Maven projects to an Android APK: swap the desktop libraries for Android ones."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from fca.engine import qtapk

_CENTRAL = "https://repo1.maven.org/maven2"
_RUNTIME = Path(__file__).with_name("jmert")
_ENGINE = "org.jmonkeyengine"
_DESKTOP = re.compile(r"^import\s+(?:static\s+)?(java\.awt|javax\.swing|javax\.imageio|javax\.sound|org\.lwjgl)\.", re.M)
_RELATIVE_PATH = re.compile(r'\b(Path\.of|Paths\.get)\(\s*("(?!/)[^"]*")')
# jME's own shaders that desktop drivers accept and OpenGL ES does not: int * float
_SHADER_FIXES = {"Common/MatDefs/Post/Downsample.frag": (r"\b2\*([xy])\b", r"2.0*\1")}


def fix_shaders(resources: dict[str, bytes]) -> None:
    for name, (pattern, replacement) in _SHADER_FIXES.items():
        if name in resources:
            resources[name] = re.sub(pattern, replacement, resources[name].decode()).encode()


def android_artifacts(group: str, name: str, version: str) -> list[tuple[str, str, str, str]]:
    """What replaces a desktop dependency, as (group, artifact, version, file suffix)."""
    if group == "org.lwjgl":
        return []
    if group == _ENGINE and name.startswith(("jme3-desktop", "jme3-lwjgl")):
        return [(group, "jme3-android", version, ".jar"), (group, "jme3-android-native", version, ".jar")]
    if name.startswith("Libbulletjme"):
        return [(group, "Libbulletjme-Android", version, "-SpRelease.aar")]
    return [(group, name, version, ".jar")]


def fetch(group: str, name: str, version: str, suffix: str) -> Path:
    relative = f"{group.replace('.', '/')}/{name}/{version}/{name}-{version}{suffix}"
    target = qtapk.deps() / "maven" / relative
    if not target.is_file():
        target.parent.mkdir(parents=True, exist_ok=True)
        partial = target.with_name(target.name + ".part")
        urllib.request.urlretrieve(f"{_CENTRAL}/{relative}", partial)
        partial.replace(target)
    return target


def _children(element: ET.Element) -> dict:
    return {child.tag.split("}")[-1]: (child.text or "").strip() for child in element}


def read_pom(path: Path) -> tuple[list[tuple[str, str, str]], dict, dict]:
    """(dependencies needed at run time, properties, managed versions) of a pom and its parents."""
    root = ET.parse(path).getroot()
    ns = root.tag.split("}")[0] + "}" if "}" in root.tag else ""
    properties, managed = {}, {}
    parent = root.find(f"{ns}parent")
    own = _children(root)
    if parent is not None:
        info = _children(parent)
        _, properties, managed = read_pom(fetch(info["groupId"], info["artifactId"], info["version"], ".pom"))
        own = {**info, **{key: value for key, value in own.items() if value}}
    properties = {**properties, **(_children(root.find(f"{ns}properties")) if root.find(f"{ns}properties") is not None else {}),
                  "project.version": own.get("version", ""), "project.groupId": own.get("groupId", "")}

    def fill(text: str) -> str:
        return re.sub(r"\$\{([^}]+)\}", lambda found: properties.get(found[1], found[0]), text)

    def listed(where: str):
        for element in root.findall(f"{where}/{ns}dependency".replace("{ns}", ns)):
            yield {key: fill(value) for key, value in _children(element).items()}

    for item in listed(f"{ns}dependencyManagement/{ns}dependencies"):
        managed[item["groupId"], item["artifactId"]] = item.get("version", "")
    found = []
    for item in listed(f"{ns}dependencies"):
        if item.get("scope", "compile") in ("compile", "runtime") and item.get("optional") != "true":
            key = item["groupId"], item["artifactId"]
            found.append((*key, item.get("version") or managed.get(key, "")))
    return found, properties, managed


def resolve(pom: Path) -> list[Path]:
    pending, seen, files = read_pom(pom)[0], set(), []
    while pending:
        group, name, version = pending.pop(0)
        for artifact in android_artifacts(group, name, version):
            if artifact[:2] in seen:
                continue
            seen.add(artifact[:2])
            if not artifact[2] or "$" in artifact[2] or artifact[2][0] in "[(":
                raise ValueError(f"cannot tell which version of {group}:{name} to use: {artifact[2] or 'none'}")
            files.append(fetch(*artifact))
            pending += read_pom(fetch(*artifact[:3], ".pom"))[0]
    return files


def rewrite_paths(text: str) -> str:
    return _RELATIVE_PATH.sub(r'\1(System.getProperty("fca.dir", "."), \2', text)


def prepare(project: Path, work: Path, overlay: Path | None) -> Path:
    """Copies the sources, applies the project's Android overlay and rejects what Android does not have."""
    shutil.rmtree(work, ignore_errors=True)
    main = work / "src/main"
    shutil.copytree(project / "src/main", main)
    if overlay:
        for patch in sorted(overlay.glob("*.patch")):
            if subprocess.run(["patch", "-p1", "--forward", "-d", str(work), "-i", str(patch.resolve())]).returncode:
                raise ValueError(f"overlay patch does not apply: {patch.name}")
        for part in ("java", "resources"):
            if (overlay / part).is_dir():
                shutil.copytree(overlay / part, main / part, dirs_exist_ok=True)
        for name in (overlay / "remove.txt").read_text().split() if (overlay / "remove.txt").is_file() else ():
            (main / name).unlink()
    desktop = []
    for path in sorted((main / "java").rglob("*.java")):
        text = path.read_text(errors="replace")
        if _DESKTOP.search(text):
            desktop.append(str(path.relative_to(main / "java")))
        elif (changed := rewrite_paths(text)) != text:
            path.write_text(changed)
    if desktop:
        raise ValueError("these files use desktop-only Java and need an Android version in the overlay: "
                         + ", ".join(desktop))
    return main


def manifest(package: str, label: str, activity: str, application: str, launcher: str | None) -> str:
    intent = ('<intent-filter><action android:name="android.intent.action.MAIN" />'
              '<category android:name="android.intent.category.LAUNCHER" /></intent-filter>')
    look = 'android:screenOrientation="sensorLandscape" android:configChanges="orientation|keyboardHidden|keyboard|screenSize|screenLayout|smallestScreenSize|uiMode|navigation"'
    menu = f'    <activity android:name="{launcher}" {look} android:exported="true">{intent}</activity>\n' if launcher else ""
    # a menu keeps running while the game process is thrown away; without one a single process is enough
    process = ' android:process=":game"' if launcher else ""
    return f'''<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="{package}">
  <uses-sdk android:minSdkVersion="28" android:targetSdkVersion="34" />
  <uses-feature android:glEsVersion="0x00030000" android:required="true" />
  <application android:label="{label}" android:extractNativeLibs="true" android:isGame="true" android:largeHeap="true" android:theme="@android:style/Theme.Black.NoTitleBar.Fullscreen">
    <meta-data android:name="fca.app" android:value="{application}" />
{menu}    <activity android:name="{activity}" {look}{process} android:exported="{"false" if launcher else "true"}">{"" if launcher else intent}</activity>
  </application>
</manifest>
'''


def libraries(files: list[Path], native: Path, work: Path) -> tuple[list[Path], dict[str, bytes]]:
    """Splits jars and aars into what d8 compiles, the arm64 libraries and the classpath resources."""
    jars, resources = [], {}
    for path in files:
        with zipfile.ZipFile(path) as archive:
            for name in archive.namelist():
                found = re.fullmatch(r"(?:jni|lib)/arm64-v8a/([^/]+\.so)", name)
                if found:
                    (native / found[1]).write_bytes(archive.read(name))
            if path.suffix == ".aar":
                path = work / f"{path.stem}.jar"
                path.write_bytes(archive.read("classes.jar"))
        jars.append(path)
        with zipfile.ZipFile(path) as archive:
            for name in archive.namelist():
                if not (name.endswith(("/", ".class", ".so", ".SF", ".RSA", ".DSA", "MANIFEST.MF"))
                        or name.startswith(("META-INF/maven/", "META-INF/versions/"))):
                    resources.setdefault(name, archive.read(name))
    return jars, resources


def package(source: Path, output: Path, application: str | None = None, overlay: Path | None = None) -> Path:
    """overlay: java/ and resources/ that replace or add files, *.patch, remove.txt, assets/ and fca.json."""
    project = source if (source / "pom.xml").is_file() else next(iter(sorted(source.rglob("pom.xml"))), source).parent
    if not (project / "pom.xml").is_file():
        raise ValueError("no pom.xml: only Maven jMonkeyEngine projects are supported")
    dependencies, _, _ = read_pom(project / "pom.xml")
    if not any(group == _ENGINE for group, _, _ in dependencies):
        raise ValueError("not a jMonkeyEngine project")
    if output.resolve().is_relative_to(source.resolve()):
        raise ValueError("the output must be outside the source")
    settings = overlay / "fca.json" if overlay else None
    settings = json.loads(settings.read_text()) if settings and settings.is_file() else {}
    pom = _children(ET.parse(project / "pom.xml").getroot())
    name = re.sub(r"[^a-z0-9]", "", pom["artifactId"].lower())
    identifier = "org.fca." + name
    application = application or settings.get("application")
    if not application and "activity" not in settings:
        raise ValueError("name the SimpleApplication class with --app")

    output.mkdir(parents=True, exist_ok=True)
    platform_jar = Path(os.environ.get("ANDROID_JAR", qtapk.deps() / "android.jar"))
    main = prepare(project, output / "source", overlay)
    build = output / "android"
    shutil.rmtree(build, ignore_errors=True)
    native, assets = build / "lib", build / "assets"
    for directory in (native, assets, build / "classes", build / "dex"):
        directory.mkdir(parents=True)
    jars, resources = libraries(resolve(project / "pom.xml"), native, build)
    if (main / "resources").is_dir():
        for path in sorted((main / "resources").rglob("*")):
            if path.is_file():
                resources[path.relative_to(main / "resources").as_posix()] = path.read_bytes()
    fix_shaders(resources)
    if overlay and (overlay / "assets").is_dir():
        shutil.copytree(overlay / "assets", assets, dirs_exist_ok=True)
    if not (assets / "fca-touch.json").is_file():
        (assets / "fca-touch.json").write_text(
            '{"top": [{"key": "ESCAPE", "label": "II"}, {"key": "ENTER", "label": "OK"}]}')
    (build / "AndroidManifest.xml").write_text(manifest(
        identifier, settings.get("label", name), settings.get("activity", "org.fca.jme.FcaJmeActivity"),
        application or "", settings.get("launcher")))

    with (output / "package.log").open("w") as log:
        def run(*command) -> None:
            if subprocess.run([str(part) for part in command], stdout=log, stderr=subprocess.STDOUT).returncode:
                raise ValueError(f"{Path(command[0]).name} failed, see {output / 'package.log'}")

        run("javac", "-nowarn", "--release", "21", "-encoding", "UTF-8",
            "-classpath", os.pathsep.join(map(str, (platform_jar, *jars))), "-d", build / "classes",
            *sorted((main / "java").rglob("*.java")), *sorted(_RUNTIME.rglob("*.java")))
        run("d8", "--min-api", "28", "--lib", platform_jar, "--output", build / "dex", *jars,
            *sorted((build / "classes").rglob("*.class")))
        apk = output / f"{name}.apk"
        qtapk.assemble(run, output, apk, build / "AndroidManifest.xml", platform_jar, build / "dex", native,
                       assets, extra=resources)
    return apk
