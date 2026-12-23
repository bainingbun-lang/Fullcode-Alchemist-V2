import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fca.cli.main import main
from fca.engines import detect_engine, find_android_jar
from tests.test_renpy_engine import make_project
from tests.test_rpgmaker_engine import make_game


class EngineDetectionTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        self.addCleanup(self.directory.cleanup)

    def test_detects_each_engine(self):
        self.assertEqual(detect_engine(make_game(self.root / "a"))["engine"], "rpgmaker")
        self.assertEqual(detect_engine(make_project(self.root / "b"))["engine"], "renpy")

    def test_returns_none_for_native_projects(self):
        (self.root / "c").mkdir()
        (self.root / "c" / "main.c").write_text("int main(void){return 0;}\n")
        self.assertIsNone(detect_engine(self.root / "c"))

    def test_finds_android_jar_from_environment(self):
        jar = self.root / "android.jar"
        jar.write_text("")
        with mock.patch.dict(os.environ, {"ANDROID_JAR": str(jar)}):
            self.assertEqual(find_android_jar(), jar)

    def test_port_rejects_native_projects(self):
        (self.root / "n").mkdir()
        self.assertEqual(main(["port", str(self.root / "n"), "--output", str(self.root / "o.apk")]), 2)

    def test_port_reports_missing_renpy_sdk_and_template(self):
        project = make_project(self.root / "r")
        env = {"FCA_RENPY_HOME": str(self.root / "home"), "FCA_RENPY_SDK_ROOT": str(self.root / "none")}
        with mock.patch.dict(os.environ, env):
            self.assertEqual(main(["port", str(project), "--output", str(self.root / "o.apk")]), 2)


if __name__ == "__main__":
    unittest.main()
