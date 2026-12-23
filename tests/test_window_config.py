import unittest

from fca.analysis.window_config import detect_window_config


class DetectWindowConfigTests(unittest.TestCase):
    def test_reads_flags_size_and_landscape_orientation(self):
        result = detect_window_config(
            'SDL_Window *w = SDL_CreateWindow("Demo", SDL_WINDOWPOS_CENTERED, SDL_WINDOWPOS_CENTERED,'
            " 800, 600, SDL_WINDOW_OPENGL | SDL_WINDOW_RESIZABLE | SDL_WINDOW_ALLOW_HIGHDPI);\n"
        )
        self.assertEqual(result["flags"], ["SDL_WINDOW_ALLOW_HIGHDPI", "SDL_WINDOW_OPENGL", "SDL_WINDOW_RESIZABLE"])
        self.assertEqual(result["size"], (800, 600))
        self.assertEqual(result["orientation"], "landscape")

    def test_reads_portrait_orientation(self):
        result = detect_window_config("SDL_CreateWindow(\"t\", 0, 0, 480, 800, 0);")
        self.assertEqual(result["size"], (480, 800))
        self.assertEqual(result["orientation"], "portrait")

    def test_fullscreen_and_fullscreen_desktop_are_distinct(self):
        self.assertEqual(detect_window_config("flags = SDL_WINDOW_FULLSCREEN;")["flags"], ["SDL_WINDOW_FULLSCREEN"])
        self.assertEqual(
            detect_window_config("flags = SDL_WINDOW_FULLSCREEN_DESKTOP;")["flags"], ["SDL_WINDOW_FULLSCREEN_DESKTOP"]
        )

    def test_without_literal_size_there_is_no_orientation(self):
        result = detect_window_config("SDL_CreateWindow(title, x, y, width, height, SDL_WINDOW_OPENGL);")
        self.assertIsNone(result["size"])
        self.assertIsNone(result["orientation"])
        self.assertEqual(result["flags"], ["SDL_WINDOW_OPENGL"])

    def test_square_window_has_no_orientation(self):
        result = detect_window_config("SDL_CreateWindow(\"t\", 0, 0, 512, 512, 0);")
        self.assertEqual(result["size"], (512, 512))
        self.assertIsNone(result["orientation"])

    def test_uses_the_first_call_with_literal_size(self):
        result = detect_window_config(
            "SDL_CreateWindow(t, 0, 0, w, h, 0);\nSDL_CreateWindow(\"a\", 0, 0, 320, 240, 0);\nSDL_CreateWindow(\"b\", 0, 0, 1, 2, 0);\n"
        )
        self.assertEqual(result["size"], (320, 240))

    def test_ignores_comments_and_strings(self):
        result = detect_window_config(
            "// SDL_CreateWindow(\"t\", 0, 0, 1, 2, SDL_WINDOW_OPENGL);\n"
            "/* SDL_WINDOW_RESIZABLE */\n"
            "const char *s = \"SDL_WINDOW_FULLSCREEN\";\n"
        )
        self.assertEqual(result, {"flags": [], "size": None, "orientation": None})

    def test_ignores_lookalike_names(self):
        result = detect_window_config("MY_SDL_CreateWindow(a, 0, 0, 1, 2, 3); x = MY_SDL_WINDOW_OPENGL; SDL_WINDOW_OPENGLX;")
        self.assertEqual(result, {"flags": [], "size": None, "orientation": None})

    def test_empty_source(self):
        self.assertEqual(detect_window_config(""), {"flags": [], "size": None, "orientation": None})


if __name__ == "__main__":
    unittest.main()
