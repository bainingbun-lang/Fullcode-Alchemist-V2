import unittest

from fca.analysis.make_variables import expand_make_variables


class ExpandMakeVariablesTests(unittest.TestCase):
    def test_expands_assignments_in_file_order(self):
        result = expand_make_variables(
            "OBJECTS = main.o   util.o\n"
            "SOURCES := $(OBJECTS:.o=.c)\n"
            "SAVED ::= ${OBJECTS}\n"
            "LATE = $(UNDEFINED)\n"
            "LATE ?= ignored\n"
            "UNDEFINED = defined later\n"
            "OBJECTS += extra.o\n"
            "NEW += first\n"
            "FLAGS ?= -O2\n"
            "FLAGS ?= -g\n"
        )
        self.assertEqual(result, {
            "OBJECTS": "main.o util.o extra.o",
            "SOURCES": "main.c util.c",
            "SAVED": "main.o util.o",
            "LATE": "",
            "UNDEFINED": "defined later",
            "NEW": "first",
            "FLAGS": "-O2",
        })

    def test_replaces_only_word_suffixes(self):
        result = expand_make_variables(
            "OBJECTS = dir/a.o b.o.bak c.o.o\n"
            "SOURCES = ${OBJECTS:.o=.c}\n"
            "STEMS = $(OBJECTS:.o=)\n"
        )
        self.assertEqual(result["SOURCES"], "dir/a.c b.o.bak c.o.c")
        self.assertEqual(result["STEMS"], "dir/a b.o.bak c.o")

    def test_joins_continuations_strips_comments_and_ignores_rules(self):
        result = expand_make_variables(
            "# OMITTED = comment\n"
            "SOURCES = a.c \\\r\n"
            "\tb.c \\\n"
            "  c.c # d.c\n"
            "LABEL = item\\#1\n"
            "all: TARGET = private\n"
            "all:: %.o ; OTHER = recipe\n"
            "\tRECIPE = shell \\\n"
            "CONTINUED = recipe\n"
        )
        self.assertEqual(result, {"SOURCES": "a.c b.c c.c", "LABEL": "item#1"})

    def test_discards_functions_with_nested_references(self):
        result = expand_make_variables(
            "SOURCE = src\n"
            "VALUE = one $(shell echo (a,b)) ${wildcard $(SOURCE)/*.c} "
            "$(foreach file,${SOURCE},$(shell echo $(file))) two\n"
            "LITERAL = $$(SOURCE) $( MISSING )\n"
        )
        self.assertEqual(result["VALUE"], "one two")
        self.assertEqual(result["LITERAL"], "$(SOURCE)")

    def test_handles_nested_conditionals_and_ignores_inactive_assignments(self):
        result = expand_make_variables(
            "MODE = release\n"
            "EMPTY =\n"
            "ifdef EMPTY\n"
            "ifeq ($(MODE),release)\n"
            "FLAGS = wrong\n"
            "else\n"
            "FLAGS = also wrong\n"
            "endif\n"
            "else\n"
            "ifndef MISSING\n"
            "ifeq ( $(MODE) , release )\n"
            "FLAGS += -O2\n"
            "\tendif\n"
            "else\n"
            "FLAGS += -g\n"
            "endif\n"
            "endif\n"
            "endif\n"
            "ifdef MODE\n"
            "FLAGS += -Wall\n"
            "endif\n"
        )
        self.assertEqual(result, {"MODE": "release", "EMPTY": "", "FLAGS": "-O2 -Wall"})

    def test_compares_quoted_arguments_and_ignores_nested_commas(self):
        result = expand_make_variables(
            "ifeq ($(shell echo (a,b)),)\n"
            "VALUE = a b\n"
            "endif\n"
            "ifneq \" ${VALUE} \" 'a b'\n"
            "RESULT = wrong\n"
            "else\n"
            "RESULT = equal\n"
            "endif\n"
            "ifneq \"$(VALUE)\" \"\"\n"
            "RESULT += nonempty\n"
            "endif\n"
        )
        self.assertEqual(result, {"VALUE": "a b", "RESULT": "equal nonempty"})

    def test_distinguishes_directives_from_names_and_targets(self):
        result = expand_make_variables(
            "ifdef = literal\n"
            "else: target\n"
            "endif := assigned\n"
            "make-flags = -g\n"
            "RESULT = $(ifdef) ${endif} $(make-flags)\n"
        )
        self.assertEqual(result["RESULT"], "literal assigned -g")

    def test_empty_text(self):
        self.assertEqual(expand_make_variables(""), {})


if __name__ == "__main__":
    unittest.main()
