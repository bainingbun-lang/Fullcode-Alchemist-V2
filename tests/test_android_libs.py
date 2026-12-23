import unittest

from fca.rules.android_libs import map_link_libraries


class MapLinkLibrariesTests(unittest.TestCase):
    def test_translates_each_desktop_gl_library_to_gles2_and_egl(self):
        for library in ("GL", "OpenGL", "opengl32", "GLEW"):
            with self.subTest(library=library):
                self.assertEqual(
                    map_link_libraries([library]),
                    {"android": ["GLESv2", "EGL"], "dropped": []},
                )

    def test_drops_sdl2main_and_preserves_other_libraries(self):
        libs = ["m", "GL", "SDL2main", "dl", "log", "SDL2", "custom"]

        self.assertEqual(
            map_link_libraries(libs),
            {
                "android": ["m", "GLESv2", "EGL", "dl", "log", "SDL2", "custom"],
                "dropped": ["SDL2main"],
            },
        )

    def test_deduplicates_in_first_use_order_without_mutating_input(self):
        libs = ["OpenGL", "custom", "opengl32", "custom", "GLESv2", "GLEW", "m", "m"]
        original = libs.copy()
        expected = {
            "android": ["GLESv2", "EGL", "custom", "m"],
            "dropped": [],
        }

        self.assertEqual(map_link_libraries(libs), expected)
        self.assertEqual(map_link_libraries(libs), expected)
        self.assertEqual(libs, original)

    def test_preserves_case_sensitive_names_and_dropped_input_order(self):
        libs = ["gl", "SDL2main", "OpenGL32", "SDL2main", "SDL2MAIN"]

        self.assertEqual(
            map_link_libraries(libs),
            {
                "android": ["gl", "OpenGL32", "SDL2MAIN"],
                "dropped": ["SDL2main", "SDL2main"],
            },
        )

    def test_maps_an_empty_list(self):
        self.assertEqual(
            map_link_libraries([]),
            {"android": [], "dropped": []},
        )


if __name__ == "__main__":
    unittest.main()
