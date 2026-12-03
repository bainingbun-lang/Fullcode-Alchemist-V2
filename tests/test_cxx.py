import unittest

from fca.analysis.cxx import detect_cxx


class DetectCxxTests(unittest.TestCase):
    def test_finds_sorted_cxx_sources_and_cmake_standard(self):
        files = {
            "src/window.cxx": "void draw() {}",
            "src/main.cpp": "int main() { return 0; }",
            "src/loop.c": "void loop(void) {}",
            "src/game.cc": "void update() {}",
            "include/game.hpp": "void update();",
        }

        result = detect_cxx(files, "set(CMAKE_CXX_STANDARD 17)\n")

        self.assertEqual(result, {
            "is_cxx": True,
            "sources": ["src/game.cc", "src/main.cpp", "src/window.cxx"],
            "standard": 17,
        })

    def test_uses_highest_standard_required_by_targets(self):
        cmake = """
set(CMAKE_CXX_STANDARD 11)
target_compile_features(core PRIVATE cxx_std_17)
target_compile_features(editor PUBLIC cxx_std_20)
"""

        result = detect_cxx({"src/main.cc": ""}, cmake)

        self.assertEqual(result["standard"], 20)

    def test_ignores_line_and_bracket_comments(self):
        cmake = """
# set(CMAKE_CXX_STANDARD 23)
# target_compile_features(ignored PRIVATE cxx_std_20)
#[=[
set(CMAKE_CXX_STANDARD 20)
target_compile_features(also_ignored PRIVATE cxx_std_23)
]=]
set(CMAKE_CXX_STANDARD 14) # target_compile_features(app PRIVATE cxx_std_23)
"""

        result = detect_cxx({"src/main.cpp": ""}, cmake)

        self.assertEqual(result["standard"], 14)

    def test_rejects_unsupported_standards_and_non_cxx_sources(self):
        unsupported = detect_cxx(
            {"src/main.cpp": ""},
            "set(CMAKE_CXX_STANDARD 26)\n"
            "target_compile_features(app PRIVATE cxx_std_98 cxx_std_26)\n",
        )
        plain_c = detect_cxx(
            {"src/main.c": "int main(void) { return 0; }", "include/main.h": ""},
            "project(sample C)\n",
        )

        self.assertIsNone(unsupported["standard"])
        self.assertEqual(plain_c, {
            "is_cxx": False,
            "sources": [],
            "standard": None,
        })


if __name__ == "__main__":
    unittest.main()
