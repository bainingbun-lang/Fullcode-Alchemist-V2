import unittest

from fca.analysis.windows_input import detect_windows_input


class DetectWindowsInputTests(unittest.TestCase):
    def test_finds_sorted_unique_functions_and_buttons_for_both_apis(self):
        source = (
            "SHORT left = GetAsyncKeyState(VK_LEFT);\n"
            "DWORD result = XInputSetState(0, &vibration);\n"
            "HRESULT created = DirectInput8Create(instance, DIRECTINPUT_VERSION, "
            "IID_IDirectInput8, &input, nullptr);\n"
            "result = XInputGetState(0, &state);\n"
            "bool a = state.Gamepad.wButtons & XINPUT_GAMEPAD_A;\n"
            "bool left = state.Gamepad.wButtons & XINPUT_GAMEPAD_DPAD_LEFT;\n"
            "bool right = state.Gamepad.wButtons & XINPUT_GAMEPAD_RIGHT_SHOULDER;\n"
            "bool shoulder = state.Gamepad.wButtons & XINPUT_GAMEPAD_LEFT_SHOULDER;\n"
            "result = XInputGetState(0, &state);\n"
            "a = state.Gamepad.wButtons & XINPUT_GAMEPAD_A;\n"
        )

        self.assertEqual(detect_windows_input(source), {
            "api": "ambas",
            "functions": [
                "DirectInput8Create",
                "GetAsyncKeyState",
                "XInputGetState",
                "XInputSetState",
            ],
            "buttons": [
                "XINPUT_GAMEPAD_A",
                "XINPUT_GAMEPAD_DPAD_LEFT",
                "XINPUT_GAMEPAD_LEFT_SHOULDER",
                "XINPUT_GAMEPAD_RIGHT_SHOULDER",
            ],
        })

    def test_classifies_each_function_and_xinput_buttons(self):
        cases = (
            ("XInputGetState(0, &state);", "xinput"),
            ("XInputSetState(0, &vibration);", "xinput"),
            ("DirectInput8Create();", "directinput"),
            ("GetAsyncKeyState(VK_ESCAPE);", "directinput"),
            ("button = XINPUT_GAMEPAD_START;", "xinput"),
            ("int unrelated = 0;", "ninguna"),
        )

        for source, expected in cases:
            with self.subTest(source=source):
                self.assertEqual(detect_windows_input(source)["api"], expected)

    def test_ignores_comments_and_c_or_cxx_literals(self):
        source = (
            "// XInputGetState DirectInput8Create XINPUT_GAMEPAD_A\n"
            "/* XInputSetState GetAsyncKeyState XINPUT_GAMEPAD_B */\n"
            "const char *quoted = \"XInputGetState XINPUT_GAMEPAD_START\";\n"
            "const char *escaped = \"\\\" DirectInput8Create\";\n"
            "const char *raw = R\"input(XInputSetState GetAsyncKeyState "
            "XINPUT_GAMEPAD_BACK)input\";\n"
            "const wchar_t *wide = LR\"input(XINPUT_GAMEPAD_Y)input\";\n"
            "char initial = 'X';\n"
        )

        self.assertEqual(detect_windows_input(source), {
            "api": "ninguna",
            "functions": [],
            "buttons": [],
        })

    def test_ignores_longer_identifiers_and_incomplete_button_names(self):
        source = (
            "int XInputGetStateExtra = 0;\n"
            "int prefix_XInputSetState = 0;\n"
            "int DirectInput8CreateEx = 0;\n"
            "int prefix_GetAsyncKeyState = 0;\n"
            "int prefix_XINPUT_GAMEPAD_A = 0;\n"
            "int XINPUT_GAMEPAD = 0;\n"
            "int xinput_gamepad_a = 0;\n"
        )

        self.assertEqual(detect_windows_input(source), {
            "api": "ninguna",
            "functions": [],
            "buttons": [],
        })

    def test_empty_source_has_no_windows_input(self):
        self.assertEqual(detect_windows_input(""), {
            "api": "ninguna",
            "functions": [],
            "buttons": [],
        })


if __name__ == "__main__":
    unittest.main()
