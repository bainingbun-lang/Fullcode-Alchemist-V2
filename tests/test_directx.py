import unittest

from fca.analysis.directx import detect_directx


class DetectDirectXTests(unittest.TestCase):
    def test_reads_headers_apis_and_the_highest_version(self):
        result = detect_directx(
            "#include <d3d9.h>\n#include <d3d11.h>\n#include <dxgi.h>\n#include <d3dcompiler.h>\n"
            "void f() { Direct3DCreate9(D3D_SDK_VERSION); D3D11CreateDevice(0); CreateDXGIFactory(0, 0); }\n"
        )
        self.assertEqual(result["version"], 11)
        self.assertEqual(result["headers"], ["d3d11.h", "d3d9.h", "d3dcompiler.h", "dxgi.h"])
        self.assertEqual(result["apis"], ["CreateDXGIFactory", "D3D11CreateDevice", "Direct3DCreate9"])

    def test_picks_directx_12_over_lower_versions(self):
        result = detect_directx("#include <d3d11.h>\n#include <d3d12.h>\nD3D12CreateDevice(0, 0, 0, 0);\n")
        self.assertEqual(result["version"], 12)
        self.assertEqual(result["apis"], ["D3D12CreateDevice"])

    def test_accepts_include_paths_header_case_and_global_api_calls(self):
        result = detect_directx(
            '#include "third_party/DirectX/D3D11.H"\n#  include <Windows\\D3D9.h>\n'
            "int main() { ::D3D11CreateDevice(0); return ::Direct3DCreate9(32) != 0; }\n"
        )
        self.assertEqual(result["headers"], ["d3d11.h", "d3d9.h"])
        self.assertEqual(result["apis"], ["D3D11CreateDevice", "Direct3DCreate9"])
        self.assertEqual(result["version"], 11)

    def test_version_comes_from_apis_when_headers_are_missing(self):
        self.assertEqual(detect_directx("Direct3DCreate9(1);")["version"], 9)
        self.assertEqual(detect_directx("D3D12CreateDevice();")["version"], 12)

    def test_dxgi_alone_has_no_version(self):
        result = detect_directx("#include <dxgi.h>\nCreateDXGIFactory(0, 0);\n")
        self.assertIsNone(result["version"])
        self.assertEqual(result["headers"], ["dxgi.h"])

    def test_ignores_comments_and_strings(self):
        result = detect_directx(
            "// #include <d3d12.h>\n/* D3D11CreateDevice(0) */\n"
            'const char *s = "Direct3DCreate9"; char c = \'x\';\n'
        )
        self.assertEqual(result, {"version": None, "headers": [], "apis": []})

    def test_ignores_lookalike_headers_and_names(self):
        result = detect_directx(
            "#include <d3d11shader.h>\n#include <my_d3d11.h.bak>\n#include <d3d9.hpp>\n"
            "MyD3D11CreateDevice(); obj.Direct3DCreate9(); p->D3D12CreateDevice(); CreateDXGIFactory2(0);\n"
        )
        self.assertEqual(result, {"version": None, "headers": [], "apis": []})

    def test_empty_source(self):
        self.assertEqual(detect_directx(""), {"version": None, "headers": [], "apis": []})


if __name__ == "__main__":
    unittest.main()
