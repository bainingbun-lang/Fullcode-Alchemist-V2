import unittest

from fca.analysis.win32 import detect_win32


class DetectWin32Tests(unittest.TestCase):
    def test_finds_header_entry_and_sorted_unique_apis(self):
        source = (
            "#include <windows.h>\n"
            "int WINAPI WinMain(HINSTANCE instance, HINSTANCE previous, "
            "LPSTR command, int show) {\n"
            "    RegisterClass(&window_class);\n"
            "    CreateWindowEx(0, class_name, title, style, 0, 0, 0, 0, "
            "window, menu, instance, nullptr);\n"
            "    CreateWindowEx(0, class_name, title, style, 0, 0, 0, 0, "
            "window, menu, instance, nullptr);\n"
            "    PeekMessage(&message, window, 0, 0, PM_REMOVE);\n"
            "    while (GetMessage(&message, nullptr, 0, 0)) {\n"
            "        DispatchMessage(&message);\n"
            "    }\n"
            "    HMODULE library = LoadLibrary(\"library.dll\");\n"
            "    return 0;\n"
            "}\n"
        )

        self.assertEqual(detect_win32(source), {
            "uses_windows_h": True,
            "entry": "WinMain",
            "apis": [
                "CreateWindowEx",
                "DispatchMessage",
                "GetMessage",
                "LoadLibrary",
                "PeekMessage",
                "RegisterClass",
            ],
        })

    def test_detects_each_supported_entry_definition(self):
        sources = {
            "WinMain": "int APIENTRY WinMain(HINSTANCE instance) { return 0; }\n",
            "wWinMain": (
                "int WINAPI wWinMain(HINSTANCE instance, HINSTANCE previous, "
                "PWSTR command, int show) { return 0; }\n"
            ),
            "main": "int main(int argc, char **argv) { return argc; }\n",
        }

        for expected_entry, source in sources.items():
            with self.subTest(entry=expected_entry):
                self.assertEqual(detect_win32(source)["entry"], expected_entry)

    def test_accepts_quoted_case_insensitive_and_spaced_header_includes(self):
        for directive in (
            '#include "windows.h"\n',
            "# include <Windows.H>\n",
            '#  include  "WINDOWS.H"\n',
        ):
            with self.subTest(directive=directive):
                self.assertTrue(detect_win32(directive)["uses_windows_h"])

    def test_ignores_comments_and_c_or_cxx_literals(self):
        source = (
            "// #include <windows.h>\n"
            "// int main() { LoadLibrary(); }\n"
            "/*\n"
            "#include <windows.h>\n"
            "int WinMain() { CreateWindowEx(); }\n"
            "*/\n"
            "const char *quoted = \"#include <windows.h> "
            "int wWinMain() {} GetMessage();\";\n"
            "const char *escaped = \"\\\" DispatchMessage(); PeekMessage();\";\n"
            "const char *raw = R\"tag(\n"
            "#include \"windows.h\"\n"
            "int main() { RegisterClass(); }\n"
            ")tag\";\n"
            "const wchar_t *wide = LR\"tag(LoadLibrary();)tag\";\n"
        )

        self.assertEqual(detect_win32(source), {
            "uses_windows_h": False,
            "entry": None,
            "apis": [],
        })

    def test_ignores_similar_names_references_calls_and_qualified_apis(self):
        source = (
            "int main_extra() { return 0; }\n"
            "int WinMainExtra() { return 0; }\n"
            "int wWinMainExtra() { return 0; }\n"
            "int main();\n"
            "int invoke() { return main(); }\n"
            "auto entry = &WinMain;\n"
            "int CreateWindowExExtra();\n"
            "MyCreateWindowEx();\n"
            "window.GetMessage();\n"
            "queue->PeekMessage();\n"
            "events::DispatchMessage();\n"
            "auto registrar = &RegisterClass;\n"
            "auto loader = LoadLibrary;\n"
            "#include <windows.h.extra>\n"
            "#include <my_windows.h>\n"
        )

        self.assertEqual(detect_win32(source), {
            "uses_windows_h": False,
            "entry": None,
            "apis": [],
        })

    def test_accepts_global_calls_and_empty_input(self):
        self.assertEqual(detect_win32("::CreateWindowEx();\n"), {
            "uses_windows_h": False,
            "entry": None,
            "apis": ["CreateWindowEx"],
        })
        self.assertEqual(detect_win32(""), {
            "uses_windows_h": False,
            "entry": None,
            "apis": [],
        })


if __name__ == "__main__":
    unittest.main()
