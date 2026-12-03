import unittest

from fca.analysis.timers import detect_timers


class DetectTimersTests(unittest.TestCase):
    def test_lists_apis_in_a_fixed_order(self):
        source = (
            "usleep(10); clock_gettime(CLOCK_MONOTONIC, &t); Sleep(5);\n"
            "auto now = std::chrono::steady_clock::now();\n"
            "SDL_Delay(1); SDL_AddTimer(1, cb, 0); SDL_GetPerformanceCounter(); SDL_GetTicks();\n"
            "QueryPerformanceCounter(&c);\n"
        )
        self.assertEqual(
            detect_timers(source)["apis"],
            [
                "SDL_GetTicks",
                "SDL_GetPerformanceCounter",
                "SDL_AddTimer",
                "SDL_Delay",
                "std::chrono",
                "QueryPerformanceCounter",
                "Sleep",
                "usleep",
                "clock_gettime",
            ],
        )

    def test_detects_fixed_step_next_to_delay_or_ticks(self):
        for line in (
            "SDL_Delay(16);",
            "SDL_Delay(1000 / 60);",
            "if (SDL_GetTicks() - last < 16.6) {}",
            "SDL_Delay(16.6f);",
            "SDL_Delay(1000.0/60.0);",
        ):
            with self.subTest(line=line):
                self.assertTrue(detect_timers(line)["uses_fixed_step"])

    def test_fixed_step_needs_the_literal_and_the_clock_call_together(self):
        self.assertFalse(detect_timers("int frames = 16;\nSDL_Delay(delay);\n")["uses_fixed_step"])
        self.assertFalse(detect_timers("SDL_Delay(160);")["uses_fixed_step"])
        self.assertFalse(detect_timers("SDL_Delay(116);")["uses_fixed_step"])
        self.assertFalse(detect_timers("SDL_Delay(0x16);")["uses_fixed_step"])
        self.assertFalse(detect_timers("usleep(16);")["uses_fixed_step"])

    def test_ignores_comments_and_strings(self):
        source = "// SDL_Delay(16);\n/* usleep(1) */\nconst char *s = \"Sleep( SDL_GetTicks\";\n"
        self.assertEqual(detect_timers(source), {"apis": [], "uses_fixed_step": False})

    def test_ignores_lookalike_names(self):
        source = "MySleep(1); obj.Sleep(2); my_usleep(3); SDL_GetTicks64(); xstd::chrono; SDL_DelayX(4);"
        self.assertEqual(detect_timers(source), {"apis": [], "uses_fixed_step": False})

    def test_empty_source(self):
        self.assertEqual(detect_timers(""), {"apis": [], "uses_fixed_step": False})


if __name__ == "__main__":
    unittest.main()
