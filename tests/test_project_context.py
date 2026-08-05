import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


SCRIPT_ROOT = (
    Path(__file__).resolve().parents[1]
    / "skills"
    / "project-context"
    / "scripts"
)
if str(SCRIPT_ROOT) not in sys.path:
    sys.path.insert(0, str(SCRIPT_ROOT))

from project_context_agents import (
    SECTION as AGENT_SECTION,
    share_with_worktrees,
    shared_section,
)
from project_context_plan import (
    _canonical_term_hashes,
    build_plan,
    revalidate_plan,
    write_plan,
)
from project_context_repository import (
    DEFAULT_TEMP_PLAN,
    discover_docs,
    docs_content_hash,
    git_show_many,
    page_content_hashes,
    route_scope_status,
)
import project_context_update
import project_context_safety
from project_context_update import finalize_context, lookup_context
from validate_project_context import validate


SOURCE = """def cancel_order(order_id):
    return {"order_id": order_id, "status": "cancelled"}
"""

ROUTING_GOLDEN = {
    "query": "주문 취소 구현 위치",
    "mode": "routing",
    "expected_read_set": ["docs/project-context/orders/cancel.md"],
    "forbidden_read_set": [
        "docs/project-context.md",
        "docs/project-context/orders/index.md",
        "docs/project-context/orders/query.md",
        "src/orders.py",
    ],
}


def single_page(*, code_terms: list[str] | None = None) -> str:
    terms = json.dumps(code_terms or ["cancel_order"], ensure_ascii=False)
    return f"""---
mode: single-page
id: home
type: guide
title: 주문 프로젝트
description: 주문 변경 코드와 검증 위치를 안내한다
read_when: 주문 취소 구현을 조사하거나 변경할 때
user_terms: ["주문 취소", "주문 철회"]
canonical_terms: []
code_terms: {terms}
---

# 주문 프로젝트

주문 변경 구현의 시작점이다.

## 근거

- [주문 소스](../src/orders.py)
"""


def multi_page_home() -> str:
    return """---
mode: multi-page
title: 주문 프로젝트
description: 질문을 관련 주문 영역으로 연결한다
read_when: 프로젝트 구조나 주문 영역을 찾을 때
---

# 주문 프로젝트

관련 영역 하나를 고른다.
"""


def guide_route() -> str:
    return """---
id: orders-guide
type: guide
title: 주문 취소 가이드
description: 주문 취소 동작과 변경 지점을 설명한다
read_when: 주문 취소 동작을 이해하거나 변경할 때
user_terms: ["주문 취소", "주문 철회"]
canonical_terms: []
code_terms: ["cancel_order"]
---

# 주문 취소 가이드

주문 취소 동작을 설명한다.

## 근거

- [주문 소스](../../../src/orders.py)
"""


def search_route() -> str:
    return """---
id: orders-search
type: search
title: 주문 조회 경로
description: 주문 조회 코드의 검색과 검증 위치를 안내한다
read_when: 주문 조회 구현 위치를 찾을 때
user_terms: ["주문 조회", "주문 찾기"]
canonical_terms: []
code_terms: ["cancel_order"]
---

# 주문 조회 경로

## 시작 위치

- [주문 소스](../../../src/orders.py)

## 검색법

`cancel_order` 식별자를 검색한다.

## 검증 위치

`src/orders.py`의 반환 상태를 확인한다.

## 근거

- [주문 소스](../../../src/orders.py)
"""


