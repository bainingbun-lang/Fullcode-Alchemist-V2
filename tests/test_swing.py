import unittest

from fca.analysis.swing import detect_swing


class DetectSwingTests(unittest.TestCase):
    def test_reads_swing_classes_and_main_class(self):
        result = detect_swing(
            "import javax.swing.JFrame;\n"
            "public class App {\n"
            "    public static void main(String[] args) {\n"
            "        JFrame frame = new JFrame();\n"
            "        JPanel panel = new JPanel();\n"
            "    }\n"
            "}\n"
        )
        self.assertEqual(result["toolkit"], "swing")
        self.assertEqual(result["classes"], ["JFrame", "JPanel"])
        self.assertEqual(result["main_class"], "App")

    def test_reads_awt_only_projects(self):
        result = detect_swing("import java.awt.Canvas;\nclass View extends Canvas { void paint(Graphics g) {} }\n")
        self.assertEqual(result["toolkit"], "awt")
        self.assertEqual(result["classes"], ["Canvas", "Graphics"])
        self.assertIsNone(result["main_class"])

    def test_reports_both_toolkits(self):
        result = detect_swing("import javax.swing.*;\nimport java.awt.*;\nclass A { Graphics2D g; }\n")
        self.assertEqual(result["toolkit"], "ambos")
        self.assertEqual(result["classes"], ["Graphics2D"])

    def test_infers_swing_from_class_use_without_imports(self):
        self.assertEqual(detect_swing("class A { JButton b; }")["toolkit"], "swing")
        self.assertEqual(detect_swing("class A { Frame f; }")["toolkit"], "awt")

    def test_picks_the_class_that_encloses_main(self):
        result = detect_swing(
            "public class Outer {\n"
            "    static class Helper { void run() {} }\n"
            "    public static void main(String... args) { }\n"
            "}\n"
            "class Other { public static void helper() {} }\n"
        )
        self.assertEqual(result["main_class"], "Outer")

    def test_main_inside_nested_class(self):
        result = detect_swing("class Outer { static class Runner { public static void main(String args[]) {} } }")
        self.assertEqual(result["main_class"], "Runner")

    def test_ignores_comments_and_strings(self):
        result = detect_swing(
            "// import javax.swing.JFrame;\n"
            "/* JPanel public static void main(String[] a) */\n"
            "class A { String s = \"JButton java.awt\"; char c = 'x'; }\n"
        )
        self.assertEqual(result, {"toolkit": "ninguno", "classes": [], "main_class": None})

    def test_ignores_lookalike_names(self):
        result = detect_swing("class A { MyJFrame f; JFrameHelper h; x.Canvas c; Framework fw; }")
        self.assertEqual(result["classes"], [])
        self.assertEqual(result["toolkit"], "ninguno")

    def test_empty_source(self):
        self.assertEqual(detect_swing(""), {"toolkit": "ninguno", "classes": [], "main_class": None})


if __name__ == "__main__":
    unittest.main()
