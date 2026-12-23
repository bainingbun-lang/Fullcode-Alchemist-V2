import unittest

from fca.analysis.options import parse_options


class ParseOptionsTests(unittest.TestCase):
    def test_reads_option_defaults_and_quoted_descriptions(self):
        cmake = """
option(ENABLE_RENDERER "Enable the renderer" ON)
option(USE_AUDIO "Use audio output" OFF)
option(BUILD_TOOLS "Build additional tools")
OPTION ( LEGACY_MODE "Keep legacy behavior" off )
"""

        self.assertEqual(parse_options(cmake), {
            "ENABLE_RENDERER": {
                "default": True,
                "description": "Enable the renderer",
            },
            "USE_AUDIO": {"default": False, "description": "Use audio output"},
            "BUILD_TOOLS": {"default": False, "description": "Build additional tools"},
            "LEGACY_MODE": {"default": False, "description": "Keep legacy behavior"},
        })

    def test_reads_cached_boolean_variables_only(self):
        cmake = """
set(ENABLE_CACHE ON CACHE BOOL "Enable cached feature")
set(DISABLE_CACHE OFF CACHE BOOL "Disable cached feature")
set(NUMERIC_FLAG 1 CACHE BOOL "Enable numeric flag" FORCE)
set(ZERO_FLAG 0 CACHE BOOL "Disable numeric flag")
set(PLAIN_FLAG ON "Not cached")
set(TEXT_VALUE ON CACHE STRING "Not boolean")
"""

        self.assertEqual(parse_options(cmake), {
            "ENABLE_CACHE": {"default": True, "description": "Enable cached feature"},
            "DISABLE_CACHE": {"default": False, "description": "Disable cached feature"},
            "NUMERIC_FLAG": {"default": True, "description": "Enable numeric flag"},
            "ZERO_FLAG": {"default": False, "description": "Disable numeric flag"},
        })

    def test_ignores_line_and_bracket_comments(self):
        cmake = """
# option(COMMENTED "Commented option" ON)
# set(COMMENTED_CACHE ON CACHE BOOL "Commented cache")
#[=[
option(BRACKET_COMMENT "Bracket comment" ON)
set(BRACKET_CACHE ON CACHE BOOL "Bracket cache")
]=]
option(VISIBLE "Visible option" ON) # option(TRAILING "Trailing" ON)
set(VISIBLE_CACHE OFF CACHE BOOL "Visible cache") # set(TRAILING_CACHE ON CACHE BOOL "Trailing")
"""

        self.assertEqual(parse_options(cmake), {
            "VISIBLE": {"default": True, "description": "Visible option"},
            "VISIBLE_CACHE": {"default": False, "description": "Visible cache"},
        })

    def test_ignores_unrelated_incomplete_and_empty_input(self):
        cmake = """
project(sample)
option(ONLY_A_NAME)
set(ONLY_A_NAME)
set(INCOMPLETE ON CACHE BOOL)
add_library(sample source.c)
"""

        self.assertEqual(parse_options(cmake), {})
        self.assertEqual(parse_options(""), {})


if __name__ == "__main__":
    unittest.main()
