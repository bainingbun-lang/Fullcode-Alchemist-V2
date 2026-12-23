import unittest

from fca.rules.gl_includes import rewrite_gl_includes


class RewriteGlIncludesTests(unittest.TestCase):
    def test_replaces_desktop_headers_with_one_gles2_pair(self):
        source = (
            "#include <GL/gl.h>\n"
            "#include <SDL.h>\n"
            "#include <OpenGL/gl.h>\n"
            "#include <GL/glew.h>\n"
            "#include <SDL_opengl.h>\n"
            "#include <GL/glu.h>\n"
        )
        expected = (
            "#include <GLES2/gl2.h>\n"
            "#include <GLES2/gl2ext.h>\n"
            "#include <SDL.h>\n"
            "#include <GL/glu.h>\n"
        )

        rewritten, replaced = rewrite_gl_includes(source)

        self.assertEqual(rewritten, expected)
        self.assertEqual(
            replaced,
            ["GL/gl.h", "OpenGL/gl.h", "GL/glew.h", "SDL_opengl.h"],
        )
        self.assertEqual(rewrite_gl_includes(rewritten), (expected, []))

    def test_ignores_headers_in_comments_and_literals(self):
        non_code = (
            "// #include <GL/gl.h>\n"
            "/* #include <OpenGL/gl.h> */\n"
            "const char *quoted = \"#include <GL/glew.h>\";\n"
            "const char *raw = R\"tag(#include <SDL_opengl.h>)tag\";\n"
        )
        source = non_code + "#include <GL/gl.h>\n"
        expected = (
            non_code
            + "#include <GLES2/gl2.h>\n"
            + "#include <GLES2/gl2ext.h>\n"
        )

        self.assertEqual(
            rewrite_gl_includes(source),
            (expected, ["GL/gl.h"]),
        )

    def test_preserves_other_and_non_angle_includes(self):
        source = (
            "#include <GL/glu.h>\n"
            "#include \"GL/gl.h\"\n"
            "#include <GLES2/gl2.h>\n"
            "#include <GLES2/gl2ext.h>\n"
        )

        self.assertEqual(rewrite_gl_includes(source), (source, []))

    def test_preserves_directive_spacing_and_crlf_endings(self):
        source = "  # include  <GL/gl.h>\r\n#include <GL/glew.h>\r\n"
        expected = (
            "  # include  <GLES2/gl2.h>\r\n"
            "  #include <GLES2/gl2ext.h>\r\n"
        )

        self.assertEqual(
            rewrite_gl_includes(source),
            (expected, ["GL/gl.h", "GL/glew.h"]),
        )


if __name__ == "__main__":
    unittest.main()
