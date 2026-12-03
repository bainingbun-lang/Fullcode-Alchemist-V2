import unittest

from fca.rules.glsl_qualifiers import adapt_qualifiers


class AdaptQualifiersTests(unittest.TestCase):
    def test_adapts_vertex_attributes_and_varyings(self):
        source = (
            "#version 300 es\n"
            "attribute vec3 position;\n"
            "varying vec2 uv;\n"
            "void main() {}\n"
        )
        expected = (
            "#version 300 es\n"
            "in vec3 position;\n"
            "out vec2 uv;\n"
            "void main() {}\n"
        )

        adapted = adapt_qualifiers(source, "vertex")

        self.assertEqual(adapted, expected)
        self.assertEqual(adapt_qualifiers(adapted, "vertex"), adapted)

    def test_adapts_fragment_varyings_without_touching_other_qualifiers(self):
        source = (
            "#version 300 es\n"
            "varying vec4 color;\n"
            "attribute float weight;\n"
            "out vec4 frag_color;\n"
        )
        expected = (
            "#version 300 es\n"
            "in vec4 color;\n"
            "attribute float weight;\n"
            "out vec4 frag_color;\n"
        )

        self.assertEqual(adapt_qualifiers(source, "fragment"), expected)

    def test_requires_gles_300_and_a_supported_stage(self):
        declarations = "attribute vec3 position;\nvarying vec2 uv;\n"
        sources = (
            declarations,
            "#version 100\n" + declarations,
            "#version 300\n" + declarations,
            "#version 330 core\n" + declarations,
        )

        for source in sources:
            for stage in ("vertex", "fragment"):
                with self.subTest(source=source, stage=stage):
                    self.assertEqual(adapt_qualifiers(source, stage), source)

        source = "#version 300 es\n" + declarations
        self.assertEqual(adapt_qualifiers(source, "geometry"), source)

    def test_ignores_comments_strings_and_identifier_parts(self):
        preserved = (
            "#version 300 es\n"
            "// attribute vec3 position; varying vec2 uv;\n"
            "/* attribute vec3 normal; varying vec3 color; */\n"
            "const char *text = \"attribute varying\";\n"
            "float my_attribute;\n"
            "float attribute_weight;\n"
            "float prevarying;\n"
            "float varying_value;\n"
        )
        source = preserved + "attribute vec3 position;\nvarying vec2 uv;\n"
        expected = preserved + "in vec3 position;\nout vec2 uv;\n"

        self.assertEqual(adapt_qualifiers(source, "vertex"), expected)

    def test_ignores_version_directives_in_comments_and_strings(self):
        source = (
            "// #version 300 es\n"
            "/* #version 300 es */\n"
            "const char *version = \"#version 300 es\";\n"
            "attribute vec3 position;\n"
            "varying vec2 uv;\n"
        )

        self.assertEqual(adapt_qualifiers(source, "vertex"), source)

    def test_preserves_directive_spacing_and_crlf_endings(self):
        source = (
            "  # version 300 es\r\n"
            "\tattribute vec3 position;\r\n"
            "  varying vec2 uv;\r\n"
        )
        expected = (
            "  # version 300 es\r\n"
            "\tin vec3 position;\r\n"
            "  out vec2 uv;\r\n"
        )

        self.assertEqual(adapt_qualifiers(source, "vertex"), expected)


if __name__ == "__main__":
    unittest.main()
