import unittest

from fca.rules.bionic_macros import compat_header


class CompatHeaderTests(unittest.TestCase):
    def test_includes_the_system_header_before_undefining(self):
        lines = compat_header().splitlines()
        self.assertEqual(lines[0], "#include <limits.h>")
        self.assertIn("#undef PASS_MAX", lines[1:])

    def test_ends_with_a_newline_and_has_no_blank_lines(self):
        text = compat_header()
        self.assertTrue(text.endswith("\n"))
        self.assertNotIn("\n\n", text)


if __name__ == "__main__":
    unittest.main()
