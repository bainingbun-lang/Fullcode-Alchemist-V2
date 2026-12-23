from __future__ import annotations

import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest

from fca.build.gradle import build_gradle
from fca.build.gradle_adjust import adjust_gradle_workspace, normalize_jvmargs, rewrite_wrapper_properties
from fca.cli.main import main


def _project(root: Path) -> tuple[Path, Path]:
    app = root / "app"
    app.mkdir(parents=True)
    build = app / "build.gradle"
    build.write_text("plugins { id 'com.android.application' }\nandroid { defaultConfig { minSdkVersion 21 } buildTypes { debug { minifyEnabled true; shrinkResources true } } }\n")
    (root / "settings.gradle").write_text("pluginManagement { plugins { id 'com.android.application' version '8.2.2' } }\ninclude ':app'\n")
    wrapper = root / "gradle/wrapper"
    wrapper.mkdir(parents=True)
    (root / "gradlew").write_text("#!/bin/sh\n")
    (wrapper / "gradle-wrapper.jar").touch()
    (wrapper / "gradle-wrapper.properties").write_text("distributionUrl=https\\://services.gradle.org/distributions/gradle-9.3.1-bin.zip\ndistributionSha256Sum=old\n")
    return app, build


def test_adjustments_are_applied_before_runner_and_keep_only_access_args(tmp_path):
    project = tmp_path / "copy"
    project.mkdir()
    app, build = _project(project)
    (project / "gradle.properties").write_text("org.gradle.jvmargs=-Xmx2g --add-opens=ignored/module=ALL-UNNAMED\norg.gradle.jvmargs=-Xms512m \\\n  --add-opens=java.base/java.lang=ALL-UNNAMED\n")
    sdk, key = tmp_path / "sdk", tmp_path / "key"
    sdk.mkdir()
    key.write_bytes(b"key")
    calls = []

    def run(command, **kwargs):
        calls.append(command)
        assert "gradle-8.13-bin.zip" in (project / "gradle/wrapper/gradle-wrapper.properties").read_text()
        assert "distributionSha256Sum=20f1b1176237254a6fc204d8434196fa11a4cfb387567519c61556e8710aed78" in (project / "gradle/wrapper/gradle-wrapper.properties").read_text()
        assert "minSdkVersion 26" in build.read_text() and "minifyEnabled false" in build.read_text()
        assert "shrinkResources false" in build.read_text()
        if "assembleDebug" in command[-1]:
            apk = app / "build/outputs/apk/debug/app-debug.apk"
            apk.parent.mkdir(parents=True)
            apk.write_bytes(b"fresh")
        elif "sign" in command:
            Path(command[command.index("--out") + 1]).write_bytes(b"signed")
        return subprocess.CompletedProcess(command, 0, "", "")

    java = tmp_path / "java"
    java.touch()
    with patch.dict("os.environ", {"TERMUX_VERSION": "1", "JAVA_HOME": str(tmp_path)}, clear=True), \
         patch("fca.build.gradle.shutil.which", side_effect=lambda name: {"java": str(java), "apksigner": "/sdk/apksigner", "aapt2": "/sdk/aapt2"}.get(name)):
        build_gradle(project, output=tmp_path / "out", sdk=sdk, keystore=key, no_minify=True, runner=run)
    assert "--add-opens=java.base/java.lang=ALL-UNNAMED" in calls[0]
    properties = (project / "gradle.properties").read_text()
    assert "org.gradle.jvmargs=" not in properties
    assert properties == "fca.gradle.jvmAccessArgs=--add-opens=java.base/java.lang=ALL-UNNAMED\n"


def test_text_adjustments_preserve_scope_and_existing_values(tmp_path):
    app = tmp_path / "app"
    app.mkdir()
    script = app / "build.gradle.kts"
    script.write_text('plugins { id("com.android.application") }\nval note = "minSdk = 19; minifyEnabled = true"\nandroid { defaultConfig { minSdk = 23; minSdk = 28; minSdk = 21 + offset }; productFlavors { demo { minSdk = 19 } }; buildTypes { debug { isMinifyEnabled = true; isShrinkResources = true } } }\nother { buildTypes { minifyEnabled = true } }\n')
    adjust_gradle_workspace(tmp_path, module_paths=["app"], wrapper_selected=False, no_minify=True)
    result = script.read_text()
    assert "minSdk = 26; minSdk = 28; minSdk = 21 + offset" in result and "demo { minSdk = 26 }" in result
    assert '"minSdk = 19; minifyEnabled = true"' in result
    assert "isMinifyEnabled = false; isShrinkResources = false" in result
    assert "other { buildTypes { minifyEnabled = true } }" in result


def test_linked_scripts_are_rejected_and_cli_flags_are_forwarded(tmp_path):
    original = tmp_path / "original.gradle"
    original.write_text("plugins { id 'com.android.application' }\nandroid { defaultConfig { minSdk 21 } }\n")
    project = tmp_path / "copy"
    (project / "app").mkdir(parents=True)
    (project / "app/build.gradle").symlink_to(original)
    with pytest.raises(ValueError, match="enlace simbólico"):
        adjust_gradle_workspace(project, module_paths=["app"], wrapper_selected=False)
    assert "minSdk 21" in original.read_text()
    with patch("fca.cli.main.build_gradle", return_value=tmp_path / "app.apk") as build:
        assert main(["gradle", str(tmp_path), "--output", str(tmp_path / "out"), "--no-minify", "--no-min-sdk-fix"]) == 0
    assert build.call_args.kwargs["no_minify"] and build.call_args.kwargs["min_sdk_fix"] is False


def test_jvmargs_preserves_equivalent_property_and_access_args_on_repeat(tmp_path):
    expected = ["-Xmx1g", "-Duser.country=", "-Duser.language=en", "-Duser.variant="]
    path = tmp_path / "gradle.properties"
    original = "org.gradle.jvmargs=" + " ".join(expected) + "\n"
    path.write_text(original)
    normalize_jvmargs(tmp_path, expected, [])
    assert path.read_text() == original
    access = ["--add-opens=java.base/java.lang=ALL-UNNAMED"]
    path.write_text("fca.gradle.jvmAccessArgs=" + access[0] + "\n")
    normalize_jvmargs(tmp_path, expected + access, access)
    assert path.read_text() == "fca.gradle.jvmAccessArgs=" + access[0] + "\n"


def test_wrapper_rewrite_uses_effective_url_only():
    compatible = "# distributionUrl=gradle-9.1-bin.zip\ndistributionUrl=https\\://services.gradle.org/distributions/gradle-8.13-bin.zip\n"
    assert rewrite_wrapper_properties(compatible) == compatible
    stale = "# distributionUrl=gradle-9.1-bin.zip\ndistributionUrl=https\\://services.gradle.org/distributions/gradle-9.1-bin.zip\n"
    assert "gradle-8.13-bin.zip" in rewrite_wrapper_properties(stale)
