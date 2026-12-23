import unittest

from fca.analysis.audio import detect_audio


class DetectAudioTests(unittest.TestCase):
    def test_finds_sorted_unique_apis_and_formats(self):
        source = (
            "Mix_PlayMusic(music, -1);\n"
            "Mix_LoadWAV(\"effects/jump.wav\");\n"
            "SDL_QueueAudio(device, samples, sizeof(samples));\n"
            "Mix_OpenAudio(44100, MIX_DEFAULT_FORMAT, 2, 1024);\n"
            "SDL_OpenAudioDevice(nullptr, 0, &desired, &obtained, 0);\n"
            "Mix_PlayMusic(music, -1);\n"
            "const char *music = \"music/theme.OGG\";\n"
            "const char *voice = \"voice.mp3\";\n"
        )

        self.assertEqual(detect_audio(source), {
            "apis": [
                "Mix_LoadWAV",
                "Mix_OpenAudio",
                "Mix_PlayMusic",
                "SDL_OpenAudioDevice",
                "SDL_QueueAudio",
            ],
            "formats": [".mp3", ".ogg", ".wav"],
            "uses_mixer": True,
        })

    def test_ignores_comments_and_api_names_inside_literals(self):
        source = (
            "// SDL_OpenAudioDevice(); \"ignored.wav\"\n"
            "/* Mix_OpenAudio(); \"ignored.ogg\" */\n"
            "const char *message = \"SDL_QueueAudio Mix_PlayMusic voice.MP3\";\n"
            "const char *raw = R\"tag(Mix_LoadWAV(); music/theme.WAV)tag\";\n"
        )

        self.assertEqual(detect_audio(source), {
            "apis": [],
            "formats": [".mp3", ".wav"],
            "uses_mixer": False,
        })

    def test_detects_each_api_and_marks_only_mixer_apis(self):
        for api in (
            "SDL_OpenAudioDevice",
            "SDL_QueueAudio",
            "Mix_OpenAudio",
            "Mix_LoadWAV",
            "Mix_PlayMusic",
        ):
            with self.subTest(api=api):
                result = detect_audio(f"{api}();\n")

                self.assertEqual(result["apis"], [api])
                self.assertEqual(result["formats"], [])
                self.assertEqual(result["uses_mixer"], api.startswith("Mix_"))

    def test_ignores_longer_identifiers_and_similar_format_names(self):
        source = (
            "int SDL_OpenAudioDeviceExtra = 0;\n"
            "int prefix_Mix_OpenAudio = 0;\n"
            "auto queue = SDL_QueueAudio2;\n"
            "const char *wave = \"sound.wave\";\n"
            "const char *mp3 = \"sound.mp30\";\n"
            "const char *ogg = \"sound.ogg_extra\";\n"
            "audio.wav\n"
        )

        self.assertEqual(detect_audio(source), {
            "apis": [],
            "formats": [],
            "uses_mixer": False,
        })


if __name__ == "__main__":
    unittest.main()
