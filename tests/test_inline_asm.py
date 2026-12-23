import unittest

from fca.analysis.inline_asm import detect_inline_asm


class DetectInlineAsmTests(unittest.TestCase):
    def test_reads_gcc_statements_with_qualifiers(self):
        source = (
            "void f() {\n"
            '    asm("mov %eax, %ebx");\n'
            '    __asm__ __volatile__("movq %%rax, %0" : "=r"(x));\n'
            '    asm volatile ("nop");\n'
            "}\n"
        )
        self.assertEqual(
            detect_inline_asm(source),
            [
                {"line": 2, "kind": "gcc", "arch": "x86"},
                {"line": 3, "kind": "gcc", "arch": "x86"},
                {"line": 4, "kind": "gcc", "arch": "desconocida"},
            ],
        )

    def test_reads_msvc_blocks_and_single_lines(self):
        source = "void f() {\n    __asm {\n        mov eax, 1\n        add eax, 2\n    }\n    __asm mov ebx, 3\n}\n"
        self.assertEqual(
            detect_inline_asm(source),
            [{"line": 2, "kind": "msvc", "arch": "x86"}, {"line": 6, "kind": "msvc", "arch": "x86"}],
        )

    def test_detects_arm_and_x86_architectures(self):
        self.assertEqual(detect_inline_asm('asm("ldr r1, [r2]");')[0]["arch"], "arm")
        self.assertEqual(detect_inline_asm('asm("str r3, [sp]");')[0]["arch"], "arm")
        self.assertEqual(detect_inline_asm('asm("mov r0, #1");')[0]["arch"], "arm")
        self.assertEqual(detect_inline_asm('asm("movaps %xmm0, %xmm1");')[0]["arch"], "x86")
        self.assertEqual(detect_inline_asm('asm("mov %1, %0");')[0]["arch"], "x86")
        self.assertEqual(detect_inline_asm('asm("dmb ish");')[0]["arch"], "desconocida")

    def test_does_not_mistake_longer_words_for_registers(self):
        self.assertEqual(detect_inline_asm('asm("nop; strlen_like; r05");')[0]["arch"], "desconocida")

    def test_ignores_comments_and_strings(self):
        source = (
            '// asm("mov eax, 1");\n'
            '/* __asm { mov eax, 1 } */\n'
            'const char *s = "asm(\\"nop\\") __asm mov eax, 1";\n'
        )
        self.assertEqual(detect_inline_asm(source), [])

    def test_ignores_identifiers_and_lookalikes(self):
        source = "int asm = 1; int my_asm(int x); obj.asm(1); p->asm(2); int asm_flag = 0; xasm(3);\n"
        self.assertEqual(detect_inline_asm(source), [])

    def test_msvc_keyword_without_instructions_is_skipped(self):
        self.assertEqual(detect_inline_asm("__asm\n"), [])
        self.assertEqual(detect_inline_asm("__asm"), [])

    def test_reports_multiple_statements_in_source_order(self):
        source = '__asm mov eax, 1\nasm("nop");\n__asm {\n}\n'
        self.assertEqual(
            [(hint["line"], hint["kind"]) for hint in detect_inline_asm(source)],
            [(1, "msvc"), (2, "gcc"), (3, "msvc")],
        )

    def test_empty_source(self):
        self.assertEqual(detect_inline_asm(""), [])


if __name__ == "__main__":
    unittest.main()
