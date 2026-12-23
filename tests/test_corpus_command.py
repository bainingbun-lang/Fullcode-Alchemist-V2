import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from fca.cli.corpus import read_build_args, run_corpus, summarize


class CorpusCommandTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        self.addCleanup(self.directory.cleanup)
        project = self.root / "demo"
        project.mkdir()
        (project / "main.c").write_text("int main(void) { return 0; }\n")
        (project / "CMakeLists.txt").write_text("project(demo)\nadd_executable(demo main.c)\n")
        (self.root / "empty").mkdir()
        self.corpus = self.root / "corpus.json"
        self.corpus.write_text(json.dumps({"projects": [
            {"id": "demo", "split": "training", "wave": 1},
            {"id": "missing", "split": "training", "wave": 1},
            {"id": "empty", "split": "reserved", "wave": 2},
        ]}))

    def test_reports_each_project(self):
        entries = {entry["id"]: entry for entry in run_corpus(self.root, corpus=self.corpus)}
        self.assertEqual(entries["demo"]["result"], "ok")
        self.assertEqual(entries["demo"]["targets"], 1)
        self.assertEqual(entries["missing"]["result"], "ausente")
        self.assertEqual(entries["empty"]["result"], "sin_objetivos")

    def test_filters_by_split(self):
        entries = run_corpus(self.root, "reserved", self.corpus)
        self.assertEqual([entry["id"] for entry in entries], ["empty"])

    def test_summary_rate_counts_only_present_projects(self):
        entries = run_corpus(self.root, "training", self.corpus)
        self.assertIn("1 training 1 0 0 1 100%", summarize(entries))

    def test_build_results_are_recorded(self):
        outcomes = iter([
            subprocess.CompletedProcess([], 0, "", ""),
            subprocess.CompletedProcess([], 1, "", "first\nlinker failed\n"),
        ])
        commands = []

        def runner(command, **options):
            commands.append(command)
            return next(outcomes)

        self.corpus.write_text(json.dumps({"projects": [
            {"id": "demo", "split": "training", "wave": 1},
            {"id": "empty", "split": "training", "wave": 1},
            {"id": "missing", "split": "training", "wave": 1},
        ]}))
        entries = run_corpus(self.root, corpus=self.corpus, build="windows", build_args=["--arch", "arm64"], runner=runner)
        builds = {entry["id"]: entry.get("build") for entry in entries}
        self.assertEqual(builds["demo"], {"result": "ok"})
        self.assertEqual(builds["empty"], {"result": "falla", "detail": "linker failed"})
        self.assertIsNone(builds["missing"])
        self.assertEqual(len(commands), 2)
        self.assertIn("winbuild", commands[0])
        self.assertEqual(commands[0][-2:], ["--arch", "arm64"])
        self.assertIn("compilacion ok 1 falla 1 tiempo 0 tasa 50%", summarize(entries))

    def test_timeout_is_recorded(self):
        def runner(command, **options):
            raise subprocess.TimeoutExpired(command, 1)

        entries = run_corpus(self.root, "training", self.corpus, build="android", runner=runner)
        self.assertEqual(entries[0]["build"]["result"], "tiempo")

    def test_build_args_file_is_split_like_a_shell(self):
        path = self.root / "args.txt"
        path.write_text('--sysroot "/a b" --lib=-lz\n')
        self.assertEqual(read_build_args(path), ["--sysroot", "/a b", "--lib=-lz"])
        self.assertEqual(read_build_args(None), [])


if __name__ == "__main__":
    unittest.main()
