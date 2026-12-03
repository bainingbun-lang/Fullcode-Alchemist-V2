import unittest

from fca.rules.gl_context import map_gl_attributes


class MapGlAttributesTests(unittest.TestCase):
    def test_maps_desktop_context_to_es2_and_preserves_other_attributes(self):
        source = (
            "SDL_GL_SetAttribute(SDL_GL_CONTEXT_MAJOR_VERSION, 3);\n"
            "SDL_GL_SetAttribute(SDL_GL_CONTEXT_MINOR_VERSION, 3);\n"
            "SDL_GL_SetAttribute(SDL_GL_CONTEXT_PROFILE_MASK, SDL_GL_CONTEXT_PROFILE_CORE);\n"
            "SDL_GL_SetAttribute(SDL_GL_DEPTH_SIZE, 24);\n"
            "SDL_GL_SetAttribute(SDL_GL_DOUBLEBUFFER, 1);\n"
            "SDL_GL_SetAttribute(SDL_GL_STENCIL_SIZE, 8);\n"
        )
        expected = (
            "SDL_GL_SetAttribute(SDL_GL_CONTEXT_MAJOR_VERSION, 2);\n"
            "SDL_GL_SetAttribute(SDL_GL_CONTEXT_MINOR_VERSION, 0);\n"
            "SDL_GL_SetAttribute(SDL_GL_DEPTH_SIZE, 24);\n"
            "SDL_GL_SetAttribute(SDL_GL_DOUBLEBUFFER, 1);\n"
            "SDL_GL_SetAttribute(SDL_GL_STENCIL_SIZE, 8);\n"
        )
        core_call = (
            "SDL_GL_SetAttribute(SDL_GL_CONTEXT_PROFILE_MASK, "
            "SDL_GL_CONTEXT_PROFILE_CORE);"
        )

        result = map_gl_attributes(source)

        self.assertEqual(result, {
            "es_major": 2,
            "es_minor": 0,
            "removed": [core_call],
            "source": expected,
        })
        self.assertEqual(map_gl_attributes(expected), {
            "es_major": 2,
            "es_minor": 0,
            "removed": [],
            "source": expected,
        })

    def test_supports_cxx_spacing_multiline_calls_and_crlf(self):
        source = (
            "  SDL_GL_SetAttribute( SDL_GL_CONTEXT_MAJOR_VERSION, major_version );\r\n"
            "SDL_GL_SetAttribute(\r\n"
            "    SDL_GL_CONTEXT_MINOR_VERSION,\r\n"
            "    3\r\n"
            ");\r\n"
            "\tSDL_GL_SetAttribute(\r\n"
            "\t    SDL_GL_CONTEXT_PROFILE_MASK,\r\n"
            "\t    SDL_GL_CONTEXT_PROFILE_CORE\r\n"
            "\t);\r\n"
            "SDL_GL_SetAttribute(SDL_GL_DOUBLEBUFFER, enabled);\r\n"
        )
        expected = (
            "  SDL_GL_SetAttribute( SDL_GL_CONTEXT_MAJOR_VERSION, 2 );\r\n"
            "SDL_GL_SetAttribute(\r\n"
            "    SDL_GL_CONTEXT_MINOR_VERSION,\r\n"
            "    0\r\n"
            ");\r\n"
            "SDL_GL_SetAttribute(SDL_GL_DOUBLEBUFFER, enabled);\r\n"
        )

        result = map_gl_attributes(source)

        self.assertEqual(result["source"], expected)
        self.assertEqual(result["removed"], [
            "SDL_GL_SetAttribute(\r\n"
            "\t    SDL_GL_CONTEXT_PROFILE_MASK,\r\n"
            "\t    SDL_GL_CONTEXT_PROFILE_CORE\r\n"
            "\t);"
        ])

    def test_ignores_calls_in_comments_and_c_or_cxx_literals(self):
        non_code = (
            "// SDL_GL_SetAttribute(SDL_GL_CONTEXT_MAJOR_VERSION, 4);\n"
            "/* SDL_GL_SetAttribute(SDL_GL_CONTEXT_PROFILE_MASK, "
            "SDL_GL_CONTEXT_PROFILE_CORE); */\n"
            "const char *c_text = \"SDL_GL_SetAttribute(SDL_GL_CONTEXT_MINOR_VERSION, 6);\";\n"
            "const char *cpp_text = R\"tag("
            "SDL_GL_SetAttribute(SDL_GL_CONTEXT_MAJOR_VERSION, 5);"
            ")tag\";\n"
        )
        source = non_code + "SDL_GL_SetAttribute(SDL_GL_CONTEXT_MAJOR_VERSION, 3);\n"

        result = map_gl_attributes(source)

        self.assertEqual(result["removed"], [])
        self.assertEqual(
            result["source"],
            non_code + "SDL_GL_SetAttribute(SDL_GL_CONTEXT_MAJOR_VERSION, 2);\n",
        )

    def test_preserves_es_compatibility_and_unrelated_context_settings(self):
        source = (
            "SDL_GL_SetAttribute(SDL_GL_CONTEXT_PROFILE_MASK, SDL_GL_CONTEXT_PROFILE_ES);\n"
            "SDL_GL_SetAttribute(SDL_GL_CONTEXT_PROFILE_MASK, "
            "SDL_GL_CONTEXT_PROFILE_COMPATIBILITY);\n"
            "SDL_GL_SetAttribute(SDL_GL_CONTEXT_FLAGS, SDL_GL_CONTEXT_DEBUG_FLAG);\n"
            "SDL_GL_SetAttribute(SDL_GL_RED_SIZE, 8);\n"
        )

        self.assertEqual(map_gl_attributes(source), {
            "es_major": 2,
            "es_minor": 0,
            "removed": [],
            "source": source,
        })

    def test_removes_multiple_core_calls_without_disturbing_same_line_code(self):
        first = "SDL_GL_SetAttribute(SDL_GL_CONTEXT_PROFILE_MASK, SDL_GL_CONTEXT_PROFILE_CORE);"
        second = "SDL_GL_SetAttribute(SDL_GL_CONTEXT_PROFILE_MASK,SDL_GL_CONTEXT_PROFILE_CORE);"
        source = (
            f"{first}\n"
            "int before = 1;\n"
            f"{second} int after = 2;\n"
        )
        expected = "int before = 1;\n int after = 2;\n"

        result = map_gl_attributes(source)

        self.assertEqual(result["removed"], [first, second])
        self.assertEqual(result["source"], expected)

    def test_maps_source_without_context_calls_unchanged(self):
        source = "int main() { return 0; }\n"

        self.assertEqual(map_gl_attributes(source), {
            "es_major": 2,
            "es_minor": 0,
            "removed": [],
            "source": source,
        })


if __name__ == "__main__":
    unittest.main()
