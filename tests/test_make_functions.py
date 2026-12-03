import unittest

from fca.analysis.make_programs import find_make_programs
from fca.analysis.make_project import analyze_make_project
from fca.analysis.make_variables import _expand, expand_make_variables


class MakeFunctionTests(unittest.TestCase):
    def test_wildcard_uses_only_supplied_paths_and_sorts_each_pattern(self):
        files = {"src/z.c", "src/a.c", "src/tree/b.c", "root.c", "src/long.c"}
        text = "DIR = src\nSOURCES = $(wildcard $(DIR)/?.c *.c src/long.c missing.c)\n"
        self.assertEqual(
            expand_make_variables(text, files=files)["SOURCES"],
            "src/a.c src/z.c root.c src/long.c",
        )
        self.assertEqual(_expand("$(wildcard src/*.c)", {}, files), "src/a.c src/long.c src/z.c")
        self.assertEqual(expand_make_variables(text)["SOURCES"], "")

    def test_transforms_and_filters_words(self):
        cases = {
            "$(patsubst src/%.c,obj/%.o,src/a.c other.c src/b.h)": "obj/a.o other.c src/b.h",
            "$(patsubst a,b,aa a ba)": "aa b ba",
            r"$(patsubst \%_%.c,\%_%.o,%_a.c x_a.c)": "%_a.o x_a.c",
            "$(patsubst ab%bc,hit,abc abbc)": "abc hit",
            "$(patsubst %.c,,a.c a.h)": "a.h",
            "$(subst a,b,aa a ca)": "bb b cb",
            "$(addprefix src/,a.c b.c)": "src/a.c src/b.c",
            "$(addsuffix .o,a b)": "a.o b.o",
            "$(filter %.c include/% exact,src/a.c ball.c include/x.h exact exact.c junk)": (
                "src/a.c ball.c include/x.h exact exact.c"
            ),
            "$(filter-out %.c exact,src/a.c ball.c include/x.h exact exact.c junk)": "include/x.h junk",
            "$(sort z a z c a)": "a c z",
            "$(strip   a   b   c )": "a b c",
        }
        for expression, expected in cases.items():
            with self.subTest(expression=expression):
                self.assertEqual(_expand(expression, {}), expected)

    def test_splits_paths_without_treating_directory_dots_as_suffixes(self):
        paths = {"PATHS": "src/a.c dir.v1/b src/ root.h"}
        cases = {
            "notdir": "a.c b root.h",
            "dir": "src/ dir.v1/ src/ ./",
            "basename": "src/a dir.v1/b src/ root",
            "suffix": ".c .h",
        }
        for function, expected in cases.items():
            with self.subTest(function=function):
                self.assertEqual(_expand(f"$({function} $(PATHS))", paths), expected)

    def test_word_and_condition_functions(self):
        cases = {
            "$(word 2,one two three)": "two",
            "$(word 0,one two)": "",
            "$(word 4,one two)": "",
            "$(word nope,one two)": "",
            "$(words one   two three)": "3",
            "$(words $(EMPTY))": "0",
            "$(firstword one two three)": "one",
            "$(lastword one two three)": "three",
            "$(if $(EMPTY),yes,no)": "no",
            "$(if yes,then,else)": "then",
            "$(if $(EMPTY),then)": "",
            "$(or $(EMPTY),first,second)": "first",
            "$(and first,second,last)": "last",
            "$(and first,$(EMPTY),last)": "",
            "$(findstring bc,abc)": "bc",
            "$(findstring xy,abc)": "",
        }
        for expression, expected in cases.items():
            with self.subTest(expression=expression):
                self.assertEqual(_expand(expression, {}), expected)

    def test_handles_nested_delimiters_and_expansion_before_evaluation(self):
        self.assertEqual(_expand("${subst a,b,$(subst x,a,(x,x)) {x,x}}", {}), "(b,b) {x,x}")
        self.assertEqual(_expand("$(subst (a,b),x,(a,b))", {}), "x")
        self.assertEqual(_expand("$(subst {a,b},x,{a,b})", {}), "x")
        self.assertEqual(_expand("$(subst $(COMMA),/,$(TEXT))", {"COMMA": ",", "TEXT": "a,b"}), "a/b")

    def test_foreach_binds_each_word_only_inside_its_body(self):
        text = (
            "ITEM = outside\n"
            "ITEMS = one two\n"
            "NAME = ITEM\n"
            "RESULT = $(foreach $(NAME),$(ITEMS),$(ITEM)-$(foreach ITEM,a b,${ITEM})) $(ITEM)\n"
        )
        self.assertEqual(expand_make_variables(text)["RESULT"], "one-a b two-a b outside")

    def test_preserves_references_and_discards_unsupported_or_incomplete_functions(self):
        variables = {"sort": "variable", "OBJECTS": "x.o y.o"}
        self.assertEqual(
            _expand("$(sort) ${OBJECTS:.o=.c} $$(OBJECTS)", variables), "variable x.c y.c $(OBJECTS)"
        )
        self.assertEqual(
            _expand("$(shell echo unexpected)$(unknown $(sort z a))$(subst a,b)$(foreach x,one)", variables),
            "",
        )

    def test_passes_files_through_conditions_rule_headers_and_recipes(self):
        text = (
            "SRC = src\n"
            "ifneq ($(wildcard $(SRC)/main.c),)\n"
            "CPPFLAGS = $(addprefix -I,$(sort include include))\n"
            "endif\n"
            "app: $(patsubst %.c,%.o,$(wildcard $(SRC)/*.c))\n"
            "\t$(CC) $^ $(if $(wildcard $(SRC)/main.c),-o $@)\n"
        )
        files = {"src/main.c", "src/util.c", "src/nested/other.c"}
        self.assertEqual(find_make_programs(text), [])
        self.assertEqual(
            find_make_programs(text, files=files),
            [{"name": "app", "objects": ["src/main.o", "src/util.o"]}],
        )
        self.assertEqual(analyze_make_project(text, files)["targets"], [{
            "name": "app",
            "type": "executable",
            "sources": ["src/main.c", "src/util.c"],
            "missing_objects": [],
            "include_dirs": ["include"],
            "defines": [],
        }])


if __name__ == "__main__":
    unittest.main()
