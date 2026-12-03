import unittest

from fca.analysis.vcxproj import parse_vcxproj


class ParseVcxprojTests(unittest.TestCase):
    def test_reads_namespaced_project_and_removes_duplicate_settings(self):
        xml_text = """
<Project ToolsVersion="17.0" xmlns="http://schemas.microsoft.com/developer/msbuild/2003">
  <ItemGroup Label="ProjectConfigurations">
    <ProjectConfiguration Include="Release|x64" />
    <ProjectConfiguration Include="Debug|x64" />
    <ProjectConfiguration Include="Debug|Win32" />
  </ItemGroup>
  <ItemGroup>
    <ClCompile Include="src\\window.cpp" />
    <ClCompile Include="src\\main.cpp" />
    <ClInclude Include="src\\window.h" />
  </ItemGroup>
  <ItemDefinitionGroup>
    <ClCompile>
      <AdditionalIncludeDirectories>include;src\\generated;%(AdditionalIncludeDirectories)</AdditionalIncludeDirectories>
    </ClCompile>
    <Link>
      <AdditionalDependencies>engine.lib;kernel32.lib;USER32.LIB;%(AdditionalDependencies)</AdditionalDependencies>
    </Link>
  </ItemDefinitionGroup>
  <ItemDefinitionGroup>
    <ClCompile>
      <AdditionalIncludeDirectories>include;third_party\\include</AdditionalIncludeDirectories>
    </ClCompile>
    <Link>
      <AdditionalDependencies>engine.lib;graphics.lib;gdi32.lib</AdditionalDependencies>
    </Link>
  </ItemDefinitionGroup>
  <ItemGroup>
    <ClCompile Include="src\\main.cpp" />
  </ItemGroup>
</Project>
"""

        self.assertEqual(parse_vcxproj(xml_text), {
            "configurations": ["Debug|Win32", "Debug|x64", "Release|x64"],
            "sources": ["src\\main.cpp", "src\\window.cpp"],
            "includes": ["include", "src\\generated", "third_party\\include"],
            "libs": ["engine.lib", "graphics.lib"],
        })

    def test_reads_unnamespaced_xml_and_ignores_empty_and_inherited_values(self):
        xml_text = """
<Project>
  <ItemGroup>
    <ProjectConfiguration Include=" Release|ARM64 " />
    <ProjectConfiguration />
    <ClCompile Include="" />
    <ClCompile />
    <ClCompile Include="main.cc" />
  </ItemGroup>
  <ItemDefinitionGroup>
    <ClCompile>
      <AdditionalIncludeDirectories> ; native/include ; ;$(SDK_ROOT)/include;</AdditionalIncludeDirectories>
    </ClCompile>
    <Link>
      <AdditionalDependencies>C:\\Windows\\System32\\Kernel32.lib;custom.lib;;%(AdditionalDependencies)</AdditionalDependencies>
    </Link>
  </ItemDefinitionGroup>
</Project>
"""

        self.assertEqual(parse_vcxproj(xml_text), {
            "configurations": ["Release|ARM64"],
            "sources": ["main.cc"],
            "includes": ["$(SDK_ROOT)/include", "native/include"],
            "libs": ["custom.lib"],
        })

    def test_ignores_other_documents_and_foreign_namespaces(self):
        unrelated = """
<Project>
  <ItemGroup>
    <ClInclude Include="header.h" />
    <ClCompile Remove="header.h" />
  </ItemGroup>
</Project>
"""
        foreign = """
<Project xmlns="urn:example:other">
  <ItemGroup>
    <ProjectConfiguration Include="Debug|x64" />
    <ClCompile Include="hidden.cpp" />
    <AdditionalIncludeDirectories>hidden</AdditionalIncludeDirectories>
    <AdditionalDependencies>hidden.lib</AdditionalDependencies>
  </ItemGroup>
</Project>
"""
        not_a_project = """
<Document>
  <ProjectConfiguration Include="Debug|x64" />
  <ClCompile Include="hidden.cpp" />
</Document>
"""
        empty = {"configurations": [], "sources": [], "includes": [], "libs": []}

        self.assertEqual(parse_vcxproj(unrelated), empty)
        self.assertEqual(parse_vcxproj(foreign), empty)
        self.assertEqual(parse_vcxproj(not_a_project), empty)


if __name__ == "__main__":
    unittest.main()
