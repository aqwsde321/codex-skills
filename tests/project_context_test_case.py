from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_ROOT = REPOSITORY_ROOT / "skills" / "project-context" / "scripts"


class ProjectContextGitTestCase(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary_directory.name) / "repo"
        self.root.mkdir()
        self.root = self.root.resolve()
        self.git("init")
        self.git("config", "user.name", "Codex")
        self.git("config", "user.email", "codex@example.invalid")
        (self.root / "README.md").write_text("# Fixture\n", encoding="utf-8")
        (self.root / "app.py").write_text("print('hello')\n", encoding="utf-8")
        self.git("add", "README.md", "app.py")
        self.git("commit", "-m", "init fixture")

    def tearDown(self):
        self.temporary_directory.cleanup()

    def git(self, *args):
        completed = subprocess.run(
            ["git", *args],
            cwd=self.root,
            check=True,
            capture_output=True,
            text=True,
        )
        return completed.stdout.strip()

    def run_script(self, script, *args, cwd=None):
        return subprocess.run(
            [sys.executable, str(SCRIPT_ROOT / script), *map(str, args)],
            cwd=cwd or self.root,
            check=False,
            capture_output=True,
            text=True,
        )

    def commit_files(self, files, message):
        for rel_path, content in files.items():
            path = self.root / rel_path
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
        self.git("add", *files)
        self.git("commit", "-m", message)
        return self.git("rev-parse", "HEAD")
