import unittest

from fca.rules.glsl_outputs import adapt_fragment_output


class AdaptFragmentOutputTests(unittest.TestCase):
    def test_declares_an_output_after_precision_and_replaces_every_use(self):
        source = (
            "#version 300 es\n"
            "precision mediump float;\n"
            "uniform vec4 tint;\n"
            "void main() {\n"
            "    gl_FragColor = tint;\n"
            "    gl_FragColor.rgb *= gl_FragColor.a;\n"
            "}\n"
        )
        expected = (
            "#version 300 es\n"
            "precision mediump float;\n"
            "out vec4 fragColor;\n"
            "uniform vec4 tint;\n"
            "void main() {\n"
            "    fragColor = tint;\n"
            "    fragColor.rgb *= fragColor.a;\n"
            "}\n"
        )

        adapted = adapt_fragment_output(source)

        self.assertEqual(adapted, expected)
        self.assertEqual(adapt_fragment_output(adapted), adapted)

    def test_declares_an_output_after_version_when_precision_is_absent(self):
        source = "#version 300 es\nvoid main() { gl_FragColor = vec4(1.0); }\n"
        expected = (
            "#version 300 es\n"
            "out vec4 fragColor;\n"
            "void main() { fragColor = vec4(1.0); }\n"
        )

        self.assertEqual(adapt_fragment_output(source), expected)

    def test_preserves_shaders_without_legacy_color_or_with_an_output(self):
        without_color = "#version 300 es\nvoid main() {}\n"
        with_output = (
            "#version 300 es\n"
            "layout(location = 0) out vec4 color;\n"
            "void main() { gl_FragColor = color; }\n"
        )

        self.assertEqual(adapt_fragment_output(without_color), without_color)
        self.assertEqual(adapt_fragment_output(with_output), with_output)

    def test_only_applies_to_glsl_es_300(self):
        for directive in ("#version 100", "#version 300", "#version 330 core"):
            with self.subTest(directive=directive):
                source = directive + "\nvoid main() { gl_FragColor = vec4(1.0); }\n"
                self.assertEqual(adapt_fragment_output(source), source)

    def test_ignores_comments_and_longer_identifiers(self):
        source = (
            "#version 300 es\n"
            "// gl_FragColor = vec4(0.0);\n"
            "/* out vec4 fragColor; */\n"
            "void main() { my_gl_FragColor = vec4(1.0); }\n"
        )

        self.assertEqual(adapt_fragment_output(source), source)

    def test_preserves_comments_and_crlf_endings(self):
        source = (
            "#version 300 es\r\n"
            "precision highp float;\r\n"
            "// Keep gl_FragColor in this comment.\r\n"
            "void main() { gl_FragColor = vec4(1.0); }\r\n"
        )
        expected = (
            "#version 300 es\r\n"
            "precision highp float;\r\n"
            "out vec4 fragColor;\r\n"
            "// Keep gl_FragColor in this comment.\r\n"
            "void main() { fragColor = vec4(1.0); }\r\n"
        )

        self.assertEqual(adapt_fragment_output(source), expected)


if __name__ == "__main__":
    unittest.main()
