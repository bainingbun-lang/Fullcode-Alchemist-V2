import unittest

from fca.analysis.memory_hints import detect_memory_hints


class DetectMemoryHintsTests(unittest.TestCase):
    def test_reports_large_malloc_with_its_line(self):
        hints = detect_memory_hints("int x;\nvoid *p = malloc(2097152);\n")
        self.assertEqual(hints, [{"line": 2, "kind": "malloc_grande", "api": "malloc"}])

    def test_evaluates_literal_products_and_shifts(self):
        for expression in ("1024 * 1024 * 2", "2 << 20", "(64 << 20)", "0x200000", "4096u * 1024"):
            with self.subTest(expression=expression):
                self.assertEqual(len(detect_memory_hints(f"malloc({expression});")), 1)

    def test_limit_is_exclusive(self):
        self.assertEqual(detect_memory_hints("malloc(1048576);"), [])
        self.assertEqual(len(detect_memory_hints("malloc(1048577);")), 1)

    def test_calloc_and_realloc_use_their_size_arguments(self):
        self.assertEqual(detect_memory_hints("calloc(1024, 2048);")[0]["api"], "calloc")
        self.assertEqual(detect_memory_hints("calloc(10, 20);"), [])
        self.assertEqual(detect_memory_hints("realloc(buffer, 4 << 20);")[0]["api"], "realloc")
        self.assertEqual(detect_memory_hints("realloc(5000000, 16);"), [])

    def test_ignores_malloc_with_non_literal_size(self):
        self.assertEqual(detect_memory_hints("malloc(count * sizeof(int)); malloc(n);"), [])

    def test_reports_platform_allocation_apis(self):
        source = "VirtualAlloc(0, n, 0, 0);\nmmap(0, n, 1, 2, -1, 0);\naligned_alloc(64, 128);\nVirtualAllocEx(h, 0, n, 0, 0);\n"
        self.assertEqual(
            [(hint["line"], hint["kind"], hint["api"]) for hint in detect_memory_hints(source)],
            [
                (1, "virtualalloc", "VirtualAlloc"),
                (2, "mmap", "mmap"),
                (3, "aligned_alloc", "aligned_alloc"),
                (4, "virtualalloc", "VirtualAllocEx"),
            ],
        )

    def test_ignores_comments_and_strings(self):
        source = "// mmap(0, 1)\n/* malloc(9999999) */\nconst char *s = \"VirtualAlloc(\"; char c = 'x';\n"
        self.assertEqual(detect_memory_hints(source), [])

    def test_ignores_lookalike_names_and_members(self):
        source = "munmap(p, n); my_mmap(1); pool.malloc(9999999); obj->mmap(1); xaligned_alloc(1, 2); fast_malloc(9999999);"
        self.assertEqual(detect_memory_hints(source), [])

    def test_empty_source(self):
        self.assertEqual(detect_memory_hints(""), [])


if __name__ == "__main__":
    unittest.main()
