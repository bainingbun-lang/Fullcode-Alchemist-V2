import unittest

from fca.analysis.capture import detect_capture


class DetectCaptureTests(unittest.TestCase):
    def test_finds_sorted_unique_capture_calls_and_pauses_the_same_device(self):
        source = (
            "SDL_AudioDeviceID microphone = SDL_OpenAudioDevice(\n"
            "    device_for(0, 1), 1, &desired, &obtained, 0);\n"
            "const char *first = SDL_GetAudioDeviceName(0, 1);\n"
            "const char *second = SDL_GetAudioDeviceName(1, 1);\n"
            "SDL_PauseAudioDevice(microphone, 0);\n"
            "SDL_PauseAudioDevice(microphone, 1);\n"
        )

        self.assertEqual(detect_capture(source), {
            "uses_capture": True,
            "calls": [
                "SDL_GetAudioDeviceName",
                "SDL_OpenAudioDevice",
                "SDL_PauseAudioDevice",
            ],
        })

    def test_accepts_nonzero_open_flags_and_known_boolean_constants(self):
        cases = {
            "2": "SDL_OpenAudioDevice(NULL, 2, &want, &have, 0);",
            "-1": "SDL_OpenAudioDevice(NULL, -1, &want, &have, 0);",
            "0x1": "SDL_OpenAudioDevice(NULL, 0x1, &want, &have, 0);",
            "SDL_TRUE": "SDL_OpenAudioDevice(NULL, SDL_TRUE, &want, &have, 0);",
            "true": "SDL_GetAudioDeviceName(0, true);",
        }
        expected_calls = {
            "2": ["SDL_OpenAudioDevice"],
            "-1": ["SDL_OpenAudioDevice"],
            "0x1": ["SDL_OpenAudioDevice"],
            "SDL_TRUE": ["SDL_OpenAudioDevice"],
            "true": ["SDL_GetAudioDeviceName"],
        }

        for flag, statement in cases.items():
            with self.subTest(flag=flag):
                self.assertEqual(detect_capture(statement), {
                    "uses_capture": True,
                    "calls": expected_calls[flag],
                })

    def test_ignores_playback_calls_and_pauses_of_other_devices(self):
        source = (
            "SDL_AudioDeviceID speaker = SDL_OpenAudioDevice(NULL, 0, &want, &have, 0);\n"
            "const char *speaker_name = SDL_GetAudioDeviceName(0, 0);\n"
            "SDL_PauseAudioDevice(speaker, 0);\n"
            "SDL_PauseAudioDevice(unknown_device, 0);\n"
            "SDL_OpenAudioDevice(NULL, false, &want, &have, 0);\n"
        )

        self.assertEqual(detect_capture(source), {
            "uses_capture": False,
            "calls": [],
        })

    def test_does_not_pause_a_device_after_playback_reassignment(self):
        source = (
            "device = SDL_OpenAudioDevice(NULL, 1, &want, &have, 0);\n"
            "device = SDL_OpenAudioDevice(NULL, 0, &want, &have, 0);\n"
            "SDL_PauseAudioDevice(device, 0);\n"
        )

        self.assertEqual(detect_capture(source), {
            "uses_capture": True,
            "calls": ["SDL_OpenAudioDevice"],
        })

    def test_ignores_comments_literals_and_longer_identifiers(self):
        source = (
            "// SDL_OpenAudioDevice(NULL, 1, &want, &have, 0);\n"
            "/* SDL_GetAudioDeviceName(0, 1); */\n"
            "const char *text = \"SDL_OpenAudioDevice(NULL, 1, &w, &h, 0)\";\n"
            "const char *raw = R\"tag(SDL_GetAudioDeviceName(0, 1);)tag\";\n"
            "int SDL_OpenAudioDeviceExtra = 0;\n"
            "int prefix_SDL_GetAudioDeviceName = 0;\n"
            "auto paused = SDL_PauseAudioDeviceExtra;\n"
        )

        self.assertEqual(detect_capture(source), {
            "uses_capture": False,
            "calls": [],
        })

    def test_ignores_unknown_flags_incomplete_calls_and_empty_source(self):
        source = (
            "SDL_OpenAudioDevice(NULL, capture_flag, &want, &have, 0);\n"
            "SDL_GetAudioDeviceName(0, is_capture);\n"
            "SDL_OpenAudioDevice(NULL, 1;\n"
        )

        self.assertEqual(detect_capture(source), {
            "uses_capture": False,
            "calls": [],
        })
        self.assertEqual(detect_capture(""), {
            "uses_capture": False,
            "calls": [],
        })


if __name__ == "__main__":
    unittest.main()
