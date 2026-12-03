import unittest

from fca.analysis.pygame_detect import detect_pygame


class DetectPygameTests(unittest.TestCase):
    def test_reads_display_events_and_mixer(self):
        result = detect_pygame(
            "import pygame\n"
            "screen = pygame.display.set_mode((800, 600))\n"
            "pygame.mixer.init()\n"
            "for event in pygame.event.get():\n"
            "    if event.type == pygame.QUIT: pass\n"
            "    if event.type == pygame.KEYDOWN: pass\n"
        )
        self.assertTrue(result["uses_pygame"])
        self.assertEqual(result["display_size"], (800, 600))
        self.assertEqual(result["events"], ["pygame.KEYDOWN", "pygame.QUIT"])
        self.assertTrue(result["uses_mixer"])

    def test_follows_import_aliases(self):
        result = detect_pygame("import pygame as pg\npg.display.set_mode([320, 200], pg.FULLSCREEN)\npg.MOUSEBUTTONDOWN\n")
        self.assertTrue(result["uses_pygame"])
        self.assertEqual(result["display_size"], (320, 200))
        self.assertEqual(result["events"], ["pygame.MOUSEBUTTONDOWN"])

    def test_reads_locals_imports_and_mixer_imports(self):
        result = detect_pygame("from pygame.locals import *\nfrom pygame import mixer\nx = KEYUP\n")
        self.assertTrue(result["uses_pygame"])
        self.assertEqual(result["events"], ["pygame.KEYUP"])
        self.assertTrue(result["uses_mixer"])

    def test_takes_the_first_literal_display_size(self):
        result = detect_pygame(
            "import pygame\nsize = (1, 2)\npygame.display.set_mode(size)\npygame.display.set_mode((640, 480))\npygame.display.set_mode((1, 1))\n"
        )
        self.assertEqual(result["display_size"], (640, 480))

    def test_ignores_comments_and_strings(self):
        result = detect_pygame(
            "# import pygame\n"
            "text = 'import pygame; pygame.QUIT pygame.mixer'\n"
            "doc = \"\"\"pygame.display.set_mode((9, 9))\"\"\"\n"
        )
        self.assertFalse(result["uses_pygame"])
        self.assertEqual(result, {"uses_pygame": False, "display_size": None, "events": [], "uses_mixer": False})

    def test_ignores_lookalike_modules(self):
        for source in ("import pygame_gui\nxpygame.QUIT\n", "import mypygame\n", "from pygamex import mixer\n"):
            with self.subTest(source=source):
                self.assertFalse(detect_pygame(source)["uses_pygame"])

    def test_events_need_the_pygame_prefix(self):
        result = detect_pygame("import pygame\nother.QUIT\nQUIT = 1\n")
        self.assertEqual(result["events"], [])
        self.assertFalse(result["uses_mixer"])

    def test_empty_source(self):
        self.assertFalse(detect_pygame("")["uses_pygame"])


if __name__ == "__main__":
    unittest.main()
