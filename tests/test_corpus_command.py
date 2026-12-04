import json
import tempfile
import unittest
from pathlib import Path

from fca.cli.corpus import run_corpus, summarize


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


if __name__ == "__main__":
    unittest.main()
