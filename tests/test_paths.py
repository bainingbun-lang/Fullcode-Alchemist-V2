import unittest

from fca.analysis.paths import find_hardcoded_paths


class FindHardcodedPathsTests(unittest.TestCase):
    def test_finds_windows_absolute_and_cwd_relative_literals(self):
        source = (
            '#include "/usr/include/ignored.h"\n'
            'FILE *saved = fopen("C:\\\\datos\\\\partida.sav", "rb");\n'
            'std::ifstream config("/home/usuario/config.cfg");\n'
            'SDL_RWops *image = SDL_RWFromFile("./assets/player.bmp", "rb");\n'
        )

        result = find_hardcoded_paths(source)

        self.assertEqual(result, [
            {"path": "C:\\datos\\partida.sav", "kind": "windows", "line": 2},
            {"path": "/home/usuario/config.cfg", "kind": "absoluta", "line": 3},
            {"path": "./assets/player.bmp", "kind": "relativa-cwd", "line": 4},
        ])

    def test_ignores_comments_includes_and_non_path_literals(self):
        source = (
            '// fopen("/home/comentado", "r");\n'
            '/* SDL_RWFromFile("./oculto", "rb"); */\n'
            '# include /* comentario */ "/usr/share/ignored"\n'
            '#include_next "/opt/ignored"\n'
            'const char *asset = "assets/player.bmp";\n'
            'const char *url = "https://example.test/home/usuario";\n'
            "char slash = '/';\n"
        )

        self.assertEqual(find_hardcoded_paths(source), [])

    def test_reads_raw_literals_and_preserves_source_order_and_lines(self):
        source = (
            'std::ofstream output(R"(C:/datos/salida.txt)");\n'
            'auto shared = fopen(R"(\\\\servidor\\recurso\\a.txt)", "r");\n'
            '\n'
            'auto parent = std::ifstream(R"tag(../assets/config.cfg)tag");\n'
        )

        result = find_hardcoded_paths(source)

        self.assertEqual(result, [
            {"path": "C:/datos/salida.txt", "kind": "windows", "line": 1},
            {"path": "\\\\servidor\\recurso\\a.txt", "kind": "windows", "line": 2},
            {"path": "../assets/config.cfg", "kind": "relativa-cwd", "line": 4},
        ])


if __name__ == "__main__":
    unittest.main()
