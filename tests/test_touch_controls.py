import unittest

from fca.build.android import _activity_source, _assets_cwd_source, _button_description, _button_line
from test_android_profile import attempt, cmake

ALL = {"LEFT", "RIGHT", "UP", "DOWN", "SPACE", "RETURN", "ESCAPE"}
READY = "Required Android build input does not exist"


class ControlTests(unittest.TestCase):
    def test_every_supported_key_sends_its_android_key_code(self):
        source = _activity_source("org.fca.game.demo", ALL)
        for code in ("DPAD_LEFT", "DPAD_RIGHT", "DPAD_UP", "DPAD_DOWN", "SPACE", "ENTER", "ESCAPE"):
            self.assertIn(f"KeyEvent.KEYCODE_{code}", source)

    def test_two_key_layout_is_the_verified_one(self):
        keys = {"LEFT", "RIGHT", "ESCAPE"}
        self.assertIn("Gravity.LEFT, 20, 20", _button_line("LEFT", keys))
        self.assertIn("Gravity.LEFT, 96, 20", _button_line("RIGHT", keys))
        self.assertIn("Gravity.RIGHT, 20, 20", _button_line("ESCAPE", keys))

    def test_vertical_keys_open_a_cross_layout(self):
        self.assertIn("Gravity.LEFT, 172, 20", _button_line("RIGHT", ALL))
        self.assertIn("Gravity.LEFT, 96, 20", _button_line("DOWN", ALL))
        self.assertIn("Gravity.LEFT, 96, 84", _button_line("UP", ALL))

    def test_action_buttons_sit_on_the_right(self):
        self.assertIn("Gravity.RIGHT, 20, 84", _button_line("SPACE", ALL))
        self.assertIn("Gravity.RIGHT, 96, 20", _button_line("RETURN", ALL))

    def test_only_detected_keys_get_buttons(self):
        source = _activity_source("org.fca.game.demo", {"UP"})
        self.assertIn('addButton("UP"', source)
        for label in ("LEFT", "RIGHT", "DOWN", "SPACE", "ENTER", "ESC"):
            self.assertNotIn(f'addButton("{label}"', source)

    def test_descriptions_list_side_offset_and_size(self):
        self.assertEqual(_button_description("UP", ALL), "left=96dp,bottom=84dp,size=68x56dp")
        self.assertEqual(_button_description("SPACE", ALL), "right=20dp,bottom=84dp,size=68x56dp")

    def test_no_two_buttons_overlap_in_the_full_layout(self):
        import re
        seen = set()
        for key in ALL:
            side, x, y = re.fullmatch(r"(\w+)=(\d+)dp,bottom=(\d+)dp,size=68x56dp", _button_description(key, ALL)).groups()
            self.assertNotIn((side, x, y), seen)
            seen.add((side, x, y))
        self.assertEqual(len(seen), len(ALL))


class SupportedKeysTests(unittest.TestCase):
    def test_arrow_and_action_keys_pass_the_gate_without_the_ignore_option(self):
        source = "int main() { int k = SDLK_UP + SDLK_DOWN + SDLK_SPACE + SDLK_RETURN; return k; }\n"
        message = attempt({"CMakeLists.txt": cmake("main.cpp"), "main.cpp": source})
        self.assertTrue(message.startswith(READY), message)


class AssetsCwdTests(unittest.TestCase):
    def test_constructor_changes_to_the_data_folder(self):
        source = _assets_cwd_source("GAME_DATA")
        self.assertIn("__attribute__((constructor))", source)
        self.assertIn('getenv("GAME_DATA")', source)
        self.assertIn("chdir(folder)", source)

    def test_a_subfolder_is_created_before_entering_it(self):
        source = _assets_cwd_source("GAME_DATA", "bin")
        self.assertIn('"%s/bin"', source)
        self.assertLess(source.index("mkdir(path"), source.index("chdir(path)"))
        self.assertNotIn("chdir(folder)", source)

    def test_the_default_enters_the_data_folder_itself(self):
        source = _assets_cwd_source("GAME_DATA")
        self.assertIn("chdir(folder)", source)
        self.assertNotIn("mkdir", source)

    def test_relative_paths_are_opened_from_the_filesystem_first(self):
        source = _assets_cwd_source("GAME_DATA")
        self.assertIn("SDL_RWFromFile(const char *file", source)
        self.assertLess(source.index("fopen(file, mode)"), source.index("RTLD_NEXT"))

    def test_working_folder_name_is_validated(self):
        from pathlib import Path
        files = {"CMakeLists.txt": cmake("main.cpp"), "main.cpp": "int main() { return 0; }\n"}
        for name in ("../x", "a/b", "a b"):
            message = attempt(files, assets_dir=Path("/tmp"), assets_env="DATA", assets_cwd=name)
            self.assertIn("Invalid working folder name", message)

    def test_options_need_a_data_folder(self):
        files = {"CMakeLists.txt": cmake("main.cpp"), "main.cpp": "int main() { return 0; }\n"}
        self.assertIn("need --assets-dir", attempt(files, assets_cwd="."))
        self.assertIn("need --assets-dir", attempt(files, assets_as="assets"))

    def test_folder_name_is_validated(self):
        from pathlib import Path
        files = {"CMakeLists.txt": cmake("main.cpp"), "main.cpp": "int main() { return 0; }\n"}
        message = attempt(files, assets_dir=Path("/tmp"), assets_env="DATA", assets_as="../x")
        self.assertIn("Invalid assets folder name", message)


if __name__ == "__main__":
    unittest.main()
