import unittest

from fca.build.android import _activity_source, _button_line, _safe_target_name


class AndroidBuildTests(unittest.TestCase):
    def test_activity_sends_android_keys_and_releases_them(self):
        source = _activity_source("org.fca.game.game_sample", {"LEFT", "RIGHT", "ESCAPE"})
        self.assertIn("KeyEvent.KEYCODE_DPAD_LEFT", source)
        self.assertIn("KeyEvent.KEYCODE_DPAD_RIGHT", source)
        self.assertIn("KeyEvent.KEYCODE_ESCAPE", source)
        self.assertIn("MotionEvent.ACTION_CANCEL", source)
        self.assertIn("onPause()", source)
        self.assertIn("if (!focus) releaseAll()", source)
        self.assertIn("onNativeKeyDown(key)", source)
        self.assertIn("onNativeKeyUp(key)", source)

    def test_controls_are_created_only_for_detected_profile(self):
        source = _activity_source("org.fca.game.game_sample", {"LEFT"})
        self.assertIn('addButton("LEFT"', source)
        self.assertNotIn('addButton("RIGHT"', source)
        self.assertNotIn('addButton("ESC"', source)

    def test_known_control_positions(self):
        self.assertIn("Gravity.BOTTOM | Gravity.LEFT, 20, 20", _button_line("LEFT"))
        self.assertIn("Gravity.BOTTOM | Gravity.RIGHT, 20, 20", _button_line("ESCAPE"))

    def test_target_name_cannot_escape_output(self):
        self.assertTrue(_safe_target_name("basic-c-sdl-game"))
        self.assertFalse(_safe_target_name("../outside"))
        self.assertFalse(_safe_target_name("bad/name"))


if __name__ == "__main__":
    unittest.main()
