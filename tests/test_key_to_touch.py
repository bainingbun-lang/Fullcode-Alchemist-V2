import unittest

from fca.rules.key_to_touch import map_keys_to_controls


class MapKeysToControlsTests(unittest.TestCase):
    def test_maps_special_keys_to_regions_in_layout_order(self):
        keys = ["ESCAPE", "RETURN", "DOWN", "SPACE", "UP", "RIGHT", "LEFT"]

        self.assertEqual(map_keys_to_controls(keys), [
            {"key": "LEFT", "label": "LEFT", "region": "izquierda", "order": 0},
            {"key": "RIGHT", "label": "RIGHT", "region": "derecha", "order": 1},
            {"key": "UP", "label": "UP", "region": "arriba", "order": 2},
            {"key": "DOWN", "label": "DOWN", "region": "abajo", "order": 3},
            {"key": "SPACE", "label": "SPACE", "region": "accion", "order": 4},
            {"key": "RETURN", "label": "RETURN", "region": "accion", "order": 5},
            {"key": "ESCAPE", "label": "ESCAPE", "region": "salir", "order": 6},
        ])

    def test_maps_ascii_letters_to_sorted_action_controls(self):
        self.assertEqual(map_keys_to_controls(["Z", "A", "M"]), [
            {"key": "A", "label": "A", "region": "accion", "order": 0},
            {"key": "M", "label": "M", "region": "accion", "order": 1},
            {"key": "Z", "label": "Z", "region": "accion", "order": 2},
        ])

    def test_deduplicates_without_mutating_input_or_depending_on_input_order(self):
        keys = ["B", "LEFT", "A", "LEFT", "B", "ESCAPE", "A"]
        original = keys.copy()

        result = map_keys_to_controls(keys)

        self.assertEqual(result, map_keys_to_controls(list(reversed(keys))))
        self.assertEqual(keys, original)
        self.assertEqual([control["key"] for control in result], [
            "LEFT", "A", "B", "ESCAPE",
        ])
        self.assertEqual([control["order"] for control in result], [0, 1, 2, 3])

    def test_ignores_unsupported_keys_and_near_misses(self):
        keys = [
            "",
            "1",
            "AA",
            "A1",
            "DOWNWARD",
            "ESCAPE_NOW",
            "LEFT ",
            "LEFT_EXTRA",
            "RETURNING",
            "SDLK_LEFT",
            "SPACE2",
            "left",
            "a",
            "É",
        ]

        self.assertEqual(map_keys_to_controls(keys), [])
        self.assertEqual(map_keys_to_controls([]), [])


if __name__ == "__main__":
    unittest.main()
