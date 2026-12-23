import tempfile
import unittest
from pathlib import Path

from fca.analysis.detect import analyze_project

VCXPROJ = """<Project xmlns="http://schemas.microsoft.com/developer/msbuild/2003">
  <PropertyGroup Label="Configuration"><ConfigurationType>Application</ConfigurationType></PropertyGroup>
  <PropertyGroup><TargetName>viewer</TargetName></PropertyGroup>
  <ItemGroup>
    <ClCompile Include="src\\main.cpp" />
    <ClCompile Include="src\\util.c" />
    <ClCompile Include="src\\missing.cpp" />
    <ClInclude Include="src\\util.h" />
  </ItemGroup>
  <ItemDefinitionGroup>
    <ClCompile>
      <PreprocessorDefinitions>WIN32;_DEBUG;%(PreprocessorDefinitions)</PreprocessorDefinitions>
      <AdditionalIncludeDirectories>include;$(SolutionDir)other;nothere;%(AdditionalIncludeDirectories)</AdditionalIncludeDirectories>
    </ClCompile>
    <Link><AdditionalDependencies>engine.lib;kernel32.lib;%(AdditionalDependencies)</AdditionalDependencies></Link>
  </ItemDefinitionGroup>
</Project>
"""


def analyze(files: dict[str, str]) -> dict:
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        for name, content in files.items():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content)
        return analyze_project(root)


FILES = {
    "app/viewer.vcxproj": VCXPROJ,
    "app/src/main.cpp": "int main() { return 0; }\n",
    "app/src/util.c": "int util(void) { return 1; }\n",
    "app/src/util.h": "int util(void);\n",
    "app/include/x.h": "",
}


class MsbuildProjectTests(unittest.TestCase):
    def test_vcxproj_becomes_a_target_with_root_relative_paths(self):
        result = analyze(FILES)
        self.assertEqual(result["build_systems"], ["MSBuild"])
        self.assertEqual(result["targets"], [{
            "name": "viewer",
            "type": "executable",
            "sources": ["app/src/main.cpp", "app/src/util.c"],
            "include_dirs": ["app/include"],
            "defines": ["WIN32", "_DEBUG"],
        }])
        self.assertEqual(result["link_libraries"], ["engine.lib"])

    def test_library_projects_are_not_executables(self):
        files = dict(FILES)
        files["app/viewer.vcxproj"] = VCXPROJ.replace("Application", "StaticLibrary")
        self.assertEqual(analyze(files)["targets"][0]["type"], "library")

    def test_target_name_falls_back_to_the_file_name(self):
        files = dict(FILES)
        files["app/viewer.vcxproj"] = VCXPROJ.replace("<PropertyGroup><TargetName>viewer</TargetName></PropertyGroup>", "")
        self.assertEqual(analyze(files)["targets"][0]["name"], "viewer")

    def test_several_projects_give_several_targets(self):
        files = dict(FILES)
        files["tool/tool.vcxproj"] = VCXPROJ.replace("viewer", "tool")
        files["tool/src/main.cpp"] = "int main() { return 0; }\n"
        names = sorted(item["name"] for item in analyze(files)["targets"])
        self.assertEqual(names, ["tool", "viewer"])

    def test_malformed_projects_are_skipped(self):
        files = {"bad/bad.vcxproj": "<Project>", "bad/a.cpp": "int a() { return 0; }\n"}
        result = analyze(files)
        self.assertEqual(result["targets"], [])
        self.assertEqual(result["build_systems"], ["MSBuild"])

    def test_other_build_systems_take_precedence(self):
        files = dict(FILES)
        files["CMakeLists.txt"] = "project(p)\nadd_executable(p app/src/main.cpp)\n"
        result = analyze(files)
        self.assertEqual(result["build_systems"], ["CMake"])
        self.assertEqual([item["name"] for item in result["targets"]], ["p"])


if __name__ == "__main__":
    unittest.main()
