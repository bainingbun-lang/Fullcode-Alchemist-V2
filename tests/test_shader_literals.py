import time
import unittest

from fca.analysis.shader_extract import extract_shaders
from fca.rules.shader_literals import adapt_shader_literals

FRAGMENT = (
    "const char *fragmentSource =\n"
    '    "varying vec3 n;\\n"\n'
    '    "void main() {\\n"\n'
    '    "    gl_FragColor = vec4(n, 1.0);\\n"\n'
    '    "}\\n";\n'
)


class AdaptShaderLiteralsTests(unittest.TestCase):
    def test_adds_precision_to_a_fragment_literal_keeping_the_layout(self):
        adapted, changed = adapt_shader_literals(FRAGMENT)
        self.assertEqual(changed, 1)
        self.assertEqual(
            adapted,
            "const char *fragmentSource =\n"
            '    "precision highp float;\\n"\n'
            '    "varying vec3 n;\\n"\n'
            '    "void main() {\\n"\n'
            '    "    gl_FragColor = vec4(n, 1.0);\\n"\n'
            '    "}\\n";\n',
        )

    def test_adapted_literal_decodes_back_to_the_adapted_shader(self):
        adapted, _ = adapt_shader_literals(FRAGMENT)
        text = extract_shaders(adapted)[0]["text"]
        self.assertEqual(text.splitlines()[0], "precision highp float;")
        self.assertEqual(adapt_shader_literals(adapted), (adapted, 0))

    def test_leaves_vertex_shaders_and_other_strings_untouched(self):
        source = (
            'const char *vertexSource = "attribute vec3 p;\\nvoid main() { gl_Position = vec4(p, 1.0); }\\n";\n'
            'const char *label = "precision is not here";\n'
        )
        self.assertEqual(adapt_shader_literals(source), (source, 0))

    def test_adapts_every_fragment_shader_in_a_file(self):
        source = FRAGMENT + FRAGMENT.replace("fragmentSource", "fragmentOther")
        adapted, changed = adapt_shader_literals(source)
        self.assertEqual(changed, 2)
        self.assertEqual(adapted.count("precision highp float;"), 2)

    def test_keeps_an_existing_precision(self):
        source = FRAGMENT.replace('"varying', '"precision mediump float;\\n"\n    "varying', 1)
        self.assertEqual(adapt_shader_literals(source), (source, 0))

    def test_rewrites_raw_literals_as_quoted_strings(self):
        source = 'const char *fragmentSource = R"(varying vec3 n;\nvoid main() { gl_FragColor = vec4(n, 1.0); }\n)";\n'
        adapted, changed = adapt_shader_literals(source)
        self.assertEqual(changed, 1)
        self.assertTrue(adapted.startswith('const char *fragmentSource = "precision highp float;\\n"'))
        self.assertEqual(extract_shaders(adapted)[0]["text"].splitlines()[0], "precision highp float;")

    def test_escapes_quotes_and_backslashes(self):
        source = (
            'const char *fragmentSource = "varying vec3 n;\\n// \\"quoted\\" and \\\\ slash\\n'
            'void main() { gl_FragColor = vec4(n, 1.0); }\\n";\n'
        )
        adapted, _ = adapt_shader_literals(source)
        self.assertIn("// \\\"quoted\\\" and \\\\ slash", adapted)
        self.assertIn('// "quoted" and \\ slash', extract_shaders(adapted)[0]["text"])

    def test_source_without_shaders(self):
        self.assertEqual(adapt_shader_literals("int main(void) { return 0; }\n"), ("int main(void) { return 0; }\n", 0))
        self.assertEqual(adapt_shader_literals(""), ("", 0))


    def test_long_whitespace_between_literals_does_not_hang(self):
        source = 'puts("a")' + " " * 60 + ';\nputs("b")' + "\n" * 40 + "    ;\n"
        started = time.monotonic()
        self.assertEqual(adapt_shader_literals(source), (source, 0))
        self.assertLess(time.monotonic() - started, 2)


if __name__ == "__main__":
    unittest.main()
