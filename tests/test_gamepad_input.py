import unittest

from fca.analysis.gamepad_input import detect_gamepad_input


class DetectGamepadInputTests(unittest.TestCase):
    def test_finds_sorted_unique_controller_buttons_axes_and_events(self):
        source = (
            "SDL_GameController *controller = SDL_GameControllerOpen(0);\n"
            "if (event.type == SDL_CONTROLLERBUTTONUP) {}\n"
            "if (event.type == SDL_CONTROLLERAXISMOTION) {}\n"
            "if (event.type == SDL_CONTROLLERBUTTONDOWN) {}\n"
            "if (event.type == SDL_CONTROLLERDEVICEREMOVED) {}\n"
            "if (event.type == SDL_CONTROLLERDEVICEADDED) {}\n"
            "if (event.type == SDL_CONTROLLERDEVICEREMAPPED) {}\n"
            "bool a = SDL_GameControllerGetButton(controller, SDL_CONTROLLER_BUTTON_A);\n"
            "bool b = SDL_GameControllerGetButton(controller, SDL_CONTROLLER_BUTTON_B);\n"
            "bool start = button == SDL_CONTROLLER_BUTTON_START;\n"
            "Sint16 x = SDL_GameControllerGetAxis(controller, SDL_CONTROLLER_AXIS_LEFTX);\n"
            "Sint16 y = SDL_GameControllerGetAxis(controller, SDL_CONTROLLER_AXIS_LEFTY);\n"
            "Sint16 trigger = SDL_GameControllerGetAxis(controller, "
            "SDL_CONTROLLER_AXIS_TRIGGERRIGHT);\n"
            "event.type = SDL_CONTROLLERBUTTONDOWN;\n"
            "button = SDL_CONTROLLER_BUTTON_A;\n"
            "axis = SDL_CONTROLLER_AXIS_LEFTX;\n"
        )

        result = detect_gamepad_input(source)

        self.assertEqual(result, {
            "api": "controller",
            "buttons": [
                "SDL_CONTROLLER_BUTTON_A",
                "SDL_CONTROLLER_BUTTON_B",
                "SDL_CONTROLLER_BUTTON_START",
            ],
            "axes": [
                "SDL_CONTROLLER_AXIS_LEFTX",
                "SDL_CONTROLLER_AXIS_LEFTY",
                "SDL_CONTROLLER_AXIS_TRIGGERRIGHT",
            ],
            "events": [
                "SDL_CONTROLLERAXISMOTION",
                "SDL_CONTROLLERBUTTONDOWN",
                "SDL_CONTROLLERBUTTONUP",
                "SDL_CONTROLLERDEVICEADDED",
                "SDL_CONTROLLERDEVICEREMAPPED",
                "SDL_CONTROLLERDEVICEREMOVED",
            ],
        })

    def test_distinguishes_joystick_and_combined_apis(self):
        joystick = (
            "SDL_Joystick *joystick = SDL_JoystickOpen(0);\n"
            "int pressed = SDL_JoystickGetButton(joystick, 0);\n"
            "if (event.type == SDL_JOYBUTTONDOWN) {}\n"
            "if (event.type == SDL_JOYHATMOTION) {}\n"
            "if (event.type == SDL_JOYAXISMOTION) {}\n"
            "if (event.type == SDL_JOYBALLMOTION) {}\n"
            "if (event.type == SDL_JOYDEVICEADDED) {}\n"
            "if (event.type == SDL_JOYDEVICEREMOVED) {}\n"
            "if (event.type == SDL_JOYBUTTONUP) {}\n"
        )

        joystick_result = detect_gamepad_input(joystick)
        combined_result = detect_gamepad_input(
            joystick + "SDL_GameControllerUpdate();\n"
        )

        self.assertEqual(joystick_result, {
            "api": "joystick",
            "buttons": [],
            "axes": [],
            "events": [
                "SDL_JOYAXISMOTION",
                "SDL_JOYBALLMOTION",
                "SDL_JOYBUTTONDOWN",
                "SDL_JOYBUTTONUP",
                "SDL_JOYDEVICEADDED",
                "SDL_JOYDEVICEREMOVED",
                "SDL_JOYHATMOTION",
            ],
        })
        self.assertEqual(combined_result["api"], "ambas")
        self.assertEqual(combined_result["events"], joystick_result["events"])

    def test_constants_and_initialization_flags_identify_their_apis(self):
        cases = (
            ("SDL_CONTROLLER_BUTTON_BACK", "controller"),
            ("SDL_CONTROLLER_AXIS_RIGHTX", "controller"),
            ("SDL_Init(SDL_INIT_GAMECONTROLLER);", "controller"),
            ("SDL_Init(SDL_INIT_JOYSTICK);", "joystick"),
            ("SDL_IsGameController(0);", "controller"),
            ("int unrelated = 0;", "ninguna"),
        )

        for source, expected in cases:
            with self.subTest(source=source):
                self.assertEqual(detect_gamepad_input(source)["api"], expected)

    def test_ignores_comments_and_c_or_cxx_literals(self):
        source = (
            "// SDL_GameControllerOpen SDL_CONTROLLER_BUTTON_A SDL_JOYBUTTONDOWN\n"
            "/* SDL_JoystickOpen SDL_CONTROLLER_AXIS_LEFTX\n"
            "   SDL_CONTROLLERBUTTONUP SDL_JOYAXISMOTION */\n"
            "const char *quoted = \"SDL_CONTROLLER_BUTTON_B SDL_JOYHATMOTION\";\n"
            "const char *escaped = \"\\\" SDL_CONTROLLERAXISMOTION\";\n"
            "const char *raw = R\"tag(SDL_GameControllerGetButton "
            "SDL_CONTROLLER_AXIS_RIGHTY SDL_JOYBUTTONUP)tag\";\n"
            "char quoted_character = 'A';\n"
            "int main() { return 0; }\n"
        )

        self.assertEqual(detect_gamepad_input(source), {
            "api": "ninguna",
            "buttons": [],
            "axes": [],
            "events": [],
        })

    def test_ignores_longer_identifiers_and_source_without_gamepad_input(self):
        source = (
            "int SDL_CONTROLLERBUTTONDOWN_EXTRA = 0;\n"
            "int prefix_SDL_CONTROLLERBUTTONUP = 0;\n"
            "int SDL_JOYAXISMOTION_EXTRA = 0;\n"
            "int prefix_SDL_JOYBUTTONDOWN = 0;\n"
            "int SDL_CONTROLLER_BUTTON = 0;\n"
            "int SDL_CONTROLLER_AXIS = 0;\n"
            "auto open = prefix_SDL_GameControllerOpen;\n"
            "auto close = prefix_SDL_JoystickClose;\n"
            "int main() { return 0; }\n"
        )

        self.assertEqual(detect_gamepad_input(source), {
            "api": "ninguna",
            "buttons": [],
            "axes": [],
            "events": [],
        })

    def test_detects_touch_sensor_and_battery_events(self):
        source = (
            "event.type = SDL_CONTROLLERTOUCHPADDOWN;\n"
            "event.type = SDL_CONTROLLERTOUCHPADMOTION;\n"
            "event.type = SDL_CONTROLLERTOUCHPADUP;\n"
            "event.type = SDL_CONTROLLERSENSORUPDATE;\n"
            "event.type = SDL_JOYBATTERYUPDATED;\n"
        )

        result = detect_gamepad_input(source)

        self.assertEqual(result["api"], "ambas")
        self.assertEqual(result["events"], [
            "SDL_CONTROLLERSENSORUPDATE",
            "SDL_CONTROLLERTOUCHPADDOWN",
            "SDL_CONTROLLERTOUCHPADMOTION",
            "SDL_CONTROLLERTOUCHPADUP",
            "SDL_JOYBATTERYUPDATED",
        ])

    def test_ignores_prefixed_cxx_literals_without_hiding_live_code(self):
        source = (
            'const char8_t *button = u8"SDL_CONTROLLER_BUTTON_B";\n'
            'const wchar_t *axis = LR"sdl(SDL_CONTROLLER_AXIS_RIGHTY)sdl";\n'
            'const char *event = u8R"sdl(SDL_JOYBUTTONUP)sdl";\n'
            "event.type = SDL_CONTROLLERBUTTONDOWN;\n"
        )

        self.assertEqual(detect_gamepad_input(source), {
            "api": "controller",
            "buttons": [],
            "axes": [],
            "events": ["SDL_CONTROLLERBUTTONDOWN"],
        })


if __name__ == "__main__":
    unittest.main()
