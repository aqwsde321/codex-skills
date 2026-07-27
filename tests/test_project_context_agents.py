from __future__ import annotations

import importlib.util
import shutil
from pathlib import Path

if __package__:
    from .project_context_test_case import ProjectContextGitTestCase
else:
    from project_context_test_case import ProjectContextGitTestCase


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_ROOT = REPOSITORY_ROOT / "skills" / "project-context" / "scripts"


def load_script(name):
    spec = importlib.util.spec_from_file_location(name, SCRIPT_ROOT / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


project_context_agents = load_script("project_context_agents")


class ProjectContextAgentsTest(ProjectContextGitTestCase):
    def write_context(self, root):
        path = root / "docs" / "project-context.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("# Project Context\n", encoding="utf-8")

    def add_worktree(self, name, branch):
        path = self.root.parent / name
        self.git("worktree", "add", "-b", branch, str(path))
        return path

    def test_share_links_registered_worktree_and_skips_stale_entry(self):
        self.write_context(self.root)
        consumer = self.add_worktree("consumer worktree", "consumer")
        stale = self.add_worktree("stale-worktree", "stale")
        shutil.rmtree(stale)
        (consumer / "AGENTS.md").write_text("# Consumer rules\n", encoding="utf-8")

        results = project_context_agents.share_with_worktrees(self.root)

        consumer_text = (consumer / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn("# Consumer rules", consumer_text)
        self.assertIn(project_context_agents.SHARED_MARKER, consumer_text)
        self.assertIn("../repo/docs/project-context.md", consumer_text)
        self.assertNotIn(str(self.root), consumer_text)
        self.assertIn("merge-base --is-ancestor", consumer_text)
        self.assertEqual(
            project_context_agents.marked_section(
                (self.root / "AGENTS.md").read_text(encoding="utf-8")
            ).strip(),
            project_context_agents.SECTION.strip(),
        )
        self.assertTrue(
            any(
                result["status"] == "skipped-invalid-git"
                and result["worktree"] == str(stale)
                for result in results
            )
        )

    def test_any_registered_worktree_can_be_canonical(self):
        consumer = self.add_worktree("canonical consumer", "canonical-consumer")
        self.write_context(consumer)

        project_context_agents.share_with_worktrees(consumer)

        primary_text = (self.root / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn(project_context_agents.SHARED_MARKER, primary_text)
        self.assertIn(
            "../canonical%20consumer/docs/project-context.md",
            primary_text,
        )
        canonical_text = (consumer / "AGENTS.md").read_text(encoding="utf-8")
        self.assertNotIn(project_context_agents.SHARED_MARKER, canonical_text)

    def test_explicit_invalid_canonical_fails(self):
        with self.assertRaisesRegex(ValueError, "Git repository"):
            project_context_agents.share_with_worktrees(
                self.root.parent / "missing-repository"
            )

    def test_normal_agent_sync_preserves_shared_link(self):
        self.write_context(self.root)
        consumer = self.add_worktree("consumer", "consumer-preserve")
        project_context_agents.share_with_worktrees(self.root)
        before = (consumer / "AGENTS.md").read_text(encoding="utf-8")

        results = project_context_agents.ensure_agent_files(consumer)

        self.assertEqual((consumer / "AGENTS.md").read_text(encoding="utf-8"), before)
        self.assertEqual(results[0]["status"], "current-shared")

    def test_default_agent_sync_does_not_scan_other_worktrees(self):
        consumer = self.add_worktree("untouched-consumer", "untouched-consumer")

        project_context_agents.ensure_agent_files(self.root)

        self.assertFalse((consumer / "AGENTS.md").exists())

    def test_shared_worktree_cannot_write_project_context(self):
        self.write_context(self.root)
        consumer = self.add_worktree("write-consumer", "write-consumer")
        project_context_agents.share_with_worktrees(self.root)

        completed = self.run_script(
            "project_context_update.py",
            "write-plan",
            consumer,
        )

        self.assertEqual(completed.returncode, 2)
        self.assertIn("shared worktree", completed.stderr)
        self.assertFalse((consumer / "docs" / "project-context" / "_plan.md").exists())

    def test_share_cli_reports_skipped_stale_worktree(self):
        self.write_context(self.root)
        stale = self.add_worktree("stale-cli", "stale-cli")
        shutil.rmtree(stale)

        completed = self.run_script(
            "project_context_agents.py",
            "--share-worktrees",
            "--canonical",
            self.root,
        )

        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertIn("skipped-invalid-git", completed.stdout)


if __name__ == "__main__":
    import unittest

    unittest.main()
