import unittest

from fca.analysis.make_objects import resolve_make_objects


class ResolveMakeObjectsTests(unittest.TestCase):
    def test_resolves_nested_sources_in_sorted_order_without_duplicates(self):
        result = resolve_make_objects(
            ["zeta.o", "share/solid.o", "alpha.o", "share/solid.o"],
            {"zeta.cc", "share/solid.c", "alpha.cxx"},
        )
        self.assertEqual(
            result,
            {"sources": ["alpha.cxx", "share/solid.c", "zeta.cc"], "missing": []},
        )

    def test_prefers_source_extensions_in_contract_order(self):
        result = resolve_make_objects(
            ["first.o", "second.o", "third.o", "fourth.o"],
            {
                "first.cpp",
                "first.cc",
                "first.c",
                "second.cpp",
                "second.cc",
                "third.cxx",
                "third.cpp",
                "fourth.cxx",
            },
        )
        self.assertEqual(
            result["sources"],
            ["first.c", "fourth.cxx", "second.cc", "third.cpp"],
        )
        self.assertEqual(result["missing"], [])

    def test_normalizes_current_directory_prefixes_in_both_inputs(self):
        result = resolve_make_objects(
            ["./share/solid.o", "plain.o", "./absent.o"],
            {"share/solid.c", "./plain.cpp"},
        )
        self.assertEqual(
            result,
            {"sources": ["plain.cpp", "share/solid.c"], "missing": ["absent.o"]},
        )

    def test_requires_the_same_path_and_ignores_non_object_words(self):
        result = resolve_make_objects(
            ["solid.o", "main.obj", "main.os", "main.o:", "main.o,", "readme.txt"],
            {"other/solid.c", "main.c"},
        )
        self.assertEqual(result, {"sources": [], "missing": ["solid.o"]})

    def test_sorts_missing_objects_and_retains_one_entry_per_unresolved_word(self):
        result = resolve_make_objects(["zeta.o", "./alpha.o", "zeta.o"], set())
        self.assertEqual(
            result,
            {"sources": [], "missing": ["alpha.o", "zeta.o", "zeta.o"]},
        )

    def test_empty_inputs(self):
        self.assertEqual(resolve_make_objects([], set()), {"sources": [], "missing": []})


if __name__ == "__main__":
    unittest.main()
