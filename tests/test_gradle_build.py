import contextlib
import io
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fca.build.gradle import build_gradle
from fca.cli.main import main


class GradleBuildTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        (self.root / "settings.gradle").write_text("include ':app'\n")
        (self.root / "gradlew").write_text("#!/bin/sh\n")
        app = self.root / "app"
        app.mkdir()
        (app / "build.gradle").write_text("plugins { id 'com.android.application' }\n")
        sdk = self.root / "sdk"
        sdk.mkdir()
        self.sdk = sdk
        self.key = self.root / "debug.keystore"
        self.key.write_bytes(b"key")
        self.output = self.root / "output"

    def tearDown(self):
        self.temporary.cleanup()

    def _which(self, name):
        return {"sh": "/bin/sh", "apksigner": "/sdk/apksigner", "aapt2": "/sdk/aapt2"}.get(name)

    def _runner(self, *, make_apk=True, returncode=0):
        calls = []

        def run(command, **kwargs):
            calls.append((command, kwargs))
            if "assembleDebug" in command[-1] and make_apk:
                apk = self.root / "app/build/outputs/apk/debug/app-debug.apk"
                apk.parent.mkdir(parents=True, exist_ok=True)
                apk.write_bytes(b"fresh apk")
            if "sign" in command:
                Path(command[command.index("--out") + 1]).write_bytes(b"signed apk")
            return subprocess.CompletedProcess(command, returncode, "gradle output", "gradle error" if returncode else "")

        return calls, run

    def test_builds_and_signs_single_android_module_offline(self):
        calls, runner = self._runner()
        with patch("fca.build.gradle.shutil.which", side_effect=self._which):
            apk = build_gradle(self.root, output=self.output, sdk=self.sdk, keystore=self.key, runner=runner)
        self.assertEqual(apk.read_bytes(), b"signed apk")
        self.assertEqual(apk.name, "app-debug.apk")
        gradle_command, gradle_options = calls[0]
        self.assertEqual(gradle_command[:2], ["/bin/sh", str(self.root / "gradlew")])
        self.assertIn("--no-daemon", gradle_command)
        self.assertIn("--rerun-tasks", gradle_command)
        self.assertIn("--offline", gradle_command)
        self.assertIn("-Pandroid.aapt2FromMavenOverride=/sdk/aapt2", gradle_command)
        self.assertEqual(gradle_command[-1], ":app:assembleDebug")
        self.assertEqual(gradle_options["env"]["ANDROID_HOME"], str(self.sdk))
        self.assertEqual(gradle_options["env"]["ANDROID_SDK_ROOT"], str(self.sdk))
        self.assertEqual(calls[-1][0][1], "verify")

    def test_online_uses_system_gradle_when_requested(self):
        calls, runner = self._runner()
        with patch("fca.build.gradle.shutil.which", side_effect=lambda name: {"gradle": "/bin/gradle", "apksigner": "/sdk/apksigner", "aapt2": "/sdk/aapt2"}.get(name)):
            build_gradle(self.root, output=self.output, module=":app", system_gradle=True,
                         online=True, sdk=self.sdk, keystore=self.key, runner=runner)
        command = calls[0][0]
        self.assertEqual(command[0], "/bin/gradle")
        self.assertNotIn("--offline", command)

    def test_termux_uses_gradle_cli_jar_and_sanitizes_java_options(self):
        gradle = self.root / "gradle/bin/gradle"
        gradle.parent.mkdir(parents=True)
        gradle.write_text("#!/bin/sh\n")
        cli = self.root / "gradle/lib/gradle-gradle-cli-main-9.3.1.jar"
        cli.parent.mkdir(parents=True)
        cli.touch()
        java = self.root / "jdk/bin/java"
        java.parent.mkdir(parents=True)
        java.touch()
        calls, runner = self._runner()
        with patch.dict("os.environ", {"TERMUX_VERSION": "0.118", "JAVA_HOME": str(java.parent.parent),
                                        "JAVA_TOOL_OPTIONS": "-Dunexpected=true"}), \
             patch("fca.build.gradle.shutil.which", side_effect=lambda name: {"gradle": str(gradle), "java": "/path/java",
                 "apksigner": "/sdk/apksigner", "aapt2": "/sdk/aapt2"}.get(name)):
            build_gradle(self.root, output=self.output, system_gradle=True, sdk=self.sdk,
                         keystore=self.key, runner=runner)
        command, options = calls[0]
        self.assertEqual(command[:4], [str(java), "-Xmx1g", "-Duser.country=", "-Duser.language=en"])
        self.assertEqual(command[4:8], ["-Duser.variant=", "-Dorg.gradle.internal.instrumentation.agent=false",
                                       "-Dorg.gradle.daemon=false", "-Dorg.gradle.jvmargs=-Xmx1g -Duser.country= -Duser.language=en -Duser.variant="])
        self.assertEqual(command[8:11], ["-jar", str(cli), "--no-daemon"])
        self.assertIn("--max-workers=2", command)
        self.assertIn("-Pkotlin.compiler.execution.strategy=in-process", command)
        self.assertNotIn("JAVA_TOOL_OPTIONS", options["env"])

    def test_termux_preserves_project_module_access_flags(self):
        properties = r"""# org.gradle.jvmargs=-Dcommented=true
other.property=--add-opens=wrong/module=ALL-UNNAMED
org.gradle.jvmargs=-Dignored=true --add-opens=ignored/module=ALL-UNNAMED
org.gradle.jvmargs : -Xmx2g -Dfile.encoding=UTF-8 \
  --add-opens=java.base/java.lang=ALL-UNNAMED \
  --add-opens java.base/sun.reflect.annotation=ALL-UNNAMED \
  --add-exports=jdk.compiler/com.sun.tools.javac.api=ALL-UNNAMED -Xms512m
"""
        (self.root / "gradle.properties").write_text(properties)
        cli = self.root / "gradle/lib/gradle-gradle-cli-main-9.3.1.jar"
        cli.parent.mkdir(parents=True)
        cli.touch()
        gradle = self.root / "gradle/bin/gradle"
        gradle.parent.mkdir(parents=True)
        gradle.touch()
        calls, runner = self._runner()
        with patch.dict("os.environ", {"TERMUX_VERSION": "1"}, clear=True), \
             patch("fca.build.gradle.shutil.which", side_effect=lambda name: {"gradle": str(gradle), "java": "/path/java",
                 "apksigner": "/sdk/apksigner", "aapt2": "/sdk/aapt2"}.get(name)):
            build_gradle(self.root, output=self.output, system_gradle=True, sdk=self.sdk,
                         keystore=self.key, runner=runner)
        command = calls[0][0]
        self.assertEqual(command[:4], ["/path/java", "-Xmx1g", "-Duser.country=", "-Duser.language=en"])
        self.assertIn("--add-opens=java.base/java.lang=ALL-UNNAMED", command)
        self.assertIn("--add-opens=java.base/sun.reflect.annotation=ALL-UNNAMED", command)
        self.assertIn("--add-exports=jdk.compiler/com.sun.tools.javac.api=ALL-UNNAMED", command)
        self.assertNotIn("-Xmx2g", command)
        self.assertNotIn("-Xms512m", command)
        vm_options = next(value for value in command if value.startswith("-Dorg.gradle.jvmargs="))
        self.assertIn("--add-opens=java.base/sun.reflect.annotation=ALL-UNNAMED", vm_options)
        self.assertIn("--add-exports=jdk.compiler/com.sun.tools.javac.api=ALL-UNNAMED", vm_options)

    def test_termux_default_wrapper_uses_wrapper_jar_and_java_classpath(self):
        wrapper = self.root / "gradle/wrapper/gradle-wrapper.jar"
        wrapper.parent.mkdir(parents=True)
        wrapper.touch()
        calls, runner = self._runner()
        with patch.dict("os.environ", {"TERMUX_VERSION": "1"}, clear=True), \
             patch("fca.build.gradle.shutil.which", side_effect=lambda name: {"java": "/path/java",
                 "sh": "/bin/sh", "apksigner": "/sdk/apksigner", "aapt2": "/sdk/aapt2"}.get(name)):
            build_gradle(self.root, output=self.output, sdk=self.sdk, keystore=self.key, runner=runner)
        command = calls[0][0]
        self.assertEqual(command[:2], ["/path/java", "-Xmx1g"])
        self.assertEqual(command[2:5], ["-Duser.country=", "-Duser.language=en", "-Duser.variant="])
        self.assertEqual(command[5:8], ["-Dorg.gradle.internal.instrumentation.agent=false", "-Dorg.gradle.daemon=false",
                                       "-Dorg.gradle.jvmargs=-Xmx1g -Duser.country= -Duser.language=en -Duser.variant="])
        self.assertEqual(command[8:11], ["-classpath", str(wrapper), "org.gradle.wrapper.GradleWrapperMain"])
        self.assertIn("--max-workers=2", command)
        self.assertIn("-Pkotlin.compiler.execution.strategy=in-process", command)

    def test_termux_unknown_system_gradle_layout_keeps_script_launcher(self):
        gradle = self.root / "custom/bin/gradle"
        gradle.parent.mkdir(parents=True)
        gradle.write_text("#!/bin/sh\n")
        calls, runner = self._runner()
        with patch.dict("os.environ", {"TERMUX_VERSION": "1", "JAVA_TOOL_OPTIONS": "-Dkeep=true"}, clear=True), \
             patch("fca.build.gradle.shutil.which", side_effect=lambda name: {"gradle": str(gradle), "java": "/path/java",
                 "sh": "/bin/sh", "apksigner": "/sdk/apksigner", "aapt2": "/sdk/aapt2"}.get(name)):
            build_gradle(self.root, output=self.output, system_gradle=True, sdk=self.sdk,
                         keystore=self.key, runner=runner)
        command, options = calls[0]
        self.assertEqual(command[0], str(gradle))
        self.assertEqual(options["cwd"], self.root)
        self.assertNotIn("--max-workers=2", command)
        self.assertIn("JAVA_TOOL_OPTIONS", options["env"])

    def test_non_termux_keeps_existing_launchers(self):
        calls, runner = self._runner()
        with patch.dict("os.environ", {}, clear=True), \
             patch("fca.build.gradle.shutil.which", side_effect=self._which):
            build_gradle(self.root, output=self.output, sdk=self.sdk, keystore=self.key, runner=runner)
        self.assertEqual(calls[0][0][:2], ["/bin/sh", str(self.root / "gradlew")])

    def test_rejects_ambiguous_android_modules(self):
        (self.root / "settings.gradle").write_text("include ':app', ':other'\n")
        other = self.root / "other"
        other.mkdir()
        (other / "build.gradle").write_text("plugins { id 'com.android.application' }\n")
        with self.assertRaisesRegex(ValueError, "--module"):
            with patch("fca.build.gradle.shutil.which", side_effect=self._which):
                build_gradle(self.root, output=self.output, sdk=self.sdk, keystore=self.key)

    def test_preserves_gradle_failure_details(self):
        _, runner = self._runner(returncode=1)
        with patch("fca.build.gradle.shutil.which", side_effect=self._which):
            with self.assertRaisesRegex(ValueError, "gradle error"):
                build_gradle(self.root, output=self.output, sdk=self.sdk, keystore=self.key, runner=runner)

    def test_rejects_existing_apk_when_build_did_not_refresh_it(self):
        existing = self.root / "app/build/outputs/apk/debug/app-debug.apk"
        existing.parent.mkdir(parents=True)
        existing.write_bytes(b"old")
        _, runner = self._runner(make_apk=False)
        with patch("fca.build.gradle.shutil.which", side_effect=self._which):
            with self.assertRaisesRegex(ValueError, "APK debug nuevo"):
                build_gradle(self.root, output=self.output, sdk=self.sdk, keystore=self.key, runner=runner)

    def test_cli_prints_path_after_success(self):
        expected = self.output / "app-debug.apk"
        stream = io.StringIO()
        with patch("fca.cli.main.build_gradle", return_value=expected) as build, contextlib.redirect_stdout(stream):
            result = main(["gradle", str(self.root), "--output", str(self.output), "--online"])
        self.assertEqual(result, 0)
        self.assertEqual(stream.getvalue(), f"{expected}\n")
        self.assertTrue(build.call_args.kwargs["online"])


if __name__ == "__main__":
    unittest.main()
