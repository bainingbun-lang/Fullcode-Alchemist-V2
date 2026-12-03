import unittest

from fca.rules.glsl_precision import adapt_precision


class AdaptPrecisionTests(unittest.TestCase):
    def test_adds_highp_float_precision_to_gles_fragment(self):
        source = "uniform vec4 tint;\nvoid main() {\n    gl_FragColor = tint;\n}\n"

        adapted = adapt_precision(source, "fragment")

        self.assertEqual(adapted, "precision highp float;\n" + source)
        self.assertEqual(adapt_precision(adapted, "fragment"), adapted)

    def test_preserves_an_existing_float_precision(self):
        for quality in ("lowp", "mediump", "highp"):
            with self.subTest(quality=quality):
                source = (
                    "#version 300 es\n"
                    f"precision {quality} float;\n"
                    "void main() {}\n"
                )
                self.assertEqual(adapt_precision(source, "fragment"), source)

    def test_inserts_after_version_and_all_initial_extensions(self):
        source = (
            "#version 300 es\n"
            "#extension GL_OES_standard_derivatives : enable\n"
            "#extension GL_EXT_frag_depth : require\n"
            "\n"
            "void main() {}\n"
        )
        expected = (
            "#version 300 es\n"
            "#extension GL_OES_standard_derivatives : enable\n"
            "#extension GL_EXT_frag_depth : require\n"
            "precision highp float;\n"
            "\n"
            "void main() {}\n"
        )

        self.assertEqual(adapt_precision(source, "fragment"), expected)

    def test_supports_gles_100_version_directive(self):
        source = "#version 100\nvoid main() {}\n"
        expected = "#version 100\nprecision highp float;\nvoid main() {}\n"

        self.assertEqual(adapt_precision(source, "fragment"), expected)

    def test_ignores_precision_written_only_in_comments(self):
        source = "// precision mediump float;\nvoid main() {}\n"

        self.assertEqual(
            adapt_precision(source, "fragment"),
            "precision highp float;\n" + source,
        )

    def test_preserves_non_fragment_stages_and_desktop_glsl(self):
        fragment = "void main() {}\n"
        for stage in ("vertex", "geometry", "compute"):
            with self.subTest(stage=stage):
                self.assertEqual(adapt_precision(fragment, stage), fragment)

        desktop = "#version 330 core\nvoid main() {}\n"
        self.assertEqual(adapt_precision(desktop, "fragment"), desktop)


if __name__ == "__main__":
    unittest.main()
