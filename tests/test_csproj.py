import unittest
import xml.etree.ElementTree as ET

from fca.analysis.csproj import parse_csproj


class ParseCsprojTests(unittest.TestCase):
    def test_reads_sdk_style_project(self):
        result = parse_csproj(
            '<Project Sdk="Microsoft.NET.Sdk">'
            "<PropertyGroup>"
            "<OutputType>WinExe</OutputType>"
            "<TargetFramework>net8.0-windows</TargetFramework>"
            "<UseWindowsForms>true</UseWindowsForms>"
            "</PropertyGroup>"
            "<ItemGroup>"
            '<PackageReference Include="Newtonsoft.Json" Version="13.0.3" />'
            '<PackageReference Include="Serilog"><Version>3.1.0</Version></PackageReference>'
            "</ItemGroup>"
            "</Project>"
        )
        self.assertEqual(result["target_frameworks"], ["net8.0-windows"])
        self.assertEqual(result["output_type"], "WinExe")
        self.assertEqual(
            result["packages"],
            [{"name": "Newtonsoft.Json", "version": "13.0.3"}, {"name": "Serilog", "version": "3.1.0"}],
        )
        self.assertTrue(result["uses_winforms"])

    def test_reads_multiple_target_frameworks(self):
        result = parse_csproj(
            "<Project><PropertyGroup>"
            "<TargetFrameworks>net6.0; net8.0;net6.0</TargetFrameworks>"
            "<OutputType>library</OutputType>"
            "</PropertyGroup></Project>"
        )
        self.assertEqual(result["target_frameworks"], ["net6.0", "net8.0"])
        self.assertEqual(result["output_type"], "Library")

    def test_reads_legacy_namespaced_project(self):
        result = parse_csproj(
            '<Project xmlns="http://schemas.microsoft.com/developer/msbuild/2003">'
            "<PropertyGroup><OutputType>Exe</OutputType></PropertyGroup>"
            '<ItemGroup><PackageReference Include="Lib" Version="1.0" /></ItemGroup>'
            "</Project>"
        )
        self.assertEqual(result["output_type"], "Exe")
        self.assertEqual(result["packages"], [{"name": "Lib", "version": "1.0"}])

    def test_avoids_false_positives(self):
        result = parse_csproj(
            "<Project><PropertyGroup>"
            "<OutputType>Banana</OutputType>"
            "<UseWindowsForms>false</UseWindowsForms>"
            "<UseWPF>true</UseWPF>"
            "</PropertyGroup><ItemGroup>"
            '<ProjectReference Include="Other.csproj" />'
            '<PackageReference Include="" Version="1" />'
            '<PackageReference Include="NoVersion" />'
            '<PackageReference Include="NoVersion" Version="2" />'
            "</ItemGroup></Project>"
        )
        self.assertIsNone(result["output_type"])
        self.assertFalse(result["uses_winforms"])
        self.assertEqual(result["packages"], [{"name": "NoVersion", "version": ""}])

    def test_non_project_root_and_malformed_xml(self):
        self.assertEqual(
            parse_csproj("<Other/>"),
            {"target_frameworks": [], "output_type": None, "packages": [], "uses_winforms": False},
        )
        with self.assertRaises(ET.ParseError):
            parse_csproj("<Project>")


if __name__ == "__main__":
    unittest.main()
