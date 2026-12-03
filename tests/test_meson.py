import unittest

from fca.analysis.meson import parse_meson


class ParseMesonTests(unittest.TestCase):
    def test_reads_project_executables_and_dependencies(self):
        result = parse_meson(
            "project('demo', 'c', version : '1.0')\n"
            "sdl = dependency('sdl2')\n"
            "m = dependency('m', required : false)\n"
            "executable('game', 'main.c', 'util.c', dependencies : [sdl, m])\n"
        )
        self.assertEqual(result["project"], "demo")
        self.assertEqual(result["executables"], [{"name": "game", "sources": ["main.c", "util.c"]}])
        self.assertEqual(result["dependencies"], ["m", "sdl2"])

    def test_reads_multiline_source_lists_and_keyword_sources(self):
        result = parse_meson(
            "executable('a',\n"
            "  ['one.c',\n"
            "   'two.c',\n"
            "  ],\n"
            "  install : true)\n"
            "executable('b', sources : files('x.cpp', 'y.cpp'))\n"
        )
        self.assertEqual(
            result["executables"],
            [{"name": "a", "sources": ["one.c", "two.c"]}, {"name": "b", "sources": ["x.cpp", "y.cpp"]}],
        )

    def test_ignores_comments_but_keeps_hash_inside_strings(self):
        result = parse_meson(
            "# project('old')\n"
            "project('real#1') # dependency('gone')\n"
            "dependency('kept')\n"
        )
        self.assertEqual(result["project"], "real#1")
        self.assertEqual(result["dependencies"], ["kept"])

    def test_keyword_arguments_are_not_sources(self):
        result = parse_meson("executable('t', 'main.c', c_args : ['-O2'], include_directories : inc)\n")
        self.assertEqual(result["executables"], [{"name": "t", "sources": ["main.c"]}])

    def test_does_not_count_lookalike_calls(self):
        result = parse_meson(
            "dep = declare_dependency(dependencies : dependency('real'))\n"
            "shared_library('lib', 'lib.c')\n"
            "x = get_option('executable')\n"
            "subproject_executable('nope', 'n.c')\n"
        )
        self.assertEqual(result["dependencies"], ["real"])
        self.assertEqual(result["executables"], [])

    def test_skips_executables_without_literal_name(self):
        self.assertEqual(parse_meson("executable(name, 'a.c')\n")["executables"], [])

    def test_empty_text(self):
        self.assertEqual(parse_meson(""), {"project": None, "executables": [], "dependencies": []})


if __name__ == "__main__":
    unittest.main()
