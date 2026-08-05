from __future__ import annotations

import importlib.util
import shutil
import subprocess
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
        self.assertIn("guide_body_trusted", consumer_text)
        self.assertIn(project_context_agents.RUNTIME_GUIDANCE, consumer_text)
        self.assertIn("consumer root", consumer_text)
        self.assertEqual(
            project_context_agents.marked_section(
                (self.root / "AGENTS.md").read_text(encoding="utf-8")
            ).strip(),
            project_context_agents.SECTION.strip(),
        )
        self.assertIn(
            project_context_agents.RUNTIME_GUIDANCE,
            project_context_agents.SECTION,
        )
        skill_text = (
            REPOSITORY_ROOT / "skills" / "project-context" / "SKILL.md"
        ).read_text(encoding="utf-8")
        self.assertIn(project_context_agents.RUNTIME_GUIDANCE, skill_text)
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
        self.assertEqual(
            project_context_agents.shared_context_root(self.root),
            consumer.resolve(),
        )

    def test_shared_context_root_rejects_different_repository(self):
        other = self.root.parent / "other-repository"
        subprocess.run(
            ["git", "clone", "--quiet", str(self.root), str(other)],
            check=True,
        )
        self.write_context(other)
        (self.root / "AGENTS.md").write_text(
            project_context_agents.shared_section(
                "../other-repository/docs/project-context.md"
            ),
            encoding="utf-8",
        )

        with self.assertRaisesRegex(ValueError, "common directory"):
            project_context_agents.shared_context_root(self.root)

    def test_shared_context_root_rejects_symlinked_home(self):
        self.write_context(self.root)
        consumer = self.add_worktree("symlink-consumer", "symlink-consumer")
        project_context_agents.share_with_worktrees(self.root)
        context = self.root / "docs" / "project-context.md"
        outside = self.root.parent / "outside-context.md"
        outside.write_text("# Outside\n", encoding="utf-8")
        context.unlink()
        context.symlink_to(outside)

        with self.assertRaisesRegex(ValueError, "regular non-symlink"):
            project_context_agents.shared_context_root(consumer)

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

    def test_mixed_local_and_shared_agent_modes_are_rejected(self):
        self.write_context(self.root)
        consumer = self.add_worktree("mixed-consumer", "mixed-consumer")
        (consumer / "AGENTS.md").write_text("# Rules\n", encoding="utf-8")
        (consumer / "CLAUDE.md").write_text("# Rules\n", encoding="utf-8")
        project_context_agents.share_with_worktrees(self.root)
        (consumer / "CLAUDE.md").write_text(
            project_context_agents.SECTION, encoding="utf-8"
        )

        with self.assertRaisesRegex(ValueError, "same shared mode"):
            project_context_agents.shared_context_root(consumer)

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
            "plan",
            consumer,
            "--write",
        )

        self.assertEqual(completed.returncode, 1, completed.stderr)
        self.assertIn("shared worktree", completed.stderr)
        self.assertFalse(
            (consumer / "docs" / "project-context" / "_plan.json").exists()
        )

    def test_duplicate_marker_cannot_hide_shared_write_guard(self):
        self.write_context(self.root)
        consumer = self.add_worktree("duplicate-consumer", "duplicate-consumer")
        duplicate = (
            project_context_agents.SECTION
            + "\n"
            + project_context_agents.shared_section(
                "../repo/docs/project-context.md"
            )
        )
        (consumer / "AGENTS.md").write_text(duplicate, encoding="utf-8")

        completed = self.run_script(
            "project_context_update.py", "plan", consumer, "--write"
        )

        self.assertEqual(completed.returncode, 1)
        self.assertIn("at most one", completed.stderr)
        self.assertFalse(
            (consumer / "docs" / "project-context" / "_plan.json").exists()
        )

    def test_hidden_shared_marker_and_link_do_not_change_agent_mode(self):
        hidden = (
            project_context_agents.SECTION.replace(
                "## 프로젝트 컨텍스트",
                "## 프로젝트 컨텍스트\n\n```md\n"
                + project_context_agents.SHARED_MARKER
                + "\n- [공유 프로젝트 컨텍스트](../other/docs/project-context.md)\n```",
                1,
            )
        )

        self.assertFalse(project_context_agents.is_shared_section(hidden))
        self.assertEqual(project_context_agents._shared_link_targets(hidden), [])

    def test_stale_shared_section_is_rejected(self):
        (self.root / "AGENTS.md").write_text(
            f"""{project_context_agents.START_MARKER}
{project_context_agents.SHARED_MARKER}
- [공유 프로젝트 컨텍스트](../other/docs/project-context.md)
{project_context_agents.END_MARKER}
""",
            encoding="utf-8",
        )

        with self.assertRaisesRegex(ValueError, "section is stale"):
            project_context_agents.shared_context_root(self.root)

    def test_fenced_marker_is_not_an_active_agent_section(self):
        hidden_cases = (
            f"```md\n{project_context_agents.SECTION}```\n",
            f"<pre>\n{project_context_agents.SECTION}</pre>\n",
            f"<pre\n class=\"example\">\n{project_context_agents.SECTION}</pre>\n",
            "".join(f"    {line}\n" for line in project_context_agents.SECTION.splitlines()),
        )
        for hidden in hidden_cases:
            with self.subTest(hidden=hidden):
                self.assertEqual(project_context_agents.marked_sections(hidden), [])
                updated, changed = project_context_agents.replace_marked_section(hidden)

                self.assertTrue(changed)
                self.assertTrue(updated.startswith(hidden))
                self.assertEqual(len(project_context_agents.marked_sections(updated)), 1)

    def test_multiline_code_span_markers_are_not_active(self):
        hidden = """`open
<!-- project-context:start -->
fake
<!-- project-context:end -->
close`
"""

        self.assertEqual(project_context_agents.marked_sections(hidden), [])

    def test_agent_sync_preserves_every_byte_outside_managed_section(self):
        stale = (
            project_context_agents.START_MARKER
            + "\nold\n"
            + project_context_agents.END_MARKER
        )
        prefix = "BEFORE hard break  \n"
        suffix = "\n  AFTER\n\n"

        updated, changed = project_context_agents.replace_marked_section(
            prefix + stale + suffix
        )

        self.assertTrue(changed)
        self.assertTrue(updated.startswith(prefix))
        self.assertTrue(updated.endswith(suffix))

    def test_agent_remove_preserves_every_byte_outside_managed_section(self):
        prefix = "BEFORE hard break  \r\n"
        suffix = "\r\n  AFTER\n\n"

        updated, changed = project_context_agents.remove_marked_section(
            prefix + project_context_agents.SECTION + suffix
        )

        self.assertTrue(changed)
        self.assertEqual(updated, prefix + "\n" + suffix)

    def test_agent_sync_rejects_invalid_utf8_without_rewriting_user_bytes(self):
        path = self.root / "AGENTS.md"
        original = b"USER=\xff\n"
        path.write_bytes(original)

        with self.assertRaises(UnicodeDecodeError):
            project_context_agents.ensure_agent_files(self.root)

        self.assertEqual(path.read_bytes(), original)

    def test_agent_sync_preflights_both_files_before_writing(self):
        agents = self.root / "AGENTS.md"
        claude = self.root / "CLAUDE.md"
        original = b"# User rules\n"
        agents.write_bytes(original)
        claude.write_text(
            project_context_agents.SECTION + "\n" + project_context_agents.SECTION,
            encoding="utf-8",
        )

        with self.assertRaisesRegex(ValueError, "at most one"):
            project_context_agents.ensure_agent_files(self.root)

        self.assertEqual(agents.read_bytes(), original)

    def test_agent_sync_preserves_crlf_outside_managed_section(self):
        path = self.root / "AGENTS.md"
        stale = (
            project_context_agents.START_MARKER
            + "\r\nold\r\n"
            + project_context_agents.END_MARKER
        )
        prefix = "# User\r\n\r\n"
        suffix = "\r\nTAIL\r\n"
        path.write_bytes((prefix + stale + suffix).encode("utf-8"))

        project_context_agents.ensure_agent_files(self.root)

        updated = path.read_bytes().decode("utf-8")
        self.assertTrue(updated.startswith(prefix))
        self.assertTrue(updated.endswith(suffix))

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
