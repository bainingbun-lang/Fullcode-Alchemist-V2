import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fca.verify import android


class VerifyAndroidTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.apk = self.root / "game.apk"
        self.apk.write_bytes(b"placeholder")
        (self.root / "logs").mkdir()
        (self.root / "logs" / "build.json").write_text(json.dumps({
            "apk": "/old/path/game.apk", "package": "org.example.game",
            "activity": "org.example.Main",
        }))

    def test_verify_records_install_activity_and_validated_capture(self):
        with patch.object(android.shutil, "which", side_effect=lambda name: "/fake/" + name), \
             patch.object(android, "_run", side_effect=self.fake_run), \
             patch.object(android.subprocess, "Popen", FakeScrcpyProcess), \
             patch.object(android.time, "sleep"):
            report = android.verify_android(self.root, "device-1")
        self.assertEqual(report["status"], "passed")
        self.assertTrue(report["checks"]["launch_capture"]["package_seen_in_display"])
        self.assertEqual(report["checks"]["launch_capture"]["virtual_display_id"], 42)
        self.assertEqual(report["checks"]["frame_extraction"]["status"], "passed")
        self.assertIn("No se evalúan controles", report["limitations"][0])
        saved = json.loads((self.root / "reports" / "verification.json").read_text())
        self.assertEqual(saved["checks"]["install"]["status"], "passed")
        self.assertEqual(saved["checks"]["launch_capture"]["status"], "passed")

    def fake_run(self, command, timeout=None, env=None):
        if command[0].endswith("aapt"):
            return subprocess.CompletedProcess(command, 0, "package: name='org.example.game'\nlaunchable-activity: name='org.example.Main'")
        if command[0].endswith("apksigner"):
            return subprocess.CompletedProcess(command, 0, "Verified using v2 scheme")
        if command[1:3] == ["-s", "device-1"] and command[3] == "get-state":
            return subprocess.CompletedProcess(command, 0, "device")
        if command[3] == "install":
            self.assertIn("--no-incremental", command)
            return subprocess.CompletedProcess(command, 0, "Success")
        if command[-3:] == ["dumpsys", "activity", "activities"]:
            return subprocess.CompletedProcess(command, 0, "Display #42:\n  topResumedActivity=ActivityRecord{abc org.example.game/org.example.Main}")
        if command[0].endswith("ffmpeg"):
            Path(command[-1]).write_bytes(b"png frame")
            return subprocess.CompletedProcess(command, 0, "frame extracted")
        raise AssertionError(f"unexpected subprocess command: {command}")

    def test_missing_prerequisite_writes_failed_report(self):
        with patch.object(android.shutil, "which", return_value=None):
            report = android.verify_android(self.root, "device-1")
        self.assertEqual(report["status"], "failed")
        self.assertEqual(report["checks"]["manifest"]["status"], "failed")
        self.assertEqual(json.loads((self.root / "reports" / "verification.json").read_text())["status"], "failed")

    def test_report_requires_existing_saved_report(self):
        with self.assertRaisesRegex(ValueError, "No existe"):
            android.read_report(self.root)


class FakeScrcpyProcess:
    def __init__(self, command, *, text, stdout, stderr, env):
        self.command = command
        self.stdout = stdout
        self.stdout.write("[server] INFO: New display: 800x600/160 (id=42)\n")
        self.stdout.flush()
        record = Path(next(part.split("=", 1)[1] for part in command if part.startswith("--record=")))
        record.write_bytes(b"mp4 capture")
        self.returncode = None

    def poll(self):
        return self.returncode

    def wait(self, timeout=None):
        self.returncode = 0
        return self.returncode

    def kill(self):
        self.returncode = -9


if __name__ == "__main__":
    unittest.main()
