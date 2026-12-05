import tempfile
import unittest
from pathlib import Path

from fca.analysis.detect import analyze_project
from fca.analysis.gradle import gradle_module, parse_gradle_settings


class GradleProjectAnalysisTests(unittest.TestCase):
    def test_parses_groovy_and_kotlin_module_declarations(self):
        self.assertEqual(parse_gradle_settings("include 'app',\n 'core'"), [":app", ":core"])
        self.assertEqual(parse_gradle_settings('include(":app", ":core")'), [":app", ":core"])
        self.assertEqual(parse_gradle_settings("include ':nested:module'")[0], ":nested:module")
        self.assertEqual(parse_gradle_settings("include '../outside', ':..:escape', 'bad\\path', '/absolute'"), [])

    def test_plugin_catalog_does_not_make_root_an_android_application(self):
        result = gradle_module('plugins { id("com.android.application") version "8.6.0" apply false }')
        self.assertFalse(result["android_application"])

    def test_reads_android_application_and_identifier(self):
        result = gradle_module("plugins { id 'com.android.application' }\nandroid { defaultConfig { applicationId 'org.example.game' } }")
        self.assertTrue(result["android_application"])
        self.assertEqual(result["application_id"], "org.example.game")

    def test_root_android_module_tracks_sources_and_manifest(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "build.gradle").write_text("plugins { id 'com.android.application' }")
            source = root / "src/main/java/Main.java"
            source.parent.mkdir(parents=True)
            source.write_text("class Main {}")
            (root / "src/main/AndroidManifest.xml").write_text("<manifest />")
            result = analyze_project(root)
        self.assertEqual(result["targets"][0]["type"], "android-application")
        self.assertEqual(result["targets"][0]["sources"], ["src/main/java/Main.java"])
        self.assertEqual(result["gradle"]["modules"][0]["manifest"], "src/main/AndroidManifest.xml")

    def test_analyze_keeps_native_targets_and_reports_gradle_separately(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "CMakeLists.txt").write_text("project(native)\nadd_executable(native main.cpp)\n")
            (root / "main.cpp").write_text("int main() { return 0; }\n")
            (root / "settings.gradle").write_text("include ':android',\n ':debug', 'core'\n")
            android = root / "android"
            android.mkdir()
            (android / "build.gradle").write_text("plugins { id 'com.android.application' }\nandroid { defaultConfig { applicationId 'game.id' } }\ndependencies { implementation 'com.badlogicgames.gdx:gdx:1.12.0' }\n")
            (android / "AndroidManifest.xml").write_text("<manifest />")
            debug = root / "debug"
            debug.mkdir()
            (debug / "build.gradle.kts").write_text('plugins { id("com.android.library") }')
            core = root / "core"
            (core / "src/main/java").mkdir(parents=True)
            (core / "src/main/java/Core.java").write_text("class Core {}")
            (root / "src").mkdir()
            (root / "src/Game.java").write_text("class Game {}")
            (root / "src/Screen.kt").write_text("class Screen")
            result = analyze_project(root)
        self.assertEqual(result["languages"], ["C++", "Java", "Kotlin"])
        self.assertEqual(result["source_files"], ["main.cpp"])
        self.assertEqual(result["managed_source_files"], ["core/src/main/java/Core.java", "src/Game.java", "src/Screen.kt"])
        self.assertEqual([target["name"] for target in result["targets"]], ["native", ":android", ":core", ":debug"])
        self.assertEqual([target["type"] for target in result["targets"][1:]], ["android-application", "gradle-module", "gradle-module"])
        self.assertEqual(result["gradle"]["modules"][1]["sources"], ["core/src/main/java/Core.java"])
        self.assertEqual(result["build_systems"], ["CMake", "Gradle"])
        self.assertEqual(result["gradle"]["android_modules"], [":android"])
        self.assertEqual(result["gradle"]["frameworks"], ["libGDX"])
        self.assertEqual(result["gradle"]["modules"][0]["manifest"], "android/AndroidManifest.xml")


if __name__ == "__main__":
    unittest.main()
