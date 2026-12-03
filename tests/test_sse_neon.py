import unittest

from fca.rules.sse_neon import map_sse_intrinsics


class MapSseIntrinsicsTests(unittest.TestCase):
    def test_translates_supported_intrinsics_type_and_include(self):
        source = (
            "#include <xmmintrin.h>\n"
            "void blend(const float *input, float *output) {\n"
            "    __m128 value = _mm_loadu_ps(input);\n"
            "    __m128 scale = _mm_set1_ps(2.0f);\n"
            "    __m128 result = _mm_mul_ps(value, scale);\n"
            "    result = _mm_add_ps(result, value);\n"
            "    result = _mm_sub_ps(result, scale);\n"
            "    _mm_storeu_ps(output, result);\n"
            "}\n"
        )
        expected = (
            "#include <arm_neon.h>\n"
            "void blend(const float *input, float *output) {\n"
            "    float32x4_t value = vld1q_f32(input);\n"
            "    float32x4_t scale = vdupq_n_f32(2.0f);\n"
            "    float32x4_t result = vmulq_f32(value, scale);\n"
            "    result = vaddq_f32(result, value);\n"
            "    result = vsubq_f32(result, scale);\n"
            "    vst1q_f32(output, result);\n"
            "}\n"
        )

        self.assertEqual(map_sse_intrinsics(source), (expected, []))
        self.assertEqual(map_sse_intrinsics(expected), (expected, []))

    def test_preserves_and_reports_unique_unsupported_intrinsics(self):
        source = (
            "__m128 combine(__m128 left, __m128 right) {\n"
            "    __m128 shuffled = _mm_shuffle_ps(left, right, 0);\n"
            "    __m128 divided = _mm_div_ps(shuffled, right);\n"
            "    return _mm_shuffle_ps(divided, right, 0);\n"
            "}\n"
        )
        expected = (
            "float32x4_t combine(float32x4_t left, float32x4_t right) {\n"
            "    float32x4_t shuffled = _mm_shuffle_ps(left, right, 0);\n"
            "    float32x4_t divided = _mm_div_ps(shuffled, right);\n"
            "    return _mm_shuffle_ps(divided, right, 0);\n"
            "}\n"
        )

        self.assertEqual(
            map_sse_intrinsics(source),
            (expected, ["_mm_div_ps", "_mm_shuffle_ps"]),
        )

    def test_ignores_comments_literals_and_quoted_headers(self):
        source = (
            "// #include <xmmintrin.h>\n"
            "// __m128 value = _mm_add_ps(value, _mm_div_ps(value, scale));\n"
            "/* _mm_sub_ps(left, right); __m128 value; */\n"
            "const char *quoted = \"_mm_mul_ps __m128 _mm_xor_ps\";\n"
            "const char *raw = R\"tag(_mm_loadu_ps _mm_hadd_ps)tag\";\n"
            "#include \"xmmintrin.h\"\n"
        )

        self.assertEqual(map_sse_intrinsics(source), (source, []))

    def test_does_not_replace_parts_of_longer_identifiers(self):
        source = (
            "__m128i integer;\n"
            "__m128d doubles;\n"
            "my__m128 custom_type;\n"
            "prefix_mm_add_ps(left, right);\n"
            "_mm_add_ps_extra(left, right);\n"
        )

        self.assertEqual(
            map_sse_intrinsics(source),
            (source, ["_mm_add_ps_extra"]),
        )

    def test_preserves_include_spacing_and_line_endings(self):
        source = "  # include  <xmmintrin.h>\r\n__m128 value;\r\n"
        expected = "  # include  <arm_neon.h>\r\nfloat32x4_t value;\r\n"

        self.assertEqual(map_sse_intrinsics(source), (expected, []))

    def test_preserves_unrelated_and_empty_sources(self):
        for source in ("", "float value = left + right;\n", "#include <arm_neon.h>\n"):
            with self.subTest(source=source):
                self.assertEqual(map_sse_intrinsics(source), (source, []))


if __name__ == "__main__":
    unittest.main()
