import hashlib
import stat
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path

from fca.analysis.importer import import_project


def _tree_hash(root):
    digest = hashlib.sha256()
    for path in sorted(p for p in root.rglob("*") if p.is_file() and ".git" not in p.parts):
        digest.update(path.relative_to(root).as_posix().encode())
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


class ImportProjectTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def test_directory_copy_does_not_mutate_source_and_excludes_git(self):
        source = self.root / "source"
        source.mkdir()
        (source / "src").mkdir()
        (source / "src/main.c").write_text("int main(void) { return 0; }\n")
        (source / ".git").mkdir()
        (source / ".git/config").write_text("private metadata")
        before = _tree_hash(source)

        imported = import_project(source, self.root / "copy")

        self.assertEqual(imported, self.root / "copy")
        self.assertEqual(_tree_hash(imported), before)
        self.assertEqual(_tree_hash(source), before)
        self.assertFalse((imported / ".git").exists())

    def test_directory_rejects_symlinks_and_nested_destination(self):
        source = self.root / "source"
        source.mkdir()
        (source / "link").symlink_to(self.root, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "Supported sources"):
            import_project(source, self.root / "copy")
        self.assertFalse((self.root / "copy").exists())

        clean = self.root / "clean"
        clean.mkdir()
        with self.assertRaises(ValueError):
            import_project(clean, clean / "nested")

    def test_zip_unwraps_single_root(self):
        archive = self.root / "source.zip"
        with zipfile.ZipFile(archive, "w") as bundle:
            bundle.writestr("project/src/main.c", "source")
        result = import_project(archive, self.root / "copy")
        self.assertEqual(result, self.root / "copy/project")
        self.assertEqual((result / "src/main.c").read_text(), "source")

    def test_zip_rejects_traversal_absolute_duplicates_and_symlinks(self):
        cases = {
            "traversal": [("../escape", "bad")],
            "backslash": [("..\\escape", "bad")],
            "absolute": [("/absolute", "bad")],
            "duplicate": [("same", "one"), ("same", "two")],
        }
        for name, members in cases.items():
            with self.subTest(name=name):
                archive = self.root / f"{name}.zip"
                with zipfile.ZipFile(archive, "w") as bundle:
                    for path, data in members:
                        bundle.writestr(path, data)
                destination = self.root / f"copy-{name}"
                with self.assertRaises(ValueError):
                    import_project(archive, destination)
                self.assertFalse(destination.exists())

        archive = self.root / "symlink.zip"
        info = zipfile.ZipInfo("link")
        info.create_system = 3
        info.external_attr = (stat.S_IFLNK | 0o777) << 16
        with zipfile.ZipFile(archive, "w") as bundle:
            bundle.writestr(info, "../../outside")
        with self.assertRaises(ValueError):
            import_project(archive, self.root / "copy-symlink")

    def test_destination_must_be_new(self):
        source = self.root / "source"
        source.mkdir()
        destination = self.root / "existing"
        destination.mkdir()
        with self.assertRaises(ValueError):
            import_project(source, destination)
        self.assertTrue(destination.is_dir())

    def test_git_import_uses_exact_revision_without_mutating_repository(self):
        repository = self.root / "repository"
        repository.mkdir()
        subprocess.run(["git", "init", "-q", str(repository)], check=True)
        subprocess.run(["git", "-C", str(repository), "config", "user.name", "Test"], check=True)
        subprocess.run(["git", "-C", str(repository), "config", "user.email", "test@example.invalid"], check=True)
        (repository / "subdir").mkdir()
        (repository / "main.c").write_text("first revision\n")
        subprocess.run(["git", "-C", str(repository), "add", "main.c"], check=True)
        subprocess.run(["git", "-C", str(repository), "commit", "-qm", "first"], check=True)
        revision = subprocess.run(
            ["git", "-C", str(repository), "rev-parse", "HEAD"],
            check=True, capture_output=True, text=True,
        ).stdout.strip()
        first_tree = _tree_hash(repository)
        (repository / "main.c").write_text("later revision\n")
        subprocess.run(["git", "-C", str(repository), "add", "main.c"], check=True)
        subprocess.run(["git", "-C", str(repository), "commit", "-qm", "later"], check=True)
        before = _tree_hash(repository)
        head_before = subprocess.run(
            ["git", "-C", str(repository), "rev-parse", "HEAD"],
            check=True, capture_output=True, text=True,
        ).stdout.strip()

        imported = import_project(repository, self.root / "git-copy", revision)

        self.assertEqual((imported / "main.c").read_text(), "first revision\n")
        self.assertEqual(_tree_hash(imported), first_tree)
        self.assertEqual(_tree_hash(repository), before)
        self.assertEqual(
            subprocess.run(["git", "-C", str(repository), "rev-parse", "HEAD"],
                           check=True, capture_output=True, text=True).stdout.strip(),
            head_before,
        )

        with self.assertRaisesRegex(ValueError, "repository root"):
            import_project(repository / "subdir", self.root / "subdir-copy", revision)

    def test_git_revision_must_be_full_exact_commit(self):
        repository = self._make_repo()
        with self.assertRaisesRegex(ValueError, "full SHA"):
            import_project(repository, self.root / "short", "6acf50a")
        with self.assertRaisesRegex(ValueError, "exact commit"):
            import_project(repository, self.root / "missing", "0" * 40)

    def _make_repo(self):
        repository = self.root / "repository"
        repository.mkdir()
        subprocess.run(["git", "init", "-q", str(repository)], check=True)
        subprocess.run(["git", "-C", str(repository), "config", "user.name", "Test"], check=True)
        subprocess.run(["git", "-C", str(repository), "config", "user.email", "test@example.invalid"], check=True)
        (repository / "main.c").write_text("source\n")
        (repository / "subdir").mkdir()
        subprocess.run(["git", "-C", str(repository), "add", "main.c"], check=True)
        subprocess.run(["git", "-C", str(repository), "commit", "-qm", "initial"], check=True)
        return repository


if __name__ == "__main__":
    unittest.main()
