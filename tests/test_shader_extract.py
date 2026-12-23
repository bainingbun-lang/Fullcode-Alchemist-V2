import unittest

from fca.analysis.shader_extract import extract_shaders


class ExtractShadersTests(unittest.TestCase):
    def test_extracts_concatenated_vertex_literals_and_decodes_escapes(self):
        source = (
            'const char *message = "not a shader";\n'
            "static const char *vertexShaderSource =\n"
            '    "#version 100\\n"\n'
            '    "attribute vec4 position;\\n"\n'
            '    "void main() {\\n"\n'
            "    /* keep the following literal in the same shader */\n"
            '    "    gl_Position = position;\\n"\n'
            '    "}\\n";\n'
        )
        expected = (
            "#version 100\n"
            "attribute vec4 position;\n"
            "void main() {\n"
            "    gl_Position = position;\n"
            "}\n"
        )

        self.assertEqual(extract_shaders(source), [{
            "stage": "vertex",
            "text": expected,
            "line": 3,
        }])

    def test_preserves_raw_fragment_text_and_custom_delimiter(self):
        source = (
            'const char *fragment_shader = R"glsl(\n'
            "precision mediump float;\n"
            "void main() {\n"
            "    gl_FragColor = vec4(1.0);\n"
            "}\n"
            ')glsl";\n'
        )
        expected = (
            "\nprecision mediump float;\n"
            "void main() {\n"
            "    gl_FragColor = vec4(1.0);\n"
            "}\n"
        )

        self.assertEqual(extract_shaders(source), [{
            "stage": "fragment",
            "text": expected,
            "line": 1,
        }])

    def test_uses_nearest_shader_creation_when_variable_has_no_stage(self):
        source = (
            'const char *first = "void main() { gl_Position = vec4(0.0); }";\n'
            "GLuint vertex = glCreateShader(GL_VERTEX_SHADER);\n"
            "int distance_between_shaders = 0;\n"
            "GLuint fragment = glCreateShader(GL_FRAGMENT_SHADER);\n"
            'const char *second = "void main() { gl_FragColor = vec4(1.0); }";\n'
        )

        result = extract_shaders(source)

        self.assertEqual([shader["stage"] for shader in result], ["vertex", "fragment"])
        self.assertEqual([shader["line"] for shader in result], [1, 5])

    def test_discards_non_main_unclassified_and_commented_literals(self):
        source = (
            '// const char *vertex_shader = "void main() {}";\n'
            'const char *vertex_shader = "uniform mat4 transform;";\n'
            'const char *fragment_shader = "void helper() {}";\n'
            'const char *other = "void main() {}";\n'
            "// glCreateShader(GL_FRAGMENT_SHADER);\n"
        )

        self.assertEqual(extract_shaders(source), [])

    def test_variable_name_takes_priority_over_a_different_creation_stage(self):
        source = (
            "GLuint fragment = glCreateShader(GL_FRAGMENT_SHADER);\n"
            'const char *vertex_source = "void main() {}";\n'
        )

        self.assertEqual(extract_shaders(source), [{
            "stage": "vertex",
            "text": "void main() {}",
            "line": 2,
        }])


if __name__ == "__main__":
    unittest.main()
