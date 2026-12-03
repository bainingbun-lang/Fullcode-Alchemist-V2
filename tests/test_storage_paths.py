import unittest

from fca.rules.storage_paths import rewrite_storage_paths


class RewriteStoragePathsTests(unittest.TestCase):
    def test_wraps_relative_paths_in_supported_file_calls(self):
        source = (
            'FILE *input = fopen("saves/checkpoint.sav", "rb");\n'
            'std::ifstream settings("settings.cfg");\n'
            'std::ofstream output( "saves/result.sav", std::ios::binary );\n'
        )
        expected = (
            'FILE *input = fopen(fca_storage_path("saves/checkpoint.sav"), "rb");\n'
            'std::ifstream settings(fca_storage_path("settings.cfg"));\n'
            'std::ofstream output( fca_storage_path("saves/result.sav"), '
            'std::ios::binary );\n'
        )

        self.assertEqual(rewrite_storage_paths(source), (expected, [
            {"line": 1, "path": "saves/checkpoint.sav"},
            {"line": 2, "path": "settings.cfg"},
            {"line": 3, "path": "saves/result.sav"},
        ]))
        self.assertEqual(rewrite_storage_paths(expected), (expected, []))

    def test_preserves_absolute_paths_and_literals_outside_supported_calls(self):
        source = (
            'fopen("/var/lib/example/save.sav", "rb");\n'
            r'fopen("C:\\saves\\save.sav", "wb");' + '\n'
            r'fopen("C:relative.sav", "wb");' + '\n'
            r'fopen("\\\\server\\share\\save.sav", "rb");' + '\n'
            r'std::ifstream rooted("\\save.sav");' + '\n'
            'std::ofstream unix(R"(/home/user/save.sav)");\n'
            'const char *standalone = "saves/standalone.sav";\n'
            'remove("saves/old.sav");\n'
            'std::fstream both("saves/both.sav");\n'
        )

        self.assertEqual(rewrite_storage_paths(source), (source, []))

    def test_ignores_comments_longer_identifiers_and_nonliteral_arguments(self):
        non_code = (
            '// fopen("saves/commented.sav", "rb");\n'
            '/* std::ifstream input("saves/block.sav"); */\n'
            'const char *text = "fopen(\\"saves/quoted.sav\\", \\"rb\\");";\n'
        )
        unchanged = (
            'my_fopen("saves/prefix.sav", "rb");\n'
            'fopen64("saves/suffix.sav", "rb");\n'
            'std::ifstream_helper input("saves/helper.sav");\n'
            'std::ifstream input(variable_path);\n'
            'fopen(path, "saves/mode.sav");\n'
            'std::ofstream output("saves/" + filename);\n'
        )
        live = 'fopen("saves/live.sav", "wb");\n'
        expected_live = 'fopen(fca_storage_path("saves/live.sav"), "wb");\n'

        self.assertEqual(
            rewrite_storage_paths(non_code + unchanged + live),
            (non_code + unchanged + expected_live, [
                {"line": 10, "path": "saves/live.sav"},
            ]),
        )

    def test_supports_comments_multiline_calls_raw_and_concatenated_literals(self):
        source = (
            'std::ofstream output /* stream */ (\n'
            '    R"save(saves/raw.sav)save"\n'
            ');\n'
            'fopen /* path */ (u8"saves/" "slot.sav", "wb");\r\n'
        )
        expected = (
            'std::ofstream output /* stream */ (\n'
            '    fca_storage_path(R"save(saves/raw.sav)save")\n'
            ');\n'
            'fopen /* path */ (fca_storage_path(u8"saves/" "slot.sav"), "wb");\r\n'
        )

        self.assertEqual(rewrite_storage_paths(source), (expected, [
            {"line": 2, "path": "saves/raw.sav"},
            {"line": 4, "path": "saves/slot.sav"},
        ]))

    def test_returns_empty_source_unchanged(self):
        self.assertEqual(rewrite_storage_paths(""), ("", []))


if __name__ == "__main__":
    unittest.main()
