import unittest

from fca.analysis.mouse_input import detect_mouse_input


class DetectMouseInputTests(unittest.TestCase):
    def test_finds_sorted_unique_events_buttons_and_polled_state(self):
        source = (
            "if (event.type == SDL_MOUSEWHEEL) {}\n"
            "if (event.type == SDL_MOUSEBUTTONUP) {}\n"
            "if (event.button.button == SDL_BUTTON_RIGHT) {}\n"
            "if (event.type == SDL_MOUSEMOTION || event.type == SDL_MOUSEBUTTONDOWN) {}\n"
            "bool left = button == SDL_BUTTON_LEFT;\n"
            "bool middle = button == SDL_BUTTON_MIDDLE;\n"
            "event.type = SDL_MOUSEWHEEL;\n"
            "event.type = SDL_MOUSEMOTION;\n"
            "unsigned state = SDL_GetRelativeMouseState(&x, &y);\n"
            "state = SDL_GetMouseState(&x, &y);\n"
        )

        result = detect_mouse_input(source)

        self.assertEqual(result, {
            "events": [
                "SDL_MOUSEBUTTONDOWN",
                "SDL_MOUSEBUTTONUP",
                "SDL_MOUSEMOTION",
                "SDL_MOUSEWHEEL",
            ],
            "buttons": [
                "SDL_BUTTON_LEFT",
                "SDL_BUTTON_MIDDLE",
                "SDL_BUTTON_RIGHT",
            ],
            "polled": True,
        })

    def test_ignores_comments_and_c_or_cxx_literals(self):
        source = (
            "// SDL_MOUSEMOTION SDL_BUTTON_LEFT SDL_GetMouseState()\n"
            "/* SDL_MOUSEBUTTONDOWN SDL_BUTTON_RIGHT\n"
            "   SDL_GetRelativeMouseState(nullptr, nullptr); */\n"
            "const char *quoted = \"SDL_MOUSEWHEEL SDL_BUTTON_MIDDLE\";\n"
            "const char *raw = R\"tag(SDL_MOUSEBUTTONUP SDL_BUTTON_LEFT "
            "SDL_GetMouseState())tag\";\n"
            "int main() { return 0; }\n"
        )

        self.assertEqual(detect_mouse_input(source), {
            "events": [],
            "buttons": [],
            "polled": False,
        })

    def test_detects_each_mouse_state_polling_call(self):
        for function in ("SDL_GetMouseState", "SDL_GetRelativeMouseState"):
            with self.subTest(function=function):
                source = f"unsigned state = {function} (&x, &y);\n"

                result = detect_mouse_input(source)

                self.assertTrue(result["polled"])
                self.assertEqual(result["events"], [])
                self.assertEqual(result["buttons"], [])

    def test_ignores_longer_identifiers_and_source_without_mouse_input(self):
        source = (
            "int SDL_MOUSEMOTION_EXTRA = 0;\n"
            "int prefix_SDL_MOUSEWHEEL = 0;\n"
            "int SDL_BUTTON_LEFT_MASK = 0;\n"
            "int prefix_SDL_BUTTON_RIGHT = 0;\n"
            "auto state = SDL_GetMouseStateExtra;\n"
            "int main() { return 0; }\n"
        )

        self.assertEqual(detect_mouse_input(source), {
            "events": [],
            "buttons": [],
            "polled": False,
        })


if __name__ == "__main__":
    unittest.main()
