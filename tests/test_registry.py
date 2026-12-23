import unittest

from fca.analysis.registry import detect_registry


class DetectRegistryTests(unittest.TestCase):
    def test_finds_supported_calls_in_source_order_with_lines_and_hives(self):
        source = (
            "HKEY key;\n"
            "RegOpenKeyEx(HKEY_CURRENT_USER, \"Software\", 0, KEY_READ, &key);\n"
            "RegCreateKeyEx(HKEY_LOCAL_MACHINE, \"Software\", 0, NULL, 0, "
            "KEY_WRITE, NULL, &key, NULL);\n"
            "RegSetValueEx(key, \"Volume\", 0, REG_DWORD, data, size);\n"
            "RegQueryValueEx(key, \"Volume\", NULL, NULL, data, &size);\n"
            "RegDeleteKey(HKEY_CLASSES_ROOT, \"Software\\\\Demo\");\n"
            "RegCloseKey(key);\n"
        )

        self.assertEqual(detect_registry(source), [
            {"line": 2, "function": "RegOpenKeyEx", "hive": "HKEY_CURRENT_USER"},
            {"line": 3, "function": "RegCreateKeyEx", "hive": "HKEY_LOCAL_MACHINE"},
            {"line": 4, "function": "RegSetValueEx", "hive": None},
            {"line": 5, "function": "RegQueryValueEx", "hive": None},
            {"line": 6, "function": "RegDeleteKey", "hive": "HKEY_CLASSES_ROOT"},
            {"line": 7, "function": "RegCloseKey", "hive": None},
        ])

    def test_ignores_comments_and_c_or_cxx_literals(self):
        source = (
            "// RegOpenKeyEx(HKEY_CURRENT_USER, path, 0, access, &key);\n"
            "/* RegCreateKeyEx(HKEY_LOCAL_MACHINE, path, 0, NULL, 0, access,\n"
            "   NULL, &key, NULL); RegCloseKey(key); */\n"
            "const char *quoted = \"RegSetValueEx(HKEY_CURRENT_USER, value);\";\n"
            "const char *escaped = \"\\\" RegQueryValueEx(HKEY_USERS, value);\";\n"
            "const char *raw = R\"reg(RegDeleteKey(HKEY_CURRENT_CONFIG, path);)reg\";\n"
            "const wchar_t *wide = LR\"reg(RegCloseKey(HKEY_CURRENT_USER);)reg\";\n"
        )

        self.assertEqual(detect_registry(source), [])

    def test_ignores_longer_identifiers_non_calls_and_qualified_cpp_calls(self):
        source = (
            "prefix_RegOpenKeyEx(HKEY_CURRENT_USER, path, 0, access, &key);\n"
            "RegCreateKeyExW(HKEY_LOCAL_MACHINE, path, 0, NULL, 0, access, "
            "NULL, &key, NULL);\n"
            "RegSetValueEx2(key, value, data);\n"
            "auto query = RegQueryValueEx;\n"
            "auto close = &RegCloseKey;\n"
            "settings.RegDeleteKey(HKEY_CURRENT_USER, path);\n"
            "settings->RegOpenKeyEx(HKEY_CURRENT_USER, path, 0, access, &key);\n"
            "wrapper::RegCreateKeyEx(HKEY_LOCAL_MACHINE, path);\n"
        )

        self.assertEqual(detect_registry(source), [])

    def test_reports_only_hives_on_the_function_name_line(self):
        source = (
            "\r\n"
            "RegOpenKeyEx(\r\n"
            "    HKEY_CURRENT_USER, path, 0, access, &key);\r\n"
            "RegCloseKey(key); // HKEY_LOCAL_MACHINE\r\n"
            "::RegDeleteKey (HKEY_USERS, path);\r\n"
        )

        self.assertEqual(detect_registry(source), [
            {"line": 2, "function": "RegOpenKeyEx", "hive": None},
            {"line": 4, "function": "RegCloseKey", "hive": None},
            {"line": 5, "function": "RegDeleteKey", "hive": "HKEY_USERS"},
        ])

    def test_empty_and_unrelated_sources_have_no_detections(self):
        self.assertEqual(detect_registry(""), [])
        self.assertEqual(detect_registry(
            "HKEY key;\n"
            "RegFlushKey(key);\n"
            "auto key_type = HKEY_LOCAL_MACHINE;\n"
        ), [])


if __name__ == "__main__":
    unittest.main()
