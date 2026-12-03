import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from fca.build.android import _launcher_source, _manifest_xml
from test_android_profile import attempt, cmake

ANDROID = "{http://schemas.android.com/apk/res/android}"


def activities(manifest: str) -> dict[str, ET.Element]:
    root = ET.fromstring(manifest)
    return {item.get(ANDROID + "name").rsplit(".", 1)[1]: item for item in root.iter("activity")}


def launcher_count(activity: ET.Element) -> int:
    return len([item for item in activity.iter("category") if item.get(ANDROID + "name").endswith("LAUNCHER")])


class ManifestTests(unittest.TestCase):
    def test_without_data_the_game_activity_is_the_launcher(self):
        found = activities(_manifest_xml("org.fca.demo", "Demo", "", "unspecified", False))
        self.assertEqual(list(found), ["FcaSDLActivity"])
        self.assertEqual(launcher_count(found["FcaSDLActivity"]), 1)
        self.assertEqual(found["FcaSDLActivity"].get(ANDROID + "exported"), "true")

    def test_with_data_a_launcher_activity_starts_first(self):
        found = activities(_manifest_xml("org.fca.demo", "Demo", "", "landscape", True))
        self.assertEqual(sorted(found), ["FcaLauncherActivity", "FcaSDLActivity"])
        self.assertEqual(launcher_count(found["FcaLauncherActivity"]), 1)
        self.assertEqual(launcher_count(found["FcaSDLActivity"]), 0)
        self.assertEqual(found["FcaSDLActivity"].get(ANDROID + "exported"), "false")
        self.assertEqual(found["FcaLauncherActivity"].get(ANDROID + "screenOrientation"), "landscape")

    def test_label_and_permissions_are_kept(self):
        permission = '    <uses-permission android:name="android.permission.INTERNET" />\n'
        manifest = ET.fromstring(_manifest_xml("org.fca.demo", "A & B", permission, "unspecified", True))
        self.assertEqual(manifest.find("application").get(ANDROID + "label"), "A & B")
        self.assertEqual(manifest.find("uses-permission").get(ANDROID + "name"), "android.permission.INTERNET")


class LauncherTests(unittest.TestCase):
    def test_source_uses_the_package_and_the_variable_name(self):
        source = _launcher_source("org.fca.demo", "GAME_DATA")
        self.assertTrue(source.startswith("package org.fca.demo;"))
        self.assertIn('Os.setenv("GAME_DATA"', source)
        self.assertNotIn("@PACKAGE@", source)
        self.assertNotIn("@ENV@", source)


class OptionTests(unittest.TestCase):
    FILES = {"CMakeLists.txt": cmake("main.cpp"), "main.cpp": "int main() { int k = SDLK_SPACE; return k; }\n"}

    def test_unmapped_keys_pass_only_when_asked(self):
        self.assertIn("touch profile currently supports", attempt(self.FILES))
        message = attempt(self.FILES, ignore_unmapped_keys=True)
        self.assertTrue(message.startswith("Required Android build input does not exist"), message)

    def test_assets_need_both_options(self):
        self.assertIn("go together", attempt(self.FILES, ignore_unmapped_keys=True, assets_dir=Path("/tmp")))
        self.assertIn("go together", attempt(self.FILES, ignore_unmapped_keys=True, assets_env="DATA"))

    def test_assets_environment_name_is_validated(self):
        message = attempt(self.FILES, ignore_unmapped_keys=True, assets_dir=Path("/tmp"), assets_env="bad name")
        self.assertIn("Invalid environment variable name", message)

    def test_missing_assets_directory_is_reported(self):
        message = attempt(self.FILES, ignore_unmapped_keys=True, assets_dir=Path("/nonexistent/data"), assets_env="DATA")
        self.assertIn("Assets directory does not exist", message)

    def test_defines_are_validated(self):
        message = attempt(self.FILES, ignore_unmapped_keys=True, defines=("GOOD=1", "bad define"))
        self.assertIn("Invalid define", message)


    def test_extra_sources_must_exist_and_be_c_or_cxx(self):
        message = attempt(self.FILES, ignore_unmapped_keys=True, extra_sources=(Path("/nonexistent/shim.c"),))
        self.assertIn("Extra source must be an existing C or C++ file", message)
        message = attempt(self.FILES, ignore_unmapped_keys=True, extra_sources=(Path(__file__),))
        self.assertIn("Extra source must be an existing C or C++ file", message)


if __name__ == "__main__":
    unittest.main()
