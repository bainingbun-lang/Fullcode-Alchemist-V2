import unittest

from fca.analysis.makefile import parse_makefile


class ParseMakefileTests(unittest.TestCase):
    def test_reads_targets_sources_flags_and_libraries(self):
        result = parse_makefile(
            "CFLAGS = -O2 -Wall\n"
            "CXXFLAGS := -std=c++17\n"
            "LDLIBS = -lSDL2 -lm\n"
            "SRCS = main.c util.cpp\n"
            "game: $(SRCS)\n"
            "\t$(CC) -o game $(SRCS) $(LDLIBS)\n"
            "clean:\n"
            "\trm -f game\n"
        )
        self.assertEqual(result["targets"], ["clean", "game"])
        self.assertEqual(result["sources"], ["main.c", "util.cpp"])
        self.assertEqual(result["cflags"], ["-O2", "-Wall", "-std=c++17"])
        self.assertEqual(result["libs"], ["-lSDL2", "-lm"])

    def test_joins_backslash_continuations(self):
        result = parse_makefile("SRCS = a.c \\\n  b.cc \\\n  c.cxx\nLDFLAGS = -L/lib \\\n -lpng\n")
        self.assertEqual(result["sources"], ["a.c", "b.cc", "c.cxx"])
        self.assertEqual(result["libs"], ["-lpng"])

    def test_ignores_comments(self):
        result = parse_makefile("# old.c -lm\nCFLAGS = -O2 # -g\nLDLIBS = -lz # -lm\n")
        self.assertEqual(result["sources"], [])
        self.assertEqual(result["cflags"], ["-O2"])
        self.assertEqual(result["libs"], ["-lz"])

    def test_skips_phony_patterns_and_variable_targets(self):
        result = parse_makefile(
            ".PHONY: all clean\n"
            "all: app\n"
            "%.o: %.c\n"
            "\t$(CC) -c $<\n"
            "$(OBJ): config.h\n"
            "app: main.o\n"
        )
        self.assertEqual(result["targets"], ["all", "app"])
        self.assertEqual(result["sources"], [])

    def test_appends_and_conditional_assignment(self):
        result = parse_makefile("CFLAGS = -O2\nCFLAGS += -Wall\nCFLAGS ?= -g\nLDLIBS ?= -lm\nLDLIBS ?= -lz\n")
        self.assertEqual(result["cflags"], ["-O2", "-Wall"])
        self.assertEqual(result["libs"], ["-lm"])

    def test_drops_variable_references_and_shell_calls(self):
        result = parse_makefile("CFLAGS = -I$(INC) $(shell sdl2-config --cflags) -O2\nLDLIBS = $(shell sdl2-config --libs) -lm\n")
        self.assertEqual(result["cflags"], ["-O2"])
        self.assertEqual(result["libs"], ["-lm"])

    def test_avoids_false_positives(self):
        result = parse_makefile(
            "MYCFLAGS = -O3\n"
            "CFLAGS = -Ivendor/foo.c\n"
            "LDLIBS = -l\n"
            "info: readme.txt data.cs\n"
            "\techo hecho.c\n"
        )
        self.assertEqual(result["cflags"], ["-Ivendor/foo.c"])
        self.assertEqual(result["libs"], [])
        self.assertEqual(result["sources"], ["hecho.c"])
        self.assertEqual(result["targets"], ["info"])

    def test_empty_text(self):
        self.assertEqual(parse_makefile(""), {"targets": [], "sources": [], "cflags": [], "libs": []})


if __name__ == "__main__":
    unittest.main()
