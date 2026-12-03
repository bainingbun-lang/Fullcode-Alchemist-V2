import unittest

from fca.analysis.gradle import parse_gradle


class ParseGradleTests(unittest.TestCase):
    def test_reads_plugins_dependencies_and_java_version(self):
        result = parse_gradle(
            "plugins {\n"
            "    id 'com.android.application'\n"
            "    id(\"org.jetbrains.kotlin.android\")\n"
            "}\n"
            "apply plugin: 'java'\n"
            "sourceCompatibility = '1.8'\n"
            "dependencies {\n"
            "    implementation 'org.libsdl:sdl:2.0'\n"
            "    api(\"com.squareup:okio:3.0\")\n"
            "    compileOnly 'javax.annotation:jsr250-api:1.0'\n"
            "}\n"
        )
        self.assertEqual(result["plugins"], ["com.android.application", "org.jetbrains.kotlin.android", "java"])
        self.assertEqual(
            result["dependencies"],
            ["org.libsdl:sdl:2.0", "com.squareup:okio:3.0", "javax.annotation:jsr250-api:1.0"],
        )
        self.assertEqual(result["java_version"], "1.8")

    def test_reads_java_version_from_the_enum(self):
        self.assertEqual(parse_gradle("sourceCompatibility JavaVersion.VERSION_11")["java_version"], "11")
        self.assertEqual(parse_gradle("sourceCompatibility = JavaVersion.VERSION_1_8")["java_version"], "1.8")
        self.assertEqual(parse_gradle("targetCompatibility JavaVersion.VERSION_17")["java_version"], "17")
        self.assertEqual(parse_gradle("sourceCompatibility = 17")["java_version"], "17")

    def test_ignores_comments(self):
        result = parse_gradle(
            "// id 'old.plugin'\n"
            "/* implementation 'a:b:1'\n   sourceCompatibility = '1.6' */\n"
            "implementation 'real:dep:1' // implementation 'x:y:2'\n"
        )
        self.assertEqual(result["plugins"], [])
        self.assertEqual(result["dependencies"], ["real:dep:1"])
        self.assertIsNone(result["java_version"])

    def test_keeps_double_slash_inside_strings(self):
        result = parse_gradle("repositories { maven { url 'https://repo.example/maven' } }\nimplementation 'a:b:1'\n")
        self.assertEqual(result["dependencies"], ["a:b:1"])

    def test_skips_other_configurations_and_non_coordinates(self):
        result = parse_gradle(
            "testImplementation 'junit:junit:4.13'\n"
            "debugImplementation 'x:y:1'\n"
            "implementation project(':core')\n"
            "implementation 'not-a-coordinate'\n"
            "implementation 'a:b:1'\n"
            "implementation 'a:b:1'\n"
        )
        self.assertEqual(result["dependencies"], ["a:b:1"])

    def test_does_not_treat_other_ids_as_plugins(self):
        result = parse_gradle("task.id 'nope'\nandroid { applicationId 'com.example' }\nid 'real.plugin'\n")
        self.assertEqual(result["plugins"], ["real.plugin"])

    def test_empty_text(self):
        self.assertEqual(parse_gradle(""), {"plugins": [], "dependencies": [], "java_version": None})


if __name__ == "__main__":
    unittest.main()
