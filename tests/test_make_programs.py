import unittest

from fca.analysis.make_programs import find_make_programs


class FindMakeProgramsTests(unittest.TestCase):
    def test_expands_final_variables_and_keeps_target_and_object_order(self):
        result = find_make_programs(
            "$(PROGRAM): $(OBJECTS) main.o notes.txt\n"
            "\t$(CC) $^ -o $@\n"
            "viewer:: dir/view.o|dir/setup.o\n"
            "\tc++ dir/view.o -o \"viewer\" && true\n"
            "$(PROGRAM): duplicate.o\n"
            "\t$(CC) $^ -o $@\n"
            "PROGRAM := editor\n"
            "OBJECTS ::= util.o main.o util.o\n"
        )
        self.assertEqual(result, [
            {"name": "editor", "objects": ["util.o", "main.o"]},
            {"name": "viewer", "objects": ["dir/view.o", "dir/setup.o"]},
        ])

    def test_joins_continuations_and_removes_comments(self):
        comment = chr(35)
        result = find_make_programs(
            f"editor: main.o \\\r\n util.o {comment} skipped.o\n"
            f"{comment} an ordinary comment\n"
            "\n"
            "\tcc $^ \\\n"
            f"\t -o $@ {comment} -c\n"
            "viewer: view.o\n"
            f"\tcc view.o {comment} -o $@\n"
        )
        self.assertEqual(result, [{"name": "editor", "objects": ["main.o", "util.o"]}])

    def test_passes_overrides_and_expands_suffix_references(self):
        result = find_make_programs(
            "PROGRAM = editor\n"
            "SOURCES = main.c\n"
            "$(PROGRAM): $(SOURCES:.c=.o)\n"
            "\tcc $^ -o $@\n",
            {"PROGRAM": "viewer", "SOURCES": "src/view.c src/ui.c"},
        )
        self.assertEqual(result, [
            {"name": "viewer", "objects": ["src/view.o", "src/ui.o"]},
        ])

    def test_reads_rules_in_both_conditional_branches(self):
        result = find_make_programs(
            "ifeq ($(PROFILE),release)\n"
            "game: game.o\n"
            "\tcc $^ -o $@\n"
            "else\n"
            "demo: demo.o\n"
            "\tcc $^ -o $@\n"
            "endif\n"
        )
        self.assertEqual(result, [
            {"name": "game", "objects": ["game.o"]},
            {"name": "demo", "objects": ["demo.o"]},
        ])

    def test_rejects_assignments_and_non_program_targets(self):
        result = find_make_programs(
            "ASSIGN = value: file.o\n"
            "\tcc $^ -o $@\n"
            "IMMEDIATE := source.o\n"
            "\tcc $^ -o $@\n"
            "IMMEDIATE ::= source.o\n"
            "\tcc $^ -o $@\n"
            "local: OBJECTS := main.o\n"
            "\tcc $^ -o $@\n"
            "one two: main.o\n"
            "\tcc $^ -o $@\n"
            "%: main.o\n"
            "\tcc $^ -o $@\n"
            "main.o: deps.o\n"
            "\tcc $^ -o $@\n"
            "lib.a: main.o\n"
            "\tcc $^ -o $@\n"
            "lib.so: main.o\n"
            "\tcc $^ -o $@\n"
            "main.d: main.o\n"
            "\tcc $^ -o $@\n"
            "without_objects: main.c\n"
            "\tcc $^ -o $@\n"
        )
        self.assertEqual(result, [])

    def test_requires_a_matching_output_option_and_no_compile_only_option(self):
        result = find_make_programs(
            "compiler: main.o\n"
            "\tcc -o $@ -c main.c\n"
            "compound: main.o\n"
            "\tcc -c other.c\n"
            "\tcc $^ -o $@\n"
            "wrong_name: main.o\n"
            "\tcc $^ -o wrong_name.bak\n"
            "long_option: main.o\n"
            "\tcc $^ --also-o $@\n"
            "escaped_make_variable: main.o\n"
            "\tcc $^ -o $$@\n"
            "message: main.o\n"
            "\techo 'example: cc -o $@'\n"
            "no_recipe: main.o\n"
            " cc $^ -o $@\n"
            "app: main.o\n"
            "\tcc -coverage $^ -o app; true\n"
        )
        self.assertEqual(result, [{"name": "app", "objects": ["main.o"]}])

    def test_empty_text(self):
        self.assertEqual(find_make_programs(""), [])


    def test_recipes_that_name_the_output_with_a_variable_count(self):
        result = find_make_programs(
            "TARG := game\n"
            "LINK := cc\n"
            "OBJS := a.o b.o\n"
            "$(TARG): $(OBJS)\n"
            "\t$(LINK) -o $(TARG) $(OBJS) $(LIBS)\n"
        )
        self.assertEqual(result, [{"name": "game", "objects": ["a.o", "b.o"]}])

    def test_overrides_choose_the_conditional_branch_of_variables(self):
        text = (
            "ifeq ($(MODE),big)\nOBJS = big.o\nelse\nOBJS = small.o\nendif\n"
            "tool: $(OBJS)\n\tcc -o $@ $(OBJS)\n"
        )
        self.assertEqual(find_make_programs(text, {"MODE": "big"}), [{"name": "tool", "objects": ["big.o"]}])
        self.assertEqual(find_make_programs(text), [{"name": "tool", "objects": ["small.o"]}])

    def test_target_specific_variables_are_not_programs(self):
        text = "app: main.o\n\tcc -o $@ main.o\napp: CFLAGS := -O2\n"
        self.assertEqual(find_make_programs(text), [{"name": "app", "objects": ["main.o"]}])


if __name__ == "__main__":
    unittest.main()
