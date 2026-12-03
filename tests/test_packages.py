import unittest

from fca.analysis.packages import parse_find_package


class ParseFindPackageTests(unittest.TestCase):
    def test_reads_multiline_calls_versions_flags_and_sorted_components(self):
        cmake = """
FIND_PACKAGE (
    Graphics 2.4.1 QUIET REQUIRED
    COMPONENTS Window Renderer
    OPTIONAL_COMPONENTS Debugger Audio
)
find_package(Network 1 REQUIRED COMPONENTS Transport)
"""

        self.assertEqual(parse_find_package(cmake), [
            {
                "name": "Graphics",
                "required": True,
                "components": ["Audio", "Debugger", "Renderer", "Window"],
                "version": "2.4.1",
            },
            {
                "name": "Network",
                "required": True,
                "components": ["Transport"],
                "version": "1",
            },
        ])

    def test_reads_optional_packages_and_quoted_components(self):
        cmake = """
find_package(Utility QUIET)
find_package(Archive 7.2 quiet optional_components "Zip Support" Checksum)
find_package(Preview development)
"""

        self.assertEqual(parse_find_package(cmake), [
            {
                "name": "Utility",
                "required": False,
                "components": [],
                "version": None,
            },
            {
                "name": "Archive",
                "required": False,
                "components": ["Checksum", "Zip Support"],
                "version": "7.2",
            },
            {
                "name": "Preview",
                "required": False,
                "components": [],
                "version": None,
            },
        ])

    def test_ignores_line_and_bracket_comments(self):
        cmake = """
# find_package(HiddenLine REQUIRED)
#[=[
find_package(HiddenBracket COMPONENTS Secret)
]=]
find_package(Visible REQUIRED COMPONENTS Core) # find_package(Trailing REQUIRED)
"""

        self.assertEqual(parse_find_package(cmake), [{
            "name": "Visible",
            "required": True,
            "components": ["Core"],
            "version": None,
        }])

    def test_ignores_unrelated_empty_and_incomplete_calls(self):
        cmake = """
project(sample)
find_package()
find_package(Unknown 1.0 REQUIRED
add_library(sample source.c)
"""

        self.assertEqual(parse_find_package(cmake), [])
        self.assertEqual(parse_find_package(""), [])


if __name__ == "__main__":
    unittest.main()
