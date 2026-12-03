import unittest

from fca.analysis.sensors import detect_sensors


class DetectSensorsTests(unittest.TestCase):
    def test_finds_sorted_unique_sensor_kinds_and_calls(self):
        source = (
            "int count = SDL_NumSensors();\n"
            "SDL_Sensor *sensor = SDL_SensorOpen(0);\n"
            "SDL_SensorGetData(sensor, values, 3);\n"
            "SDL_SensorType kind = SDL_SENSOR_GYRO_R;\n"
            "kind = SDL_SENSOR_ACCEL_L;\n"
            "kind = SDL_SENSOR_ACCEL;\n"
            "kind = SDL_SENSOR_GYRO;\n"
            "kind = SDL_SENSOR_ACCEL_R;\n"
            "kind = SDL_SENSOR_GYRO_L;\n"
            "SDL_NumSensors();\n"
            "kind = SDL_SENSOR_ACCEL;\n"
        )

        self.assertEqual(detect_sensors(source), {
            "uses_sensors": True,
            "kinds": [
                "SDL_SENSOR_ACCEL",
                "SDL_SENSOR_ACCEL_L",
                "SDL_SENSOR_ACCEL_R",
                "SDL_SENSOR_GYRO",
                "SDL_SENSOR_GYRO_L",
                "SDL_SENSOR_GYRO_R",
            ],
            "calls": [
                "SDL_NumSensors",
                "SDL_SensorGetData",
                "SDL_SensorOpen",
            ],
        })

    def test_each_supported_kind_enables_sensor_usage_without_calls(self):
        for kind in (
            "SDL_SENSOR_ACCEL",
            "SDL_SENSOR_GYRO",
            "SDL_SENSOR_ACCEL_L",
            "SDL_SENSOR_GYRO_L",
            "SDL_SENSOR_ACCEL_R",
            "SDL_SENSOR_GYRO_R",
        ):
            with self.subTest(kind=kind):
                self.assertEqual(detect_sensors(f"kind = {kind};\n"), {
                    "uses_sensors": True,
                    "kinds": [kind],
                    "calls": [],
                })

    def test_each_supported_call_enables_sensor_usage_without_kinds(self):
        for function in ("SDL_NumSensors", "SDL_SensorOpen", "SDL_SensorGetData"):
            with self.subTest(function=function):
                self.assertEqual(detect_sensors(f"{function} ();\n"), {
                    "uses_sensors": True,
                    "kinds": [],
                    "calls": [function],
                })

    def test_ignores_comments_and_c_or_cxx_literals(self):
        source = (
            "// SDL_SENSOR_ACCEL SDL_NumSensors()\n"
            "/* SDL_SENSOR_GYRO SDL_SensorOpen(0);\n"
            "   SDL_SENSOR_ACCEL_R SDL_SensorGetData(sensor, data, 3); */\n"
            "const char *quoted = \"SDL_SENSOR_GYRO_R SDL_NumSensors()\";\n"
            "const char *escaped = \"\\\" SDL_SENSOR_ACCEL_L\";\n"
            "const char *raw = R\"sensor(SDL_SENSOR_ACCEL "
            "SDL_SensorOpen(0))sensor\";\n"
            "const wchar_t *wide = LR\"sensor(SDL_SENSOR_GYRO "
            "SDL_SensorGetData(sensor, data, 3))sensor\";\n"
            "char initial = 'S';\n"
        )

        self.assertEqual(detect_sensors(source), {
            "uses_sensors": False,
            "kinds": [],
            "calls": [],
        })

    def test_ignores_longer_identifiers_non_calls_and_unsupported_kinds(self):
        source = (
            "int SDL_SENSOR_ACCEL_EXTRA = 0;\n"
            "int prefix_SDL_SENSOR_GYRO = 0;\n"
            "int SDL_SENSOR_ACCEL_LEFT = 0;\n"
            "int SDL_SENSOR_UNKNOWN = 0;\n"
            "int SDL_SENSOR_INVALID = 0;\n"
            "int SDL_SENSOR_COUNT = 0;\n"
            "int SDL_NumSensorsExtra();\n"
            "int prefix_SDL_SensorOpen();\n"
            "auto count = SDL_NumSensors;\n"
            "auto open = SDL_SensorOpenExtra;\n"
            "auto read = SDL_SensorGetData2();\n"
        )

        self.assertEqual(detect_sensors(source), {
            "uses_sensors": False,
            "kinds": [],
            "calls": [],
        })

    def test_empty_and_unrelated_sources_have_no_detections(self):
        expected = {"uses_sensors": False, "kinds": [], "calls": []}

        self.assertEqual(detect_sensors(""), expected)
        self.assertEqual(detect_sensors("int main() { return 0; }\n"), expected)


if __name__ == "__main__":
    unittest.main()
