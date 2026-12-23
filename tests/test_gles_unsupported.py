import unittest

from fca.rules.gles_unsupported import find_unsupported_gl


class FindUnsupportedGlTests(unittest.TestCase):
    def test_reports_every_occurrence_in_source_order(self):
        source = (
            "glBegin(GL_TRIANGLES);\n"
            "glVertex3f(0.0f, 0.0f, 0.0f);\n"
            "glColor4ub(255, 255, 255, 255);\n"
            "glEnd();\n"
            "glPolygonMode(GL_FRONT_AND_BACK, GL_LINE); glDrawBuffer(GL_BACK);\n"
            "glMatrixMode(GL_PROJECTION);\n"
            "glLoadIdentity();\n"
            "glPushMatrix();\n"
            "glVertex2f(1.0f, 1.0f);\n"
        )

        findings = find_unsupported_gl(source)

        self.assertEqual(
            [(finding["name"], finding["line"]) for finding in findings],
            [
                ("glBegin", 1),
                ("glVertex3f", 2),
                ("glColor4ub", 3),
                ("glEnd", 4),
                ("glPolygonMode", 5),
                ("glDrawBuffer", 5),
                ("glMatrixMode", 6),
                ("glLoadIdentity", 7),
                ("glPushMatrix", 8),
                ("glVertex2f", 9),
            ],
        )
        for finding in findings:
            self.assertEqual(set(finding), {"name", "line", "hint"})
            self.assertTrue(finding["hint"])
        self.assertIn("vertex buffers", findings[0]["hint"])
        self.assertIn("shader", findings[0]["hint"])
        self.assertIn("uniform", findings[6]["hint"])

    def test_ignores_comments_and_string_literals(self):
        source = (
            "// glBegin();\n"
            "/* glVertex2f();\n"
            "   glColor3f(); */\n"
            "const char *quoted = \"glEnd(); \\\" glPolygonMode();\";\n"
            "const char *raw = R\"tag(glDrawBuffer(); // glMatrixMode())tag\";\n"
            "glLoadIdentity();\n"
        )

        findings = find_unsupported_gl(source)

        self.assertEqual(
            [(finding["name"], finding["line"]) for finding in findings],
            [("glLoadIdentity", 6)],
        )

    def test_ignores_identifiers_that_only_contain_a_function_name(self):
        source = (
            "void my_glBegin();\n"
            "glBegin2(); glEndian();\n"
            "glPolygonModeEXT(); glDrawBuffers();\n"
            "glMatrixModeState(); glLoadIdentityHelper(); glPushMatrix2();\n"
            "my_glVertex3f(); preglColor4f();\n"
        )

        self.assertEqual(find_unsupported_gl(source), [])

    def test_counts_all_common_line_endings(self):
        source = "glBegin();\r\n// glEnd();\rglVertex2f();\n"

        findings = find_unsupported_gl(source)

        self.assertEqual(
            [(finding["name"], finding["line"]) for finding in findings],
            [("glBegin", 1), ("glVertex2f", 3)],
        )


if __name__ == "__main__":
    unittest.main()
