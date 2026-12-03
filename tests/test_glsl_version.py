import unittest

from fca.rules.glsl_version import adapt_glsl_version


class AdaptGlslVersionTests(unittest.TestCase):
    def test_adapts_desktop_330_with_and_without_core_profile(self):
        body = "precision mediump float;\nvoid main() {}\n"
        for directive in ("#version 330 core", "#version 330"):
            with self.subTest(directive=directive):
                adapted = adapt_glsl_version(directive + "\n" + body)
                self.assertEqual(adapted, "#version 300 es\n" + body)
                self.assertEqual(adapt_glsl_version(adapted), adapted)

    def test_removes_the_desktop_120_directive(self):
        source = "#version 120\nuniform vec4 tint;\nvoid main() {}\n"

        self.assertEqual(
            adapt_glsl_version(source),
            "uniform vec4 tint;\nvoid main() {}\n",
        )
        self.assertEqual(adapt_glsl_version("#version 120"), "")

    def test_preserves_gles_directives(self):
        for directive in ("#version 100", "#version 300 es", "#version 310 es"):
            with self.subTest(directive=directive):
                source = directive + "\nprecision highp float;\nvoid main() {}\n"
                self.assertEqual(adapt_glsl_version(source), source)

    def test_preserves_line_endings_and_directive_spacing(self):
        source = "  # version\t330 core \t\r\nvoid main() {}\r\n"
        expected = "  # version\t300 es \t\r\nvoid main() {}\r\n"
        self.assertEqual(adapt_glsl_version(source), expected)

        source = "#version 330\rvoid main() {}"
        self.assertEqual(adapt_glsl_version(source), "#version 300 es\rvoid main() {}")
        self.assertEqual(adapt_glsl_version("#version 330 core"), "#version 300 es")

    def test_ignores_version_text_inside_comments(self):
        source = (
            "/*\n#version 330 core\n*/\n"
            "// #version 120\n"
            "void main() {}\n"
        )
        self.assertEqual(adapt_glsl_version(source), source)

    def test_preserves_sources_without_a_supported_desktop_version(self):
        sources = (
            "precision mediump float;\nvoid main() {}\n",
            "#version 410 core\nvoid main() {}\n",
            "#version 120 core\nvoid main() {}\n",
            "#version 330 compatibility\nvoid main() {}\n",
        )
        for source in sources:
            with self.subTest(source=source):
                self.assertEqual(adapt_glsl_version(source), source)


if __name__ == "__main__":
    unittest.main()