class GitRepo:
    def __init__(self, root: Path):
        self.root = root
        self.git("init", "-q")
        self.git("config", "user.name", "Project Context Test")
        self.git("config", "user.email", "project-context@example.test")

    def git(self, *args: str) -> str:
        completed = subprocess.run(
            ["git", *args],
            cwd=self.root,
            check=True,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        return completed.stdout.strip()

    def write(self, relative: str, content: str) -> Path:
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def commit_all(self, message: str = "fixture") -> str:
        self.git("add", "--all")
        self.git("commit", "-q", "-m", message)
        return self.git("rev-parse", "HEAD")

    def commit_path(self, relative: str, message: str) -> str:
        self.git("add", "--", relative)
        self.git("commit", "-q", "-m", message)
        return self.git("rev-parse", "HEAD")


def resolve_plan(plan: dict, *, exclude_coverage: bool = False) -> dict:
    guide = next(route for route in plan["routes"] if route["type"] == "guide")
    routes = {route["route_path"]: route for route in plan["routes"]}
    candidates = {candidate["id"]: candidate for candidate in plan["candidates"]}
    for entry in plan["resolutions"]:
        candidate = candidates[entry["id"]]
        if candidate["candidate_kind"] == "route":
            target = candidate["route_path"]
            entry.update(
                resolution=routes[target]["type"],
                target_path=target,
                reason_code="",
                reason="",
            )
        elif exclude_coverage and candidate["candidate_kind"] == "coverage":
            entry.update(
                resolution="excluded",
                target_path="",
                reason_code="detector_false_positive",
                reason="테스트 fixture의 의도적 detector 오탐",
            )
        else:
            entry.update(
                resolution="guide",
                target_path=guide["route_path"],
                reason_code="",
                reason="",
            )
    return plan


class ProjectContextV3IntegrationTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.worktree_temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.worktree_temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.repo = GitRepo(self.root)

    def initialize_single(self, *, code_terms: list[str] | None = None) -> None:
        self.repo.write("src/orders.py", SOURCE)
        self.repo.write("AGENTS.md", AGENT_SECTION)
        self.repo.write(
            "docs/project-context.md", single_page(code_terms=code_terms)
        )
        self.repo.commit_all()

    def test_route_scope_trust_includes_relevant_ignored_untracked_source(self):
        self.repo.write(
            ".gitignore", "src/local_override.py\nsrc/.env.local\n"
        )
        self.repo.write("src/main.py", "VALUE = 1\n")
        source_commit = self.repo.commit_all("add ignored source rules")
        self.repo.write("src/local_override.py", "VALUE = 2\n")
        self.repo.write("src/.env.local", "PASSWORD=secret\n")

        status = route_scope_status(self.root, source_commit, ["src"])

        self.assertFalse(status["trusted"])
        self.assertEqual(status["untracked_changes"], ["src/local_override.py"])

    def test_route_scope_ignores_managed_docs_and_rejects_index_flags(self):
        self.repo.write("src/orders.py", SOURCE)
        self.repo.write("docs/project-context.md", "# Context\n")
        self.repo.write("AGENTS.md", "# Rules\n")
        source_commit = self.repo.commit_all("scope fixture")
        self.repo.write("docs/project-context.md", "# Updated context\n")
        self.repo.write("AGENTS.md", "# Updated rules\n")

        managed_only = route_scope_status(self.root, source_commit, ["."])

        self.assertTrue(managed_only["trusted"])
        self.repo.git("update-index", "--skip-worktree", "src/orders.py")
        flagged = route_scope_status(self.root, source_commit, ["src"])
        self.assertFalse(flagged["trusted"])
        self.assertEqual(flagged["index_flagged_paths"], ["src/orders.py"])

    def test_plan_reports_relevant_ignored_untracked_source(self):
        self.initialize_single()
        self.repo.write(".gitignore", "src/local_override.py\n")
        self.repo.commit_path(".gitignore", "ignore local source override")
        self.repo.write("src/local_override.py", "VALUE = 2\n")

        plan = build_plan(self.root)

        self.assertEqual(
            plan["worktree_source_changes"], ["src/local_override.py"]
        )
        self.assertTrue(any("src/local_override.py" in warning for warning in plan["warnings"]))

    def test_spring_plan_checks_route_code_terms_against_candidate_sources(self):
        self.repo.write(
            "build.gradle",
            "plugins { id 'org.springframework.boot' version '3.2.0' }\n",
        )
        self.repo.write(
            "src/main/java/com/example/AppApplication.java",
            "@SpringBootApplication class AppApplication {}\n",
        )
        self.repo.write(
            "src/main/java/com/example/OrderService.java",
            "class OrderService {}\n",
        )
        self.repo.write("AGENTS.md", AGENT_SECTION)
        self.repo.write(
            "docs/project-context.md",
            single_page(code_terms=["OrderService"]).replace(
                "../src/orders.py",
                "../src/main/java/com/example/OrderService.java",
            ),
        )
        self.repo.commit_all()

        plan = build_plan(self.root)

        self.assertTrue(
            any(
                candidate["candidate_kind"] == "spring"
                for candidate in plan["candidates"]
            )
        )

    def initialize_multi(self) -> None:
        self.repo.write("src/orders.py", SOURCE)
        self.repo.write("AGENTS.md", AGENT_SECTION)
        self.repo.write("docs/project-context.md", multi_page_home())
        self.repo.write(
            "docs/project-context/orders/cancel.md", guide_route()
        )
        self.repo.write(
            "docs/project-context/orders/query.md", search_route()
        )
        self.repo.commit_all()

    def write_resolved_plan(self, *, exclude_coverage: bool = False) -> dict:
        pending = build_plan(self.root)
        write_plan(self.root, pending)
        plan_path = self.root / DEFAULT_TEMP_PLAN
        on_disk = json.loads(plan_path.read_text(encoding="utf-8"))
        self.assertTrue(
            any(entry["resolution"] == "pending" for entry in on_disk["resolutions"])
        )
        resolved = resolve_plan(on_disk, exclude_coverage=exclude_coverage)
        plan_path.write_text(
            json.dumps(resolved, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        return resolved

    def finalize_single(self) -> dict:
        self.initialize_single()
        self.write_resolved_plan()
        return finalize_context(self.root)

    def test_single_page_json_plan_finalize_and_validate(self):
        result = self.finalize_single()

        self.assertTrue(result["plan_deleted"])
        self.assertFalse((self.root / DEFAULT_TEMP_PLAN).exists())
        metadata = json.loads(
            (self.root / "docs/project-context/.metadata.json").read_text(
                encoding="utf-8"
            )
        )
        self.assertEqual(metadata["schema_version"], 3)
        self.assertEqual(metadata["route_index"][0]["route_id"], "home")
        self.assertNotIn(
            "member_paths", metadata["route_dependencies"]["docs/project-context.md"]
        )
        self.assertNotIn("pending", {item["resolution"] for item in metadata["resolutions"]})
        code, errors, warnings = validate(self.root)
        self.assertEqual((code, errors, warnings), (0, [], []))

    def test_explicit_no_doc_change_review_advances_source_commit(self):
        self.finalize_single()
        self.repo.write("src/orders.py", SOURCE + "\nREVIEWED = True\n")
        reviewed_head = self.repo.commit_path("src/orders.py", "change source")

        self.write_resolved_plan()
        finalize_context(self.root)

        fields = project_context_update.parse_frontmatter(
            (self.root / "docs/project-context.md").read_text(encoding="utf-8")
        )
        self.assertEqual(fields["source_commit"], reviewed_head)

    def test_multi_page_guide_search_and_generated_indexes(self):
        self.initialize_multi()
        self.write_resolved_plan()

        result = finalize_context(self.root)

        self.assertEqual(result["document_counts"]["routes"], 2)
        self.assertEqual(result["document_counts"]["indexes"], 1)
        area_index = self.root / "docs/project-context/orders/index.md"
        self.assertTrue(area_index.is_file())
        area_text = area_index.read_text(encoding="utf-8")
        self.assertIn("[주문 취소 가이드](cancel.md)", area_text)
        self.assertIn("[주문 조회 경로](query.md)", area_text)
        home_text = (self.root / "docs/project-context.md").read_text(
            encoding="utf-8"
        )
        self.assertIn("[orders 영역](project-context/orders/index.md)", home_text)
        metadata = json.loads(
            (self.root / "docs/project-context/.metadata.json").read_text(
                encoding="utf-8"
            )
        )
        self.assertEqual(
            {route["type"] for route in metadata["route_index"]},
            {"guide", "search"},
        )
        self.assertEqual(validate(self.root)[0], 0)

    def test_code_term_must_exist_inside_route_scope(self):
        self.initialize_single(code_terms=["MissingIdentifier"])
        self.write_resolved_plan()

        with self.assertRaisesRegex(
            ValueError, "code_term not found in reviewed route scope: MissingIdentifier"
        ):
            finalize_context(self.root)

        self.assertTrue((self.root / DEFAULT_TEMP_PLAN).is_file())
        self.assertFalse((self.root / "docs/project-context/.metadata.json").exists())

    def test_changed_route_dependency_fingerprint_returns_to_pending(self):
        self.finalize_single()
        metadata = json.loads(
            (self.root / "docs/project-context/.metadata.json").read_text(
                encoding="utf-8"
            )
        )
        previous = next(
            entry for entry in metadata["resolutions"] if entry["id"] == "route:home"
        )
        self.repo.write("src/orders.py", SOURCE + "\nCANCEL_REASON = 'customer'\n")
        self.repo.commit_path("src/orders.py", "change route dependency")

        plan = build_plan(self.root)
        current = next(
            entry for entry in plan["resolutions"] if entry["id"] == "route:home"
        )

        self.assertNotEqual(current["fingerprint"], previous["fingerprint"])
        self.assertEqual(current["resolution"], "pending")

    def test_changed_excluded_coverage_blob_returns_to_pending(self):
        self.initialize_single()
        self.repo.write("ops/run.sh", "echo before\n")
        self.repo.commit_path("ops/run.sh", "add operations script")
        resolved = self.write_resolved_plan(exclude_coverage=True)
        ops_candidate = next(
            candidate
            for candidate in resolved["candidates"]
            if candidate["candidate_kind"] == "coverage"
            and candidate["root"] == "ops"
        )
        finalize_context(self.root)
        metadata = json.loads(
            (self.root / "docs/project-context/.metadata.json").read_text(
                encoding="utf-8"
            )
        )
        previous = next(
            entry
            for entry in metadata["resolutions"]
            if entry["id"] == ops_candidate["id"]
        )
        self.assertEqual(previous["resolution"], "excluded")

        self.repo.write("ops/run.sh", "echo after\n")
        self.repo.commit_path("ops/run.sh", "change operations script")
        plan = build_plan(self.root)
        current = next(
            entry
            for entry in plan["resolutions"]
            if entry["id"] == ops_candidate["id"]
        )

        self.assertNotEqual(current["fingerprint"], previous["fingerprint"])
        self.assertEqual(current["resolution"], "pending")
        self.assertIn("resolve-candidates", plan["required_actions"])

    def test_legacy_plan_and_history_are_hard_rejected(self):
        self.initialize_single()
        legacy_plan = self.repo.write("docs/project-context/_plan.md", "legacy\n")
        with self.assertRaisesRegex(ValueError, "legacy _plan.md/HISTORY.md"):
            build_plan(self.root)
        legacy_plan.unlink()

        self.repo.write("docs/project-context/HISTORY.md", "legacy\n")
        with self.assertRaisesRegex(ValueError, "legacy _plan.md/HISTORY.md"):
            build_plan(self.root)

    def test_remove_previews_then_removes_only_managed_context(self):
        self.finalize_single()
        agent = self.root / "AGENTS.md"
        agent.write_text(
            "# User rules\n\n" + AGENT_SECTION + "\n# Tail\n",
            encoding="utf-8",
        )
        preserved = self.repo.write(
            "docs/project-context/keep.bin", "user-owned\n"
        )

        preview = project_context_update.remove_context(self.root)

        self.assertFalse(preview["written"])
        self.assertTrue((self.root / "docs/project-context.md").is_file())
        self.assertTrue(preserved.is_file())

        result = project_context_update.remove_context(self.root, write=True)

        self.assertTrue(result["written"])
        self.assertFalse((self.root / "docs/project-context.md").exists())
        self.assertFalse(
            (self.root / "docs/project-context/.metadata.json").exists()
        )
        self.assertEqual(preserved.read_text(encoding="utf-8"), "user-owned\n")
        self.assertEqual(
            agent.read_text(encoding="utf-8"), "# User rules\n\n\n\n# Tail\n"
        )
        self.assertTrue((self.root / "src/orders.py").is_file())
        self.assertEqual(
            project_context_update.remove_context(self.root, write=True)[
                "removed_paths"
            ],
            [],
        )

    def test_remove_deletes_marker_only_agent_file(self):
        self.finalize_single()
        agent = self.root / "AGENTS.md"

        project_context_update.remove_context(self.root, write=True)

        self.assertFalse(agent.exists())

    def test_remove_preserves_agent_changed_during_atomic_write(self):
        self.finalize_single()
        agent = self.root / "AGENTS.md"
        agent.write_text(
            "# User rules\n\n" + agent.read_text(encoding="utf-8"),
            encoding="utf-8",
        )
        external = agent.read_text(encoding="utf-8") + "\n# External edit\n"
        original_fsync = project_context_safety.os.fsync
        changed = False

        def change_agent_during_fsync(descriptor):
            nonlocal changed
            if not changed:
                changed = True
                agent.write_text(external, encoding="utf-8")
            return original_fsync(descriptor)

        with patch.object(
            project_context_safety.os,
            "fsync",
            side_effect=change_agent_during_fsync,
        ):
            with self.assertRaisesRegex(ValueError, "changed during removal"):
                project_context_update.remove_context(self.root, write=True)

        self.assertEqual(agent.read_text(encoding="utf-8"), external)
        self.assertTrue((self.root / "docs/project-context.md").is_file())

    def test_remove_rejects_context_tree_symlink_before_writing(self):
        self.initialize_single()
        outside = self.repo.write("outside.txt", "keep\n")
        link = self.root / "docs/project-context/unsafe.md"
        link.parent.mkdir(parents=True, exist_ok=True)
        link.symlink_to(outside)
        before_agent = (self.root / "AGENTS.md").read_bytes()

        with self.assertRaisesRegex(ValueError, "symlink"):
            project_context_update.remove_context(self.root, write=True)

        self.assertTrue((self.root / "docs/project-context.md").is_file())
        self.assertEqual((self.root / "AGENTS.md").read_bytes(), before_agent)
        self.assertEqual(outside.read_text(encoding="utf-8"), "keep\n")

    def test_remove_shared_context_requires_flag_and_cleans_consumers(self):
        self.finalize_single()
        consumer = Path(self.worktree_temporary.name) / "consumer"
        self.repo.git("worktree", "add", "-b", "consumer", str(consumer))
        (consumer / "AGENTS.md").write_text(
            "# Consumer\n", encoding="utf-8"
        )
        share_with_worktrees(self.root)

        preview = project_context_update.remove_context(self.root)

        self.assertTrue(preview["requires_share_worktrees"])
        with self.assertRaisesRegex(ValueError, "--share-worktrees"):
            project_context_update.remove_context(self.root, write=True)
        self.assertTrue((self.root / "docs/project-context.md").is_file())

        project_context_update.remove_context(
            self.root, write=True, share_worktrees=True
        )

        self.assertFalse((self.root / "docs/project-context.md").exists())
        self.assertNotIn(
            "project-context:start",
            (consumer / "AGENTS.md").read_text(encoding="utf-8"),
        )
        self.assertIn(
            "# Consumer", (consumer / "AGENTS.md").read_text(encoding="utf-8")
        )

    def test_remove_cleans_accessible_prunable_consumer_marker(self):
        self.finalize_single()
        consumer = Path(self.worktree_temporary.name) / "consumer"
        self.repo.git("worktree", "add", "-b", "consumer", str(consumer))
        share_with_worktrees(self.root)
        git_file = consumer / ".git"
        hidden_git_file = consumer / ".git.disabled"
        git_file.rename(hidden_git_file)
        try:
            result = project_context_update.remove_context(
                self.root, write=True, share_worktrees=True
            )
        finally:
            hidden_git_file.rename(git_file)

        self.assertFalse((self.root / "docs/project-context.md").exists())
        self.assertFalse((self.root / "AGENTS.md").exists())
        self.assertFalse((consumer / "AGENTS.md").exists())
        self.assertTrue(any("prunable" in warning for warning in result["warnings"]))

    def test_remove_rejects_prunable_worktree_path_symlink(self):
        self.finalize_single()
        consumer = Path(self.worktree_temporary.name) / "consumer"
        hidden_consumer = Path(self.worktree_temporary.name) / "hidden-consumer"
        outside = Path(self.worktree_temporary.name) / "outside"
        self.repo.git("worktree", "add", "-b", "consumer", str(consumer))
        share_with_worktrees(self.root)
        consumer.rename(hidden_consumer)
        outside.mkdir()
        relative = Path(
            os.path.relpath(self.root / "docs/project-context.md", outside)
        ).as_posix()
        sentinel = shared_section(relative).encode("utf-8")
        (outside / "AGENTS.md").write_bytes(sentinel)
        consumer.symlink_to(outside, target_is_directory=True)
        try:
            with self.assertRaisesRegex(ValueError, "real directory"):
                project_context_update.remove_context(
                    self.root, write=True, share_worktrees=True
                )
        finally:
            consumer.unlink()
            hidden_consumer.rename(consumer)

        self.assertTrue((self.root / "docs/project-context.md").is_file())
        self.assertEqual((outside / "AGENTS.md").read_bytes(), sentinel)

    def test_remove_rejects_missing_non_prunable_worktree(self):
        self.finalize_single()
        consumer = Path(self.worktree_temporary.name) / "consumer"
        hidden_consumer = Path(self.worktree_temporary.name) / "hidden-consumer"
        self.repo.git("worktree", "add", "-b", "consumer", str(consumer))
        share_with_worktrees(self.root)
        self.repo.git("worktree", "lock", str(consumer))
        consumer.rename(hidden_consumer)
        try:
            with self.assertRaisesRegex(ValueError, "non-prunable"):
                project_context_update.remove_context(
                    self.root, write=True, share_worktrees=True
                )
        finally:
            hidden_consumer.rename(consumer)
            self.repo.git("worktree", "unlock", str(consumer))

        self.assertTrue((self.root / "docs/project-context.md").is_file())

    def test_remove_preserves_file_changed_after_preflight(self):
        self.finalize_single()
        home = self.root / "docs/project-context.md"
        agent = self.root / "AGENTS.md"
        agent.write_text(
            "# User rules\n\n" + agent.read_text(encoding="utf-8"),
            encoding="utf-8",
        )
        original_agent = agent.read_bytes()
        original_atomic_write = project_context_update.atomic_write_bytes
        changed = False

        def change_home_before_marker_write(path, content, **kwargs):
            nonlocal changed
            if not changed:
                changed = True
                home.write_text(
                    home.read_text(encoding="utf-8") + "\nexternal change\n",
                    encoding="utf-8",
                )
            original_atomic_write(path, content, **kwargs)

        with patch.object(
            project_context_update,
            "atomic_write_bytes",
            side_effect=change_home_before_marker_write,
        ):
            with self.assertRaisesRegex(ValueError, "changed during removal"):
                project_context_update.remove_context(self.root, write=True)

        self.assertIn("external change", home.read_text(encoding="utf-8"))
        self.assertEqual(agent.read_bytes(), original_agent)

    def test_remove_aborts_when_shared_marker_appears_during_write(self):
        self.finalize_single()
        consumer = Path(self.worktree_temporary.name) / "consumer"
        self.repo.git("worktree", "add", "-b", "consumer", str(consumer))
        home = self.root / "docs/project-context.md"
        canonical_agent = self.root / "AGENTS.md"
        canonical_agent.write_text(
            "# User rules\n\n" + canonical_agent.read_text(encoding="utf-8"),
            encoding="utf-8",
        )
        original_agent = canonical_agent.read_bytes()
        original_atomic_write = project_context_update.atomic_write_bytes
        changed = False

        def add_shared_marker_before_marker_write(path, content, **kwargs):
            nonlocal changed
            if not changed:
                changed = True
                relative = Path(os.path.relpath(home, consumer)).as_posix()
                (consumer / "AGENTS.md").write_text(
                    shared_section(relative), encoding="utf-8"
                )
            original_atomic_write(path, content, **kwargs)

        with patch.object(
            project_context_update,
            "atomic_write_bytes",
            side_effect=add_shared_marker_before_marker_write,
        ):
            with self.assertRaisesRegex(ValueError, "topology changed"):
                project_context_update.remove_context(self.root, write=True)

        self.assertTrue(home.is_file())
        self.assertEqual(canonical_agent.read_bytes(), original_agent)
        self.assertIn(
            "project-context:shared",
            (consumer / "AGENTS.md").read_text(encoding="utf-8"),
        )

    def test_remove_from_shared_consumer_is_rejected(self):
        self.finalize_single()
        consumer = Path(self.worktree_temporary.name) / "consumer"
        self.repo.git("worktree", "add", "-b", "consumer", str(consumer))
        share_with_worktrees(self.root)

        with self.assertRaisesRegex(ValueError, "canonical worktree"):
            project_context_update.remove_context(consumer, write=True)

        self.assertTrue((self.root / "docs/project-context.md").is_file())

    def test_remove_cli_previews_until_write_is_given(self):
        self.initialize_single()
        command = [
            sys.executable,
            str(SCRIPT_ROOT / "project_context_update.py"),
            "remove",
            str(self.root),
        ]

        preview = subprocess.run(
            command, check=False, text=True, capture_output=True
        )

        self.assertEqual(preview.returncode, 0, preview.stderr)
        self.assertFalse(json.loads(preview.stdout)["written"])
        self.assertTrue((self.root / "docs/project-context.md").is_file())

        removed = subprocess.run(
            [*command, "--write"], check=False, text=True, capture_output=True
        )

        self.assertEqual(removed.returncode, 0, removed.stderr)
        self.assertTrue(json.loads(removed.stdout)["written"])
        self.assertFalse((self.root / "docs/project-context.md").exists())

    def test_detector_false_positive_exclusion_is_valid_but_route_exclusion_is_not(self):
        self.initialize_single()
        plan = resolve_plan(build_plan(self.root), exclude_coverage=True)

        _, resolutions, _ = revalidate_plan(self.root, plan)
        excluded = [entry for entry in resolutions if entry["resolution"] == "excluded"]
        self.assertTrue(excluded)
        self.assertTrue(
            all(entry["reason_code"] == "detector_false_positive" for entry in excluded)
        )

        route = next(
            entry for entry in plan["resolutions"] if entry["id"].startswith("route:")
        )
        route.update(
            resolution="excluded",
            target_path="",
            reason_code="detector_false_positive",
            reason="route도 제외 시도",
        )
        with self.assertRaisesRegex(ValueError, "route candidate must resolve"):
            revalidate_plan(self.root, plan)

    def test_resolution_ids_and_reasons_are_validated_before_use(self):
        self.initialize_single()
        malformed = resolve_plan(build_plan(self.root), exclude_coverage=True)
        malformed["resolutions"][0]["id"] = []
        with self.assertRaisesRegex(ValueError, "ids must be non-empty strings"):
            revalidate_plan(self.root, malformed)

        unsafe = resolve_plan(build_plan(self.root), exclude_coverage=True)
        excluded = next(
            entry for entry in unsafe["resolutions"]
            if entry["resolution"] == "excluded"
        )
        excluded["reason"] = "token=abcdefghijklmnopqrst"
        with self.assertRaisesRegex(ValueError, "contains unsafe text"):
            revalidate_plan(self.root, unsafe)

    def test_lookup_routes_korean_term_and_bypasses_only_real_path(self):
        self.finalize_single()

        routed = lookup_context(self.root, "주문 취소")
        self.assertEqual(routed["mode"], "routing")
        self.assertTrue(routed["matched"])
        self.assertEqual(
            routed["selected_routes"]["primary"]["route_id"], "home"
        )

        direct = lookup_context(self.root, "src/orders.py")
        self.assertEqual(direct["mode"], "path")
        self.assertEqual(direct["path"], "src/orders.py")
        self.assertTrue(direct["bypass_project_context"])

        embedded = lookup_context(self.root, "src/orders.py 봐줘")
        self.assertEqual(embedded["mode"], "path")
        self.assertEqual(embedded["path"], "src/orders.py")

        natural_language = lookup_context(self.root, "주문 취소 경로")
        self.assertEqual(natural_language["mode"], "routing")
        self.assertTrue(natural_language["matched"])

    def test_lookup_matches_normalized_read_set_golden(self):
        self.initialize_multi()
        self.write_resolved_plan()
        finalize_context(self.root)

        result = lookup_context(self.root, ROUTING_GOLDEN["query"])
        primary = result["selected_routes"]["primary"]
        read_set = {primary["route_href"]}
        if primary["type"] == "search" or not primary["guide_body_trusted"]:
            read_set.update(primary["source_paths"])

        self.assertEqual(result["mode"], ROUTING_GOLDEN["mode"])
        self.assertEqual(read_set, set(ROUTING_GOLDEN["expected_read_set"]))
        self.assertTrue(
            read_set.isdisjoint(ROUTING_GOLDEN["forbidden_read_set"])
        )

    def test_direct_path_impact_adds_one_related_guide(self):
        self.initialize_multi()
        self.write_resolved_plan()
        finalize_context(self.root)

        ordinary = lookup_context(self.root, "src/orders.py 봐줘")
        self.assertNotIn("related_guide", ordinary)

        impact = lookup_context(self.root, "`src/orders.py` 변경 영향?")
        self.assertEqual(impact["mode"], "path")
        self.assertEqual(impact["path"], "src/orders.py")
        self.assertTrue(impact["bypass_project_context"])
        self.assertEqual(impact["related_guide"]["route_id"], "orders-guide")
        self.assertEqual(impact["related_guide"]["type"], "guide")
        self.assertEqual(
            impact["related_guide"]["source_paths"], ["src/orders.py"]
        )

        (self.root / "docs/project-context/.metadata.json").unlink()
        fallback = lookup_context(self.root, "src/orders.py 영향 범위")
        self.assertEqual(fallback["mode"], "path")
        self.assertNotIn("related_guide", fallback)

    def test_ambiguous_path_impact_does_not_choose_a_guide_by_route_id(self):
        routes = [
            {
                "route_id": route_id,
                "route_path": f"docs/project-context/routes/{route_id}.md",
                "type": "guide",
            }
            for route_id in ("first", "second")
        ]
        dependencies = {
            route["route_path"]: {"source_paths": ["src/service"]}
            for route in routes
        }

        self.assertIsNone(
            project_context_update._related_guide(
                routes, dependencies, "src/service/MemberService.java"
            )
        )

    def test_lookup_does_not_run_repository_wide_validation(self):
        self.finalize_single()

        with patch(
            "validate_project_context.validate",
            side_effect=AssertionError("full validation must stay off lookup hot path"),
        ):
            result = lookup_context(self.root, "주문 취소")

        self.assertEqual(
            result["selected_routes"]["primary"]["route_id"], "home"
        )

    def test_lookup_validates_only_the_routes_it_exposes(self):
        self.initialize_multi()
        self.write_resolved_plan()
        finalize_context(self.root)
        from validate_project_context import validate_lookup_routes

        seen: list[list[str]] = []

        def spy(root, projection, routes):
            seen.append([route["route_id"] for route in routes])
            return validate_lookup_routes(root, projection, routes)

        with patch("validate_project_context.validate_lookup_routes", side_effect=spy):
            result = lookup_context(self.root, "주문 취소")

        self.assertEqual(
            result["selected_routes"]["primary"]["route_id"], "orders-guide"
        )
        self.assertEqual(seen, [["orders-guide"]])

    def test_standalone_validator_cannot_bypass_temporary_plan(self):
        self.finalize_single()
        write_plan(self.root, build_plan(self.root))
        code, errors, _ = validate(self.root)
        self.assertEqual(code, 1)
        self.assertTrue(any("temporary plan" in error for error in errors))

        completed = subprocess.run(
            [
                sys.executable,
                "-B",
                str(SCRIPT_ROOT / "validate_project_context.py"),
                str(self.root),
                "--allow-temp-plan",
            ],
            check=False,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )

        self.assertEqual(completed.returncode, 2)
        self.assertIn("unrecognized arguments", completed.stderr)

    def test_direct_path_bypass_rejects_current_symlink(self):
        self.initialize_single()
        source = self.root / "src/orders.py"
        source.unlink()
        source.symlink_to("/etc/passwd")

        result = lookup_context(self.root, "src/orders.py")

        self.assertNotEqual(result.get("mode"), "path")

    def test_direct_path_bypass_rejects_missing_or_wrong_current_type(self):
        self.initialize_single()
        source = self.root / "src/orders.py"
        source.unlink()
        self.assertNotEqual(
            lookup_context(self.root, "src/orders.py").get("mode"), "path"
        )
        source.mkdir()
        self.assertNotEqual(
            lookup_context(self.root, "src/orders.py").get("mode"), "path"
        )

    def test_guide_trust_detects_staged_and_unstaged_changes_that_cancel(self):
        self.finalize_single()
        source = self.root / "src/orders.py"
        original = source.read_text(encoding="utf-8")
        source.write_text(original + "\nCHANGED = True\n", encoding="utf-8")
        self.repo.git("add", "--", "src/orders.py")
        source.write_text(original, encoding="utf-8")

        selected = lookup_context(self.root, "주문 취소")["selected_routes"]["primary"]

        self.assertFalse(selected["guide_body_trusted"])
        self.assertEqual(selected["scope_status"]["staged_changes"], ["src/orders.py"])
        self.assertEqual(selected["scope_status"]["unstaged_changes"], ["src/orders.py"])
        code, _, warnings = validate(self.root)
        self.assertEqual(code, 0)
        self.assertTrue(any("src/orders.py" in warning for warning in warnings))

    def test_finalize_repairs_invalid_metadata_timestamp(self):
        self.finalize_single()
        metadata_path = self.root / "docs/project-context/.metadata.json"
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        metadata["updated_at"] = "invalid"
        metadata_path.write_text(json.dumps(metadata), encoding="utf-8")
        write_plan(self.root, build_plan(self.root))

        result = finalize_context(self.root)

        self.assertTrue(result["metadata_written"])
        self.assertEqual(validate(self.root)[0], 0)

    def test_lookup_rejects_untrusted_metadata_shapes(self):
        self.finalize_single()
        metadata_path = self.root / "docs/project-context/.metadata.json"
        original = json.loads(metadata_path.read_text(encoding="utf-8"))

        malformed = json.loads(json.dumps(original))
        malformed["route_dependencies"] = []
        metadata_path.write_text(json.dumps(malformed), encoding="utf-8")
        self.assertEqual(
            lookup_context(self.root, "주문 취소")["reason"],
            "unsafe-route-dependencies",
        )

        escaped = json.loads(json.dumps(original))
        escaped["route_index"][0]["route_path"] = "../outside.md"
        metadata_path.write_text(json.dumps(escaped), encoding="utf-8")
        self.assertEqual(
            lookup_context(self.root, "주문 취소")["reason"],
            "unsafe-route-index",
        )

    def test_lookup_rejects_stale_docs_forged_scope_and_source_commit(self):
        self.finalize_single()
        metadata_path = self.root / "docs/project-context/.metadata.json"
        home_path = self.root / "docs/project-context.md"
        original_metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        original_home = home_path.read_text(encoding="utf-8")

        home_path.write_text(original_home + "\nSTALE HOME\n", encoding="utf-8")
        self.assertEqual(
            lookup_context(self.root, "주문 취소")["reason"],
            "stale-route-index",
        )
        home_path.write_text(original_home, encoding="utf-8")

        forged_scope = json.loads(json.dumps(original_metadata))
        dependency = forged_scope["route_dependencies"]["docs/project-context.md"]
        dependency["source_paths"] = ["AGENTS.md"]
        dependency["dependency_paths"] = ["AGENTS.md"]
        forged_scope["source_map"]["docs/project-context.md"] = ["AGENTS.md"]
        metadata_path.write_text(json.dumps(forged_scope), encoding="utf-8")
        self.assertEqual(
            lookup_context(self.root, "주문 취소")["reason"],
            "stale-or-invalid-metadata",
        )

        self.repo.write("src/orders.py", SOURCE + "\nNEW_VERSION = True\n")
        new_head = self.repo.commit_path("src/orders.py", "change source")
        forged_commit = json.loads(json.dumps(original_metadata))
        forged_commit["source_commit"] = new_head
        forged_commit["reviewed_commit"] = new_head
        metadata_path.write_text(json.dumps(forged_commit), encoding="utf-8")
        self.assertEqual(
            lookup_context(self.root, "주문 취소")["reason"],
            "stale-or-invalid-metadata",
        )

    def test_lookup_validates_routing_projection_not_full_coverage_inventory(self):
        self.finalize_single()
        metadata_path = self.root / "docs/project-context/.metadata.json"
        original = json.loads(metadata_path.read_text(encoding="utf-8"))

        missing_resolution = json.loads(json.dumps(original))
        missing_resolution["resolutions"] = [
            entry
            for entry in missing_resolution["resolutions"]
            if entry["id"].startswith("route:")
        ]
        metadata_path.write_text(json.dumps(missing_resolution), encoding="utf-8")
        self.assertTrue(lookup_context(self.root, "주문 취소")["matched"])
        self.assertEqual(validate(self.root)[0], 1)

        invalid_scalars = json.loads(json.dumps(original))
        invalid_scalars.update(
            generator="other",
            inventory_version=999,
            primary_doc="../other.md",
            run_mode="bogus",
            updated_at="bad",
        )
        metadata_path.write_text(json.dumps(invalid_scalars), encoding="utf-8")
        self.assertEqual(
            lookup_context(self.root, "주문 취소")["reason"],
            "stale-or-invalid-metadata",
        )

    def test_lookup_does_not_link_or_trust_unsafe_context_content(self):
        self.finalize_single()
        metadata_path = self.root / "docs/project-context/.metadata.json"
        home_path = self.root / "docs/project-context.md"
        home_path.write_text(
            home_path.read_text(encoding="utf-8")
            + "\npassword=Abc!defghijklmnop\n",
            encoding="utf-8",
        )
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        docs = discover_docs(self.root, "docs/project-context.md")
        metadata["doc_hashes"] = page_content_hashes(
            self.root, metadata["pages"]
        )
        metadata["index_hashes"] = page_content_hashes(
            self.root, metadata["indexes"]
        )
        metadata["content_hash"] = docs_content_hash(self.root, docs)
        metadata_path.write_text(json.dumps(metadata), encoding="utf-8")

        result = lookup_context(self.root, "주문 취소")

        self.assertEqual(result["reason"], "stale-or-invalid-metadata")
        self.assertNotIn("fallback", result)

    def test_lookup_does_not_link_a_symlinked_home_without_metadata(self):
        self.initialize_single()
        home = self.root / "docs/project-context.md"
        home.unlink()
        home.symlink_to("/etc/passwd")

        result = lookup_context(self.root, "주문 취소")

        self.assertEqual(result["reason"], "missing-or-invalid-metadata")
        self.assertNotIn("fallback", result)

    def test_lookup_rejects_search_route_missing_required_semantics(self):
        self.initialize_multi()
        self.write_resolved_plan()
        finalize_context(self.root)
        search = self.root / "docs/project-context/orders/query.md"
        search.write_text(
            search.read_text(encoding="utf-8").replace(
                "## 검색법\n\n`cancel_order` 식별자를 검색한다.\n\n",
                "",
            ),
            encoding="utf-8",
        )
        metadata_path = self.root / "docs/project-context/.metadata.json"
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        docs = discover_docs(self.root, "docs/project-context.md")
        metadata["doc_hashes"] = page_content_hashes(
            self.root, metadata["pages"]
        )
        metadata["content_hash"] = docs_content_hash(self.root, docs)
        metadata_path.write_text(json.dumps(metadata), encoding="utf-8")

        result = lookup_context(self.root, "주문 조회")

        self.assertEqual(result["reason"], "stale-or-invalid-metadata")

    def test_validate_handles_malformed_metadata_and_json_cli_fails(self):
        self.finalize_single()
        metadata_path = self.root / "docs/project-context/.metadata.json"
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        metadata["resolutions"][0]["id"] = []
        metadata_path.write_text(json.dumps(metadata), encoding="utf-8")

        code, errors, _ = validate(self.root)
        self.assertEqual(code, 1)
        self.assertTrue(any("ids must be non-empty strings" in error for error in errors))
        completed = subprocess.run(
            [
                sys.executable,
                "-B",
                str(SCRIPT_ROOT / "project_context_update.py"),
                "validate",
                str(self.root),
                "--json",
            ],
            check=False,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        self.assertEqual(completed.returncode, 1, completed.stderr)
        self.assertFalse(json.loads(completed.stdout)["ok"])

    def test_context_hash_ignores_unmanaged_empty_directories(self):
        self.finalize_single()
        empty = self.root / "docs/project-context/local-empty"
        empty.mkdir()
        self.assertEqual(validate(self.root)[0], 0)
        empty.rmdir()
        self.assertEqual(validate(self.root)[0], 0)

    def test_export_ignore_does_not_hide_pinned_source(self):
        self.initialize_single()
        self.repo.write(".gitattributes", "src/orders.py export-ignore\n")
        head = self.repo.commit_path(".gitattributes", "hide source from archives")

        self.assertEqual(git_show_many(self.root, head, ["src/orders.py"]), {
            "src/orders.py": SOURCE
        })
        self.write_resolved_plan(exclude_coverage=True)
        finalize_context(self.root)
        self.assertEqual(validate(self.root)[0], 0)

    def test_managed_parent_symlink_is_rejected_before_document_discovery(self):
        self.repo.write("src/orders.py", SOURCE)
        self.repo.write("AGENTS.md", AGENT_SECTION)
        self.repo.commit_all()
        outside = Path(self.worktree_temporary.name) / "outside-docs"
        outside.mkdir()
        (outside / "project-context.md").write_text("outside\n", encoding="utf-8")
        (self.root / "docs").symlink_to(outside, target_is_directory=True)

        with self.assertRaisesRegex(ValueError, "parent must not be a symlink: docs"):
            build_plan(self.root)

    def test_plan_reports_invalid_flat_document_layout(self):
        self.initialize_single()
        self.repo.write("docs/project-context/orphan.md", guide_route())

        plan = build_plan(self.root)

        self.assertTrue(plan["route_errors"])
        self.assertIn("fix-route-contract", plan["required_actions"])

    def test_plan_binds_every_review_field_and_drops_invalid_carried_resolution(self):
        self.initialize_single()
        plan = resolve_plan(build_plan(self.root))
        plan["project_profile"] = {"id": "forged"}
        with self.assertRaisesRegex(ValueError, "immutable baseline"):
            revalidate_plan(self.root, plan)
        with self.assertRaisesRegex(ValueError, "immutable baseline"):
            revalidate_plan(
                self.root,
                {"plan_schema_version": 1, "inventory_version": 1},
            )

        write_plan(self.root, resolve_plan(build_plan(self.root), exclude_coverage=True))
        finalize_context(self.root)
        metadata_path = self.root / "docs/project-context/.metadata.json"
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        excluded = next(
            entry for entry in metadata["resolutions"]
            if entry["resolution"] == "excluded"
        )
        excluded.update(
            target_path="docs/project-context.md",
            reason_code="bogus",
            reason="",
        )
        metadata_path.write_text(json.dumps(metadata), encoding="utf-8")

        next_plan = build_plan(self.root)

        self.assertTrue(next_plan["resolutions"])
        self.assertTrue(
            all(entry["resolution"] == "pending" for entry in next_plan["resolutions"])
        )
        self.assertIn("resolve-candidates", next_plan["required_actions"])

    def test_validator_rejects_unsafe_document_text_and_missing_agent_marker(self):
        self.finalize_single()
        home = self.root / "docs/project-context.md"
        home.write_text(
            home.read_text(encoding="utf-8")
            + "\n[Outside](../../outside.md)\nhttp://localhost:8080/admin\n/etc/app/config\n",
            encoding="utf-8",
        )
        self.repo.write("CLAUDE.md", "# Existing instructions\n")

        code, errors, _ = validate(self.root)

        self.assertEqual(code, 1)
        self.assertTrue(any("Markdown link escapes" in error for error in errors))
        self.assertTrue(any("private URL" in error for error in errors))
        self.assertTrue(any("host-local absolute path" in error for error in errors))
        self.assertTrue(any("CLAUDE.md: must contain exactly one" in error for error in errors))

    def test_finalize_rejects_sensitive_and_symlinked_local_links(self):
        self.initialize_single()
        home = self.root / "docs/project-context.md"
        home.write_text(
            home.read_text(encoding="utf-8").replace(
                "\n## 근거",
                "\n[Secret](../.env)\n[Git](../.git/config)\n\n## 근거",
            ),
            encoding="utf-8",
        )
        self.repo.write(".env", "TOKEN=not-a-real-secret\n")
        self.repo.commit_all("add unsafe links")
        self.write_resolved_plan()
        with self.assertRaisesRegex(ValueError, "local link target is excluded"):
            finalize_context(self.root)

        plan_path = self.root / DEFAULT_TEMP_PLAN
        plan_path.unlink()
        home.write_text(single_page(), encoding="utf-8")
        alias = self.root / "src/alias.py"
        alias.symlink_to("orders.py")
        self.repo.write(
            "docs/project-context.md",
            single_page().replace(
                "\n## 근거", "\n[Alias](../src/alias.py)\n\n## 근거"
            ),
        )
        self.repo.commit_all("add symlink link")
        self.write_resolved_plan()
        with self.assertRaisesRegex(ValueError, "must not traverse a symlink"):
            finalize_context(self.root)

    def test_search_instructions_must_have_visible_content(self):
        self.initialize_multi()
        search = self.root / "docs/project-context/orders/query.md"
        search.write_text(
            search.read_text(encoding="utf-8")
            .replace("`cancel_order` 식별자를 검색한다.", "<!-- TODO -->")
            .replace(
                "`src/orders.py`의 반환 상태를 확인한다.",
                "<!-- TODO -->",
            ),
            encoding="utf-8",
        )
        self.repo.commit_all("hide search instructions")
        self.write_resolved_plan()

        with self.assertRaisesRegex(ValueError, "must not be empty"):
            finalize_context(self.root)

    def test_invalid_utf8_managed_markdown_is_rejected(self):
        self.initialize_single()
        home = self.root / "docs/project-context.md"
        home.write_bytes(home.read_bytes() + b"\xff")

        with self.assertRaises(UnicodeDecodeError):
            build_plan(self.root)

    def test_canonical_terms_use_visible_blocks_and_reject_excluded_context(self):
        self.repo.write(
            "CONTEXT.md",
            """# Terms

```md
**Fake**:
Not a real glossary term.
```

**Cancellation**:
Definition A.
""",
        )
        self.repo.write("src/orders.py", SOURCE)
        first = self.repo.commit_all()
        first_hashes, errors = _canonical_term_hashes(
            self.root, first, "CONTEXT.md", ["Cancellation"]
        )
        self.assertEqual(errors, [])

        self.repo.write(
            "CONTEXT.md",
            (self.root / "CONTEXT.md").read_text(encoding="utf-8").replace(
                "Definition A.", "Definition B."
            ),
        )
        second = self.repo.commit_path("CONTEXT.md", "change glossary meaning")
        second_hashes, errors = _canonical_term_hashes(
            self.root, second, "CONTEXT.md", ["Cancellation"]
        )
        self.assertEqual(errors, [])
        self.assertNotEqual(first_hashes, second_hashes)
        self.assertTrue(
            _canonical_term_hashes(self.root, second, "CONTEXT.md", ["Fake"])[1]
        )
        self.assertIn(
            "excluded from source inventory",
            _canonical_term_hashes(self.root, second, ".env", ["Secret"])[1][0],
        )

    def test_canonical_term_blocks_end_at_setext_and_raw_html_headings(self):
        self.repo.write(
            "CONTEXT.md",
            """**Cancellation**:
Stable cancellation definition.
Other
-----
alpha

**Refund**:
Stable refund definition.
<h3>Other</h3>
beta
""",
        )
        first = self.repo.commit_all("add glossary heading boundaries")
        expected, errors = _canonical_term_hashes(
            self.root, first, "CONTEXT.md", ["Cancellation", "Refund"]
        )
        self.assertEqual(errors, [])

        self.repo.write(
            "CONTEXT.md",
            (self.root / "CONTEXT.md")
            .read_text(encoding="utf-8")
            .replace("alpha", "changed alpha")
            .replace("beta", "changed beta"),
        )
        second = self.repo.commit_path("CONTEXT.md", "change unrelated glossary text")
        actual, errors = _canonical_term_hashes(
            self.root, second, "CONTEXT.md", ["Cancellation", "Refund"]
        )

        self.assertEqual(errors, [])
        self.assertEqual(actual, expected)

    def test_canonical_term_requires_visible_definition_content(self):
        self.repo.write("CONTEXT.md", "**Cancellation**:\n")
        empty = self.repo.commit_all("add empty glossary term")
        _, errors = _canonical_term_hashes(
            self.root, empty, "CONTEXT.md", ["Cancellation"]
        )
        self.assertTrue(any("definition content" in error for error in errors))

        self.repo.write("CONTEXT.md", "**Cancellation**:\n---\nOther text\n")
        setext = self.repo.commit_path("CONTEXT.md", "make term a setext heading")
        _, errors = _canonical_term_hashes(
            self.root, setext, "CONTEXT.md", ["Cancellation"]
        )
        self.assertTrue(any("exactly once" in error for error in errors))

    def test_lookup_rejects_non_regular_metadata_without_opening_it(self):
        self.finalize_single()
        metadata = self.root / "docs/project-context/.metadata.json"
        metadata.unlink()
        os.mkfifo(metadata)

        result = lookup_context(self.root, "주문 취소")

        self.assertEqual(result["reason"], "unsafe-metadata-path")

    def test_finalize_rejects_head_change_before_metadata_write(self):
        self.initialize_single()
        self.write_resolved_plan()
        original = project_context_update._set_home_metadata

        def advance_head(*args, **kwargs):
            expected = original(*args, **kwargs)
            self.repo.write("src/orders.py", SOURCE + "\nNEW_HEAD = True\n")
            self.repo.commit_path("src/orders.py", "advance during finalize")
            return expected

        with patch.object(project_context_update, "_set_home_metadata", advance_head):
            with self.assertRaisesRegex(ValueError, "HEAD changed during finalize"):
                finalize_context(self.root)
        self.assertTrue((self.root / DEFAULT_TEMP_PLAN).is_file())
        self.assertFalse((self.root / "docs/project-context/.metadata.json").exists())

    def test_finalize_rejects_context_change_during_generation(self):
        self.initialize_single()
        self.write_resolved_plan()
        original = project_context_update._set_home_metadata

        def edit_context(*args, **kwargs):
            expected = original(*args, **kwargs)
            home = self.root / "docs/project-context.md"
            home.write_text(
                home.read_text(encoding="utf-8") + "\nUNREVIEWED DURING FINALIZE\n",
                encoding="utf-8",
            )
            return expected

        with patch.object(project_context_update, "_set_home_metadata", edit_context):
            with self.assertRaisesRegex(ValueError, "context changed during finalize"):
                finalize_context(self.root)
        self.assertTrue((self.root / DEFAULT_TEMP_PLAN).is_file())
        self.assertFalse((self.root / "docs/project-context/.metadata.json").exists())
        self.assertIn(
            "UNREVIEWED DURING FINALIZE",
            (self.root / "docs/project-context.md").read_text(encoding="utf-8"),
        )

    def test_shared_worktree_reuses_routes_but_checks_consumer_source(self):
        self.finalize_single()
        consumer = Path(self.worktree_temporary.name) / "consumer"
        self.repo.git("worktree", "add", "-q", "--detach", str(consumer), "HEAD")
        share_with_worktrees(self.root)

        result = lookup_context(consumer, "주문 취소")
        selected = result["selected_routes"]["primary"]

        self.assertEqual(selected["source_paths"], ["src/orders.py"])
        self.assertTrue(selected["guide_body_trusted"])
        self.assertFalse(Path(selected["route_href"]).is_absolute())


if __name__ == "__main__":
    unittest.main()
