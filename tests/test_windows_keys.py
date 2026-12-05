import tempfile
import unittest
from pathlib import Path

from fca.analysis.detect import analyze_project


MAKEFILE = "game: main.cpp\n\tg++ main.cpp -o game\n"


class WindowsKeysTests(unittest.TestCase):
    def analyze(self, files):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name, text in files.items():
                (root / name).write_text(text, encoding="utf-8")
            return analyze_project(root)["input"]["keys"]

    def test_direct_virtual_key_use(self):
        keys = self.analyze({
            "Makefile": MAKEFILE,
            "main.cpp": "int main() { return GetAsyncKeyState(VK_LEFT) & VK_ESCAPE; }\n",
        })
        self.assertEqual(keys, ["ESCAPE", "LEFT"])

    def test_alias_counts_only_when_used(self):
        header = "#define KEY_LEFT VK_LEFT\n#define KEY_RIGHT VK_RIGHT\n#define KEY_SPACE VK_SPACE\n"
        keys = self.analyze({
            "Makefile": MAKEFILE,
            "keys.h": header,
            "main.cpp": '#include "keys.h"\nint main() { return IsKeyDown(KEY_LEFT) + IsKeyDown(KEY_SPACE); }\n',
        })
        self.assertEqual(keys, ["LEFT", "SPACE"])

    def test_definitions_alone_add_nothing(self):
        keys = self.analyze({
            "Makefile": MAKEFILE,
            "keys.h": "#define KEY_LEFT VK_LEFT\n",
            "main.cpp": "int main() { return 0; }\n",
        })
        self.assertEqual(keys, [])

    def test_comments_and_strings_are_ignored(self):
        keys = self.analyze({
            "Makefile": MAKEFILE,
            "main.cpp": 'int main() { // VK_LEFT\n const char *s = "VK_UP"; return 0; }\n',
        })
        self.assertEqual(keys, [])


if __name__ == "__main__":
    unittest.main()
