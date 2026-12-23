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
            "defines": [],
            "type": None,
            "name": None,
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
            "defines": [],
            "type": None,
            "name": None,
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
        empty = {"configurations": [], "sources": [], "includes": [], "libs": [], "defines": [], "type": None, "name": None}

        self.assertEqual(parse_vcxproj(unrelated), empty)
        self.assertEqual(parse_vcxproj(foreign), empty)
        self.assertEqual(parse_vcxproj(not_a_project), empty)


    def test_reads_defines_type_and_name(self):
        xml_text = """
<Project xmlns="http://schemas.microsoft.com/developer/msbuild/2003">
  <PropertyGroup Label="Globals"><RootNamespace>Viewer</RootNamespace></PropertyGroup>
  <PropertyGroup Label="Configuration"><ConfigurationType>Application</ConfigurationType></PropertyGroup>
  <PropertyGroup><TargetName>viewer</TargetName></PropertyGroup>
  <ItemDefinitionGroup>
    <ClCompile>
      <PreprocessorDefinitions>WIN32;_DEBUG;$(Custom);MODE=2;%(PreprocessorDefinitions)</PreprocessorDefinitions>
    </ClCompile>
  </ItemDefinitionGroup>
</Project>
"""
        result = parse_vcxproj(xml_text)
        self.assertEqual(result["defines"], ["MODE=2", "WIN32", "_DEBUG"])
        self.assertEqual(result["type"], "Application")
        self.assertEqual(result["name"], "viewer")

    def test_name_falls_back_to_the_root_namespace(self):
        xml_text = '<Project><PropertyGroup><RootNamespace>Fallback</RootNamespace></PropertyGroup></Project>'
        self.assertEqual(parse_vcxproj(xml_text)["name"], "Fallback")


    def test_character_set_adds_the_matching_definitions(self):
        unicode_project = '<Project><PropertyGroup><CharacterSet>Unicode</CharacterSet></PropertyGroup></Project>'
        multibyte = '<Project><PropertyGroup><CharacterSet>MultiByte</CharacterSet></PropertyGroup></Project>'
        none = '<Project><PropertyGroup><CharacterSet>NotSet</CharacterSet></PropertyGroup></Project>'
        self.assertEqual(parse_vcxproj(unicode_project)["defines"], ["UNICODE", "_UNICODE"])
        self.assertEqual(parse_vcxproj(multibyte)["defines"], ["_MBCS"])
        self.assertEqual(parse_vcxproj(none)["defines"], [])


if __name__ == "__main__":
    unittest.main()
