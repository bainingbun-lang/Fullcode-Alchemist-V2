import unittest

from fca.analysis.lifecycle import detect_lifecycle


class DetectLifecycleTests(unittest.TestCase):
    def test_finds_sorted_unique_lifecycle_events(self):
        source = (
            "event.type = SDL_WINDOWEVENT_MINIMIZED;\n"
            "event.type = SDL_APP_DIDENTERFOREGROUND;\n"
            "event.type = SDL_APP_WILLENTERBACKGROUND;\n"
            "event.type = SDL_APP_LOWMEMORY;\n"
            "event.type = SDL_APP_TERMINATING;\n"
            "event.type = SDL_APP_DIDENTERBACKGROUND;\n"
            "event.type = SDL_APP_WILLENTERFOREGROUND;\n"
            "event.type = SDL_WINDOWEVENT_MINIMIZED;\n"
        )

        self.assertEqual(detect_lifecycle(source), {
            "events": [
                "SDL_APP_DIDENTERBACKGROUND",
                "SDL_APP_DIDENTERFOREGROUND",
                "SDL_APP_LOWMEMORY",
                "SDL_APP_TERMINATING",
                "SDL_APP_WILLENTERBACKGROUND",
                "SDL_APP_WILLENTERFOREGROUND",
                "SDL_WINDOWEVENT_MINIMIZED",
            ],
            "handles_pause": True,
            "missing": [],
        })

    def test_each_background_event_handles_pause_and_reduces_missing_events(self):
        background_events = (
            "SDL_APP_DIDENTERBACKGROUND",
            "SDL_APP_WILLENTERBACKGROUND",
            "SDL_WINDOWEVENT_MINIMIZED",
        )

        for handled_event in background_events:
            with self.subTest(event=handled_event):
                result = detect_lifecycle(f"event.type = {handled_event};\n")

                self.assertEqual(result["events"], [handled_event])
                self.assertTrue(result["handles_pause"])
                self.assertEqual(result["missing"], sorted(
                    set(background_events).difference({handled_event})
                ))

    def test_non_background_events_do_not_handle_pause(self):
        source = (
            "event.type = SDL_APP_TERMINATING;\n"
            "event.type = SDL_APP_LOWMEMORY;\n"
            "event.type = SDL_APP_WILLENTERFOREGROUND;\n"
            "event.type = SDL_APP_DIDENTERFOREGROUND;\n"
        )

        self.assertEqual(detect_lifecycle(source), {
            "events": [
                "SDL_APP_DIDENTERFOREGROUND",
                "SDL_APP_LOWMEMORY",
                "SDL_APP_TERMINATING",
                "SDL_APP_WILLENTERFOREGROUND",
            ],
            "handles_pause": False,
            "missing": [
                "SDL_APP_DIDENTERBACKGROUND",
                "SDL_APP_WILLENTERBACKGROUND",
                "SDL_WINDOWEVENT_MINIMIZED",
            ],
        })

    def test_ignores_comments_and_c_or_cxx_literals(self):
        source = (
            "// SDL_APP_TERMINATING SDL_APP_WILLENTERBACKGROUND\n"
            "/* SDL_APP_LOWMEMORY SDL_APP_DIDENTERBACKGROUND\n"
            "   SDL_WINDOWEVENT_MINIMIZED */\n"
            "const char *quoted = \"SDL_APP_WILLENTERFOREGROUND\";\n"
            "const char *escaped = \"\\\" SDL_APP_DIDENTERFOREGROUND\";\n"
            "const char *raw = R\"tag(SDL_APP_DIDENTERBACKGROUND)tag\";\n"
            "const wchar_t *wide = LR\"sdl(SDL_WINDOWEVENT_MINIMIZED)sdl\";\n"
            "int main() { return 0; }\n"
        )

        self.assertEqual(detect_lifecycle(source), {
            "events": [],
            "handles_pause": False,
            "missing": [
                "SDL_APP_DIDENTERBACKGROUND",
                "SDL_APP_WILLENTERBACKGROUND",
                "SDL_WINDOWEVENT_MINIMIZED",
            ],
        })

    def test_ignores_longer_identifiers_and_source_without_lifecycle_events(self):
        source = (
            "int SDL_APP_TERMINATING_EXTRA = 0;\n"
            "int prefix_SDL_APP_LOWMEMORY = 0;\n"
            "int SDL_APP_WILLENTERBACKGROUND_EXTRA = 0;\n"
            "int prefix_SDL_APP_DIDENTERBACKGROUND = 0;\n"
            "int SDL_APP_WILLENTERFOREGROUNDED = 0;\n"
            "int prefix_SDL_APP_DIDENTERFOREGROUND = 0;\n"
            "int SDL_WINDOWEVENT_MINIMIZED_EXTRA = 0;\n"
            "int prefix_SDL_WINDOWEVENT_MINIMIZED = 0;\n"
            "event.type = SDL_QUIT;\n"
        )

        result = detect_lifecycle(source)

        self.assertEqual(result["events"], [])
        self.assertFalse(result["handles_pause"])
        self.assertEqual(len(result["missing"]), 3)


if __name__ == "__main__":
    unittest.main()
