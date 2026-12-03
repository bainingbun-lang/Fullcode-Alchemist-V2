import unittest

from fca.rules.hlsl_glsl import convert_hlsl_basic


class ConvertHlslBasicTests(unittest.TestCase):
    def test_translates_vector_and_matrix_types(self):
        source = "float2 uv; float3 n; float4 color; float4x4 world;"
        self.assertEqual(convert_hlsl_basic(source), "vec2 uv; vec3 n; vec4 color; mat4 world;")

    def test_translates_lerp_and_frac_calls(self):
        source = "x = lerp(a, b, t) + frac(p);"
        self.assertEqual(convert_hlsl_basic(source), "x = mix(a, b, t) + fract(p);")

    def test_translates_simple_saturate(self):
        self.assertEqual(convert_hlsl_basic("y = saturate(x * 2.0);"), "y = clamp(x * 2.0, 0.0, 1.0);")

    def test_swaps_simple_mul_operands(self):
        self.assertEqual(convert_hlsl_basic("p = mul(world, pos);"), "p = (pos * world);")

    def test_translates_only_the_innermost_simple_call(self):
        source = "a = saturate(dot(n, l)); b = mul(m, mul(n, v));"
        self.assertEqual(convert_hlsl_basic(source), "a = saturate(dot(n, l)); b = mul(m, (v * n));")

    def test_does_not_touch_identifiers(self):
        source = "float my_float2; int lerped; float fracture = saturated; float float22;"
        self.assertEqual(convert_hlsl_basic(source), source)

    def test_does_not_touch_comments(self):
        source = "// float4 lerp(a, b, t)\n/* saturate(x) mul(a, b) */\nfloat3 v;\n"
        self.assertEqual(convert_hlsl_basic(source), "// float4 lerp(a, b, t)\n/* saturate(x) mul(a, b) */\nvec3 v;\n")

    def test_lerp_without_call_is_kept(self):
        self.assertEqual(convert_hlsl_basic("float lerp;"), "float lerp;")

    def test_is_idempotent_and_handles_empty_text(self):
        once = convert_hlsl_basic("float4 c = saturate(x);")
        self.assertEqual(convert_hlsl_basic(once), once)
        self.assertEqual(convert_hlsl_basic(""), "")


if __name__ == "__main__":
    unittest.main()
