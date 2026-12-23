import unittest
import xml.etree.ElementTree as ET

from fca.analysis.features import collect_features
from fca.build.android import manifest_options

ANDROID = "{http://schemas.android.com/apk/res/android}name"


def options_for(source: str) -> tuple[str, str]:
    return manifest_options({"features": collect_features([("src/main.c", source)])})


class ManifestOptionsTests(unittest.TestCase):
    def test_project_without_features_changes_nothing(self):
        self.assertEqual(manifest_options({}), ("", "unspecified"))
        self.assertEqual(options_for("int add(int a, int b) { return a + b; }\n"), ("", "unspecified"))

    def test_network_use_adds_internet_permission(self):
        permissions, _ = options_for("SDLNet_Init();\n")
        self.assertEqual(permissions, '    <uses-permission android:name="android.permission.INTERNET" />\n')

    def test_audio_capture_adds_record_audio_permission(self):
        permissions, _ = options_for("SDL_OpenAudioDevice(0, 1, 0, 0, 0);\n")
        self.assertEqual(permissions, '    <uses-permission android:name="android.permission.RECORD_AUDIO" />\n')

    def test_permissions_come_out_as_valid_manifest_children(self):
        permissions, _ = options_for("SDLNet_Init();\nSDL_OpenAudioDevice(0, 1, 0, 0, 0);\n")
        manifest = ET.fromstring(f'<manifest xmlns:android="http://schemas.android.com/apk/res/android">\n{permissions}</manifest>')
        self.assertEqual(
            [item.get(ANDROID) for item in manifest],
            ["android.permission.INTERNET", "android.permission.RECORD_AUDIO"],
        )

    def test_window_size_sets_the_orientation(self):
        self.assertEqual(options_for('SDL_CreateWindow("t", 0, 0, 640, 480, 0);')[1], "landscape")
        self.assertEqual(options_for('SDL_CreateWindow("t", 0, 0, 480, 800, 0);')[1], "portrait")

    def test_conflicting_or_unknown_sizes_keep_unspecified(self):
        report = {"features": {"window_config": {
            "a.c": {"orientation": "landscape"},
            "b.c": {"orientation": "portrait"},
        }}}
        self.assertEqual(manifest_options(report)[1], "unspecified")
        self.assertEqual(options_for('SDL_CreateWindow("t", 0, 0, 512, 512, 0);')[1], "unspecified")
        self.assertEqual(options_for("SDL_CreateWindow(t, 0, 0, w, h, 0);")[1], "unspecified")


if __name__ == "__main__":
    unittest.main()
