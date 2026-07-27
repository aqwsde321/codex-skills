#!/usr/bin/env python3
from __future__ import annotations

import os
import sys

if __name__ == "__main__" and not sys.flags.dont_write_bytecode:
    os.execv(sys.executable, [sys.executable, "-B", *sys.argv])

import argparse
import json
from pathlib import Path


SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from project_context_index import (  # noqa: E402
    CONCEPT_FIELD_LIMITS,
    INDEX_END_MARKER,
    INDEX_FIELD_LIMITS,
    INDEX_START_MARKER,
    format_wiki_document_counts,
    new_area_index_markdown,
    parse_frontmatter,
    remove_context_index,
    render_context_indexes,
    replace_context_index,
    replace_or_insert_home_context_index,
    set_frontmatter_field,
    validate_entry_fields,
    wiki_document_counts,
    wiki_inventory,
)
from project_context_agents import (  # noqa: E402
    END_MARKER as AGENT_END_MARKER,
    START_MARKER as AGENT_START_MARKER,
    shared_agent_files,
)
from project_context_contract import (  # noqa: E402
    COVERAGE_VERSION,
    DOMAIN_INVENTORY_VERSION,
    GENERATOR,
    GENERATOR_VERSION,
    SCHEMA_VERSION,
)
from project_context_coverage import (  # noqa: E402
    coverage_candidate_map,
    coverage_candidates_at_commit,
    public_coverage_candidates,
)
from project_context_domain import (  # noqa: E402
    spring_domain_candidates_at_commit,
)
from project_context_markdown import (  # noqa: E402
    is_external_link_target as is_external_target,
    iter_inline_links,
    iter_relative_link_targets as iter_relative_links,
    repo_relative_link_path,
)
from project_context_metadata import (  # noqa: E402
    _resolve_domain_entries,
    coverage_resolutions_for_plan,
    domain_resolutions_for_plan,
    metadata_coverage_is_in_history,
    record_metadata as _record_metadata,
)
from project_context_plan import (  # noqa: E402
    build_plan,
    coverage_candidate_details,
    domain_candidate_details,
    delete_temp_plan,
    format_plan,
    format_temp_plan,
    has_project_context_plan_sentinel,
    parse_coverage_resolutions,
    parse_domain_resolutions,
    parse_local_context_resolutions,
    parse_unmapped_resolutions,
    render_coverage_resolution_block,
    render_domain_resolution_block,
    resolve_coverage_candidates,
    resolve_domain_candidates,
    resolve_local_context_drift,
    resolve_unmapped_changes,
    write_temp_plan as _write_temp_plan,
)

from project_context_repository import (  # noqa: E402
    DEFAULT_DOC,
    DEFAULT_DOC_DIR,
    DEFAULT_METADATA,
    DEFAULT_TEMP_PLAN,
    HIGH_SIGNAL_PATHS,
    HIGH_SIGNAL_PREFIXES,
    COVERAGE_END_MARKER,
    COVERAGE_START_MARKER,
    DOMAIN_END_MARKER,
    DOMAIN_START_MARKER,
    LEGACY_PLAN_SENTINELS,
    LOCAL_CONTEXT_END_MARKER,
    LOCAL_CONTEXT_START_MARKER,
    PLAN_SENTINEL,
    SNAPSHOT_EXCLUDED_PATHS,
    UNMAPPED_END_MARKER,
    UNMAPPED_START_MARKER,
    build_git_summary,
    collect_doc_sources,
    collect_git_changes,
    committed_source_change_paths,
    context_lineage_conflict,
    dirty_generated_context_change_paths,
    discover_docs,
    docs_content_hash,
    docs_unchanged_for_recording,
    git_commit_is_ancestor,
    git_head,
    git_output,
    git_show,
    git_untracked_paths,
    ignored_worktree_source_paths,
    is_agent_reference_only_committed_change,
    is_agent_reference_only_history,
    is_agent_reference_only_worktree_change,
    is_expected_snapshot_race_error,
    is_generated_doc_path,
    is_generated_metadata_path,
    is_high_signal,
    is_structured_update_metadata,
    load_last_update_metadata,
    load_previous_context,
    local_context_drift_paths,
    map_affected_docs,
    markdown_scalar,
    parse_name_status_z,
    parse_status_z,
    path_affects_source,
    read_json,
    read_source_commit_from_doc,
    read_text,
    require_pinned_head,
    run_git,
    run_git_block_from_changes,
    safe_json_dumps,
    snapshot_file_bytes,
    soft_diff_budget_warnings,
    strip_agent_reference,
    summarize_update_metadata,
)
from project_context_wiki import (  # noqa: E402
    _apply_context_writes,
    _prepare_context_index_sync,
    _prepare_wiki_migration,
    _remove_created_context_directories,
    _resolve_migration_commit_oid,
    _restore_context_writes,
    _snapshot_migration_state,
    build_wiki_migration,
    context_index_needs_sync,
    sync_context_index as _sync_context_index,
)


from project_context_graph import (  # noqa: E402
    collect_semantic_relationships,
    page_content_hashes,
)
from project_context_history import (  # noqa: E402
    DEFAULT_HISTORY,
    history_markdown_hash,
    render_history_update,
)
from project_context_safety import (  # noqa: E402
    atomic_write_bytes,
    atomic_write_text,
    canonical_commit_oid,
    context_tree_symlinks,
    git_ignored_paths,
    is_utc_millisecond_timestamp,
    normalize_utc_millisecond_timestamp,
    require_expected_path,
    require_git_repository,
    require_regular_file_or_missing,
    resolve_commit_oid,
    run_git_bytes,
    symlink_parent,
)
from project_context_structure import (  # noqa: E402
    assess_primary_structure as document_structure_issues,
)


def write_temp_plan(root: Path, plan_rel: str, plan: dict) -> Path:
    return _write_temp_plan(root, plan_rel, plan, writer=atomic_write_text)


def apply_wiki_migration(root: Path, doc_rel: str, run_mode: str) -> dict:
    plan_path = root / DEFAULT_TEMP_PLAN
    if plan_path.is_symlink():
        raise ValueError(
            f"temporary plan path must not be a symlink: {DEFAULT_TEMP_PLAN}"
        )
    plan_bytes = snapshot_file_bytes(plan_path)
    if plan_path.exists() and plan_bytes is None:
        raise ValueError(
            f"temporary plan path must be a regular file: {DEFAULT_TEMP_PLAN}"
        )
    plan_markdown = (
        plan_bytes.decode("utf-8") if plan_bytes is not None else None
    )
    if plan_markdown is not None and not has_project_context_plan_sentinel(
        plan_markdown
    ):
        raise ValueError("refusing to use a non-project-context plan")
    preflight_plan = build_plan(root, doc_rel, DEFAULT_METADATA)
    preflight_local_resolutions = resolve_local_context_drift(
        preflight_plan, plan_markdown
    )
    plan, documents = _prepare_wiki_migration(root, doc_rel)
    previous_metadata = read_json(root / DEFAULT_METADATA) or {}
    migration_source_commit = parse_frontmatter(documents[doc_rel])["source_commit"]
    metadata_reviewed_commit = previous_metadata.get("reviewed_commit")
    previous_reviewed_commit = _resolve_migration_commit_oid(
        root, metadata_reviewed_commit
    )
    migration_reviewed_commit = (
        previous_reviewed_commit
        if previous_reviewed_commit
        and migration_source_commit
        and git_commit_is_ancestor(
            root, migration_source_commit, previous_reviewed_commit
        )
        and git_commit_is_ancestor(root, previous_reviewed_commit, "HEAD")
        else migration_source_commit
    )
    migration_paths = sorted(
        set(documents)
        | set(plan["moves"])
        | {DEFAULT_METADATA}
        | ({DEFAULT_TEMP_PLAN} if plan_bytes is not None else set())
    )
    originals, created_parent_dirs = _snapshot_migration_state(
        root, migration_paths
    )
    written_docs: list[str] = []
    try:
        for target, markdown in documents.items():
            target_path = root / target
            if (
                target_path.is_file()
                and not target_path.is_symlink()
                and read_text(target_path) == markdown
            ):
                continue
            atomic_write_text(target_path, markdown)
            written_docs.append(target)
        for source, target in plan["moves"].items():
            if source != target:
                (root / source).unlink()

        sync_result = sync_context_index(root, doc_rel)
        docs = discover_docs(root, doc_rel)
        migration_inventory = wiki_inventory(docs, doc_rel)
        migration_pages = list(migration_inventory["pages"])
        migration_indexes = list(migration_inventory["indexes"])
        migration_doc_hashes = page_content_hashes(root, migration_pages)
        migration_index_hashes = page_content_hashes(root, migration_indexes)
        migration_coverage = coverage_resolutions_for_plan(
            root,
            coverage_candidates_at_commit(root, migration_reviewed_commit),
            migration_pages,
            (
                previous_metadata
                if metadata_coverage_is_in_history(
                    root, previous_metadata, migration_reviewed_commit
                )
                else None
            ),
        )
        migration_domains = domain_resolutions_for_plan(
            root,
            spring_domain_candidates_at_commit(root, migration_reviewed_commit),
            list(migration_inventory["concepts"]),
            (
                previous_metadata
                if metadata_coverage_is_in_history(
                    root, previous_metadata, migration_reviewed_commit
                )
                else None
            ),
        )
        reviewed_reasons = {
            plan["moves"].get(entry["path"], entry["path"]): entry["reason"]
            for entry in preflight_local_resolutions
            if entry["resolution"] == "reviewed"
        }
        migration_local_resolutions = [
            {
                "path": path,
                "resolution": "reviewed",
                "reason": reviewed_reasons.get(
                    path,
                    "schema v2 migration deterministically moved or generated this managed context path",
                ),
            }
            for path in local_context_drift_paths(
                root,
                docs,
                migration_pages,
                migration_indexes,
                migration_doc_hashes,
                migration_index_hashes,
                previous_metadata,
                doc_rel,
            )
        ]
        current_hash = docs_content_hash(root, docs)
        metadata = record_metadata(
            root,
            doc_rel,
            DEFAULT_METADATA,
            run_mode,
            True,
            current_hash,
            coverage_resolutions=migration_coverage,
            domain_resolutions=migration_domains,
            local_context_resolutions=migration_local_resolutions,
            reviewed_commit_override=migration_reviewed_commit,
            allow_pending_coverage=True,
            allow_pending_domains=True,
        )
        plan_deleted = False
        if plan_bytes is not None:
            _, plan_deleted = delete_temp_plan(root, DEFAULT_TEMP_PLAN)
    except BaseException:
        _restore_context_writes(root, originals, "migration path")
        _remove_created_context_directories(root, created_parent_dirs)
        raise
    return {
        **plan,
        "applied": True,
        "written_docs": sorted(written_docs),
        "sync": sync_result,
        "plan_deleted": plan_deleted if plan_bytes is not None else False,
        "metadata": metadata,
        "coverage_pending": any(
            entry["resolution"] == "pending"
            for entry in metadata.get("coverage_resolutions", [])
        ),
        "domain_pending": any(
            entry["resolution"] == "pending"
            for entry in metadata.get("domain_resolutions", [])
        ),
    }


def sync_context_index(root: Path, doc_rel: str) -> dict:
    return _sync_context_index(root, doc_rel, writer=atomic_write_text)


def record_metadata(
    root: Path,
    doc_rel: str,
    metadata_rel: str,
    run_mode: str,
    if_changed: bool,
    before_hash: str | None,
    *,
    write: bool = True,
    unmapped_resolutions: list[dict[str, str]] | None = None,
    coverage_resolutions: list[dict[str, str]] | None = None,
    domain_resolutions: list[dict[str, str]] | None = None,
    local_context_resolutions: list[dict[str, str]] | None = None,
    reviewed_commit_override: str | None = None,
    allow_pending_coverage: bool = False,
    allow_pending_domains: bool = False,
) -> dict:
    return _record_metadata(
        root,
        doc_rel,
        metadata_rel,
        run_mode,
        if_changed,
        before_hash,
        write=write,
        unmapped_resolutions=unmapped_resolutions,
        coverage_resolutions=coverage_resolutions,
        domain_resolutions=domain_resolutions,
        local_context_resolutions=local_context_resolutions,
        reviewed_commit_override=reviewed_commit_override,
        allow_pending_coverage=allow_pending_coverage,
        allow_pending_domains=allow_pending_domains,
        writer=atomic_write_text,
    )


def finalize_context(
    root: Path,
    doc_rel: str,
    metadata_rel: str,
    run_mode: str,
    if_changed: bool,
    before_hash: str | None,
    *,
    source_commit: str,
) -> dict:
    from validate_project_context import validate

    require_git_repository(root)
    require_expected_path("primary context document", doc_rel, DEFAULT_DOC)
    require_expected_path("metadata path", metadata_rel, DEFAULT_METADATA)
    require_regular_file_or_missing(root, metadata_rel, "metadata path")
    require_regular_file_or_missing(root, DEFAULT_HISTORY, "history path")
    pinned_source_commit = require_pinned_head(root, source_commit)
    plan_path = root / DEFAULT_TEMP_PLAN
    plan_bytes = snapshot_file_bytes(plan_path)
    if (plan_path.exists() or plan_path.is_symlink()) and plan_bytes is None:
        raise ValueError(
            f"temporary plan must be a regular file: {DEFAULT_TEMP_PLAN}"
        )
    plan_markdown = (
        plan_bytes.decode("utf-8") if plan_bytes is not None else None
    )
    preflight_plan = build_plan(root, doc_rel, metadata_rel)
    if preflight_plan.get("context_lineage_conflict"):
        raise ValueError(
            preflight_plan["context_lineage_conflict"]["message"]
        )
    local_context_resolutions = resolve_local_context_drift(
        preflight_plan, plan_markdown
    )

    current_docs = [
        doc
        for doc in discover_docs(root, doc_rel)
        if doc != DEFAULT_TEMP_PLAN
    ]
    sync_result, pending_index_writes = _prepare_context_index_sync(
        root, doc_rel, current_docs
    )
    record_local_context_resolutions = list(local_context_resolutions)
    reviewed_local_paths = {
        entry["path"] for entry in record_local_context_resolutions
    }
    for path in sorted(pending_index_writes):
        if path not in reviewed_local_paths:
            record_local_context_resolutions.append(
                {
                    "path": path,
                    "resolution": "reviewed",
                    "reason": "finalize generated the deterministic context index",
                }
            )
    docs_unchanged = docs_unchanged_for_recording(
        root,
        read_json(root / metadata_rel) or {},
        if_changed,
        before_hash,
        docs_content_hash(root, current_docs),
    )
    if not docs_unchanged:
        document_source_commit = read_source_commit_from_doc(root, doc_rel)
        if canonical_commit_oid(root, document_source_commit or "") != pinned_source_commit:
            raise ValueError(
                "changed project context must use the pinned source commit"
            )
    metadata_path = root / metadata_rel
    history_path = root / DEFAULT_HISTORY
    original_metadata = snapshot_file_bytes(metadata_path)
    original_history = snapshot_file_bytes(history_path)
    plan_deleted = False
    metadata_written = False
    history_written = False
    original_indexes: dict[str, bytes | None] = {}
    try:
        require_pinned_head(root, pinned_source_commit)
        original_indexes = _apply_context_writes(
            root, pending_index_writes, writer=atomic_write_text
        )
        current_plan = build_plan(root, doc_rel, metadata_rel)
        require_pinned_head(root, pinned_source_commit)
        resolutions = resolve_unmapped_changes(root, current_plan, plan_markdown)
        coverage_resolutions = resolve_coverage_candidates(
            root, current_plan, plan_markdown
        )
        domain_resolutions = resolve_domain_candidates(
            root, current_plan, plan_markdown
        )
        preview = record_metadata(
            root,
            doc_rel,
            metadata_rel,
            run_mode,
            if_changed,
            before_hash,
            write=False,
            unmapped_resolutions=resolutions,
            coverage_resolutions=coverage_resolutions,
            domain_resolutions=domain_resolutions,
            local_context_resolutions=record_local_context_resolutions,
            reviewed_commit_override=pinned_source_commit,
        )
        candidate = preview["candidate"]
        if not preview["skipped"] and not preview.get("review_only", False):
            previous_metadata = read_json(metadata_path) or {}
            changed_docs = sorted(
                set(current_plan.get("changed_context_pages", []))
                | set(current_plan.get("changed_context_indexes", []))
                | (
                    set(previous_metadata.get("pages", []))
                    - set(candidate.get("pages", []))
                )
                | (
                    set(previous_metadata.get("indexes", []))
                    - set(candidate.get("indexes", []))
                )
            )
            if not changed_docs:
                changed_docs = sorted(
                    set(candidate.get("pages", []))
                    | set(candidate.get("indexes", []))
                )
            history_markdown = render_history_update(
                original_history.decode("utf-8") if original_history is not None else None,
                updated_at=candidate["updated_at"],
                run_mode=run_mode,
                previous_reviewed_commit=(
                    previous_metadata.get("reviewed_commit")
                    or previous_metadata.get("source_commit")
                ),
                reviewed_commit=candidate["reviewed_commit"],
                changed_docs=changed_docs,
                source_change_paths=current_plan.get("source_change_paths", []),
            )
            candidate["history_hash"] = history_markdown_hash(history_markdown)
            atomic_write_text(history_path, history_markdown)
            history_written = True
        code, messages, warnings = validate(
            root,
            doc_rel,
            metadata_override=candidate,
            allow_temp_plan=True,
        )
        if code != 0:
            raise ValueError(
                "candidate metadata validation failed:\n" + "\n".join(messages)
            )
        require_pinned_head(root, pinned_source_commit)
        if plan_markdown is not None:
            delete_temp_plan(root, DEFAULT_TEMP_PLAN)
            plan_deleted = True
        if not preview["skipped"]:
            atomic_write_text(metadata_path, f"{safe_json_dumps(candidate)}\n")
            metadata_written = True
        final_code, final_messages, final_warnings = validate(root, doc_rel)
        if final_code != 0:
            raise ValueError(
                "final project-context validation failed:\n"
                + "\n".join(final_messages)
            )
        require_pinned_head(root, pinned_source_commit)
    except BaseException:
        if history_written:
            if original_history is None:
                history_path.unlink(missing_ok=True)
            else:
                atomic_write_bytes(history_path, original_history)
        if metadata_written:
            if original_metadata is None:
                metadata_path.unlink(missing_ok=True)
            else:
                atomic_write_bytes(metadata_path, original_metadata)
        if plan_deleted and plan_bytes is not None:
            atomic_write_bytes(plan_path, plan_bytes)
        if original_indexes:
            _restore_context_writes(root, original_indexes)
        raise

    return {
        "finalized": True,
        "metadata_written": metadata_written,
        "history_written": history_written,
        "review_only": bool(preview.get("review_only")),
        "sync": sync_result,
        "unmapped_resolutions": resolutions,
        "coverage_resolutions": coverage_resolutions,
        "domain_resolutions": domain_resolutions,
        "local_context_resolutions": record_local_context_resolutions,
        "document_counts": preview["document_counts"],
        "messages": final_messages,
        "warnings": final_warnings,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Plan or record Codex-native project context updates.")
    parser.add_argument(
        "command",
        choices=[
            "plan",
            "write-plan",
            "delete-plan",
            "migrate",
            "sync-index",
            "snapshot",
            "coverage-members",
            "domain-members",
            "record",
            "finalize",
        ],
        help=(
            "plan prints update impact; write-plan creates a temporary docs plan; "
            "delete-plan removes the temporary plan safely; migrate plans or applies "
            "schema v2 hierarchy migration; sync-index refreshes deterministic wiki "
            "indexes; snapshot prints the current docs content hash; coverage-members "
            "and domain-members expand one bounded candidate; record writes metadata "
            "directly; finalize validates and records atomically."
        ),
    )
    parser.add_argument("repo_root", nargs="?", default=".", help="Repository root.")
    parser.add_argument("--mode", choices=["init", "update"], default="update", help="Project context run mode stored in metadata.")
    parser.add_argument("--if-changed", action="store_true", help="Preserve the documentation source commit when docs are unchanged while recording newly reviewed commits.")
    parser.add_argument("--before-hash", help="Docs content hash captured before the run. With --if-changed, metadata is skipped when it still matches.")
    parser.add_argument("--source-commit", help="Canonical full HEAD pinned before snapshot and plan. Required by finalize.")
    parser.add_argument(
        "--candidate-id",
        help="Coverage or Spring domain candidate ID. Required by *-members commands.",
    )
    parser.add_argument("--apply", action="store_true", help="Apply the migration. Without this flag, migrate is read-only.")
    parser.add_argument("--json", action="store_true", help="Print JSON output.")
    args = parser.parse_args()

    root = Path(args.repo_root).resolve()
    if not root.exists() or not root.is_dir():
        print(f"repo root is not a directory: {root}", file=sys.stderr)
        return 2
    try:
        require_git_repository(root)
    except ValueError as error:
        print(str(error), file=sys.stderr)
        return 2
    write_commands = {
        "write-plan",
        "delete-plan",
        "sync-index",
        "record",
        "finalize",
    }
    writes_context = args.command in write_commands or (
        args.command == "migrate" and args.apply
    )
    if writes_context and shared_agent_files(root):
        print(
            "project context writes are disabled in a shared worktree; "
            "run the command in the canonical worktree linked from AGENTS.md",
            file=sys.stderr,
        )
        return 2
    if args.command == "coverage-members":
        if not args.source_commit or not args.candidate_id:
            print(
                "coverage-members requires --source-commit and --candidate-id",
                file=sys.stderr,
            )
            return 2
        try:
            details = coverage_candidate_details(
                root, args.source_commit, args.candidate_id
            )
        except ValueError as error:
            print(str(error), file=sys.stderr)
            return 1
        if args.json:
            print(safe_json_dumps(details))
        else:
            print(f"coverage candidate: {details['id']}")
            print(f"source commit: {details['source_commit']}")
            for path in details["member_paths"]:
                print(json.dumps(path, ensure_ascii=True))
        return 0
    if args.command == "domain-members":
        if not args.source_commit or not args.candidate_id:
            print(
                "domain-members requires --source-commit and --candidate-id",
                file=sys.stderr,
            )
            return 2
        try:
            details = domain_candidate_details(
                root, args.source_commit, args.candidate_id
            )
        except ValueError as error:
            print(str(error), file=sys.stderr)
            return 1
        if args.json:
            print(safe_json_dumps(details))
        else:
            print(f"Spring domain candidate: {details['id']}")
            print(f"source commit: {details['source_commit']}")
            for path in details["member_paths"]:
                print(json.dumps(path, ensure_ascii=True))
        return 0
    if args.command in {"plan", "write-plan"}:
        try:
            plan = build_plan(root, DEFAULT_DOC, DEFAULT_METADATA)
        except ValueError as error:
            print(str(error), file=sys.stderr)
            return 1
        if args.command == "write-plan":
            if (root / DEFAULT_TEMP_PLAN).is_symlink():
                print(f"temporary plan path must not be a symlink: {DEFAULT_TEMP_PLAN}", file=sys.stderr)
                return 1
            try:
                plan_path = write_temp_plan(root, DEFAULT_TEMP_PLAN, plan)
            except ValueError as error:
                print(str(error), file=sys.stderr)
                return 1
            if args.json:
                print(safe_json_dumps(
                    {
                        "plan_path": DEFAULT_TEMP_PLAN,
                        "recommended_action": plan.get("recommended_action"),
                        "required_actions": plan.get("required_actions", []),
                        "previous_commit": plan.get("previous_commit"),
                        "previous_updated_at": plan.get("previous_updated_at"),
                        "previous_commit_source": plan.get("previous_commit_source"),
                        "last_update_metadata": plan.get("last_update_metadata"),
                        "last_update_metadata_source": plan.get("last_update_metadata_source"),
                        "context_lineage_conflict": plan.get("context_lineage_conflict"),
                        "docs": plan.get("docs", []),
                        "pages": plan.get("pages", []),
                        "indexes": plan.get("indexes", []),
                        "migration_required": plan.get("migration_required", False),
                        "wiki_structure_errors": plan.get("wiki_structure_errors", []),
                        "missing_last_update_warning": plan.get("missing_last_update_warning"),
                        "soft_diff_budget_warning": plan.get("soft_diff_budget_warning"),
                        "soft_diff_budget_warnings": plan.get("soft_diff_budget_warnings", []),
                        "structure_review_required": plan.get("structure_review_required", False),
                        "structure_issues": plan.get("structure_issues", []),
                        "git_summary": plan.get("git_summary"),
                        "source_change_paths": plan.get("source_change_paths", []),
                        "coverage_version": plan.get("coverage_version"),
                        "coverage_candidates": plan.get("coverage_candidates", []),
                        "coverage_resolutions": plan.get("coverage_resolutions", []),
                        "coverage_review_required": plan.get(
                            "coverage_review_required", False
                        ),
                        "domain_inventory_version": plan.get(
                            "domain_inventory_version"
                        ),
                        "domain_candidates": plan.get("domain_candidates", []),
                        "domain_resolutions": plan.get("domain_resolutions", []),
                        "retired_domain_candidates": plan.get(
                            "retired_domain_candidates", []
                        ),
                        "domain_review_required": plan.get(
                            "domain_review_required", False
                        ),
                        "domain_metadata_invalid": plan.get(
                            "domain_metadata_invalid", False
                        ),
                        "local_only_context_drift": plan.get(
                            "local_only_context_drift", []
                        ),
                        "ignored_worktree_source_paths": plan.get(
                            "ignored_worktree_source_paths", []
                        ),
                        "affected_docs": plan.get("affected_docs", {}),
                        "changed_context_pages": plan.get("changed_context_pages", []),
                        "changed_context_indexes": plan.get(
                            "changed_context_indexes", []
                        ),
                        "related_review_candidates": plan.get("related_review_candidates", {}),
                        "unmapped_changes": plan.get("unmapped_changes", []),
                        "generated_context_doc_changes": plan.get("generated_context_doc_changes", []),
                        "renamed_paths": plan.get("renamed_paths", []),
                    }
                ))
            else:
                print(f"draft plan written: {plan_path.relative_to(root).as_posix()}")
                print(f"recommended_action: {plan.get('recommended_action')}")
            return 0
        if args.json:
            print(safe_json_dumps(plan))
        else:
            print(format_plan(plan))
        return 0

    if args.command == "delete-plan":
        try:
            message, deleted = delete_temp_plan(root, DEFAULT_TEMP_PLAN)
        except ValueError as error:
            print(str(error), file=sys.stderr)
            return 1
        if args.json:
            print(safe_json_dumps({"plan_path": DEFAULT_TEMP_PLAN, "deleted": deleted}))
        else:
            print(message)
        return 0

    if args.command == "migrate":
        try:
            result = (
                apply_wiki_migration(root, DEFAULT_DOC, args.mode)
                if args.apply
                else build_wiki_migration(root, DEFAULT_DOC)
            )
        except (OSError, ValueError) as error:
            print(str(error), file=sys.stderr)
            return 1
        if args.json:
            print(safe_json_dumps(result))
        elif args.apply:
            print(f"wiki migration applied: schema {SCHEMA_VERSION}")
            print(f"moved pages: {len(result.get('moves', {}))}")
            print(f"created indexes: {len(result.get('created_indexes', []))}")
            if result.get("coverage_pending"):
                print(
                    "coverage review pending: run write-plan, resolve every "
                    "repository coverage candidate, then finalize"
                )
            if result.get("domain_pending"):
                print(
                    "Spring domain review pending: run write-plan, resolve every "
                    "Spring domain candidate, then finalize"
                )
        else:
            print(f"wiki migration plan: schema {result.get('from_schema_version')} -> {SCHEMA_VERSION}")
            print(f"moved pages: {len(result.get('moves', {}))}")
            print(f"created indexes: {len(result.get('created_indexes', []))}")
            print("read-only; pass --apply to write")
        return 0

    if args.command == "sync-index":
        try:
            result = sync_context_index(root, DEFAULT_DOC)
        except ValueError as error:
            print(str(error), file=sys.stderr)
            return 1
        if args.json:
            print(safe_json_dumps(result))
        elif result.get("skipped"):
            print(f"context index unchanged: {result.get('reason')}")
        else:
            state = "updated" if result.get("changed") else "current"
            print(f"context indexes {state}: {DEFAULT_DOC}")
            print(f"area indexes: {result.get('indexes')}")
        return 0

    if args.command == "snapshot":
        try:
            docs = discover_docs(root, DEFAULT_DOC)
            content_hash = docs_content_hash(root, docs)
        except ValueError as error:
            print(str(error), file=sys.stderr)
            return 1
        if args.json:
            print(safe_json_dumps({"content_hash": content_hash, "docs": docs}))
        else:
            print(content_hash)
        return 0

    if args.command == "finalize":
        if not args.source_commit:
            print("--source-commit is required for finalize", file=sys.stderr)
            return 2
        try:
            result = finalize_context(
                root,
                DEFAULT_DOC,
                DEFAULT_METADATA,
                args.mode,
                args.if_changed,
                args.before_hash,
                source_commit=args.source_commit,
            )
        except (OSError, ValueError) as error:
            print(str(error), file=sys.stderr)
            return 1
        if args.json:
            print(safe_json_dumps(result))
        else:
            state = "written" if result["metadata_written"] else "unchanged"
            print(f"project context finalized: metadata {state}")
            history_state = "written" if result["history_written"] else "unchanged"
            print(f"history: {history_state}")
            counts = result["document_counts"]
            print(format_wiki_document_counts(counts))
            print(f"warnings: {len(result['warnings'])}")
        return 0

    plan_path = root / DEFAULT_TEMP_PLAN
    if plan_path.exists() or plan_path.is_symlink():
        print(f"temporary plan must be deleted before recording metadata: {DEFAULT_TEMP_PLAN}", file=sys.stderr)
        return 1
    doc_path = root / DEFAULT_DOC
    metadata_path = root / DEFAULT_METADATA
    if doc_path.is_symlink() or not doc_path.is_file():
        print(f"primary context document must be a regular file before recording metadata: {DEFAULT_DOC}", file=sys.stderr)
        return 1
    if metadata_path.is_symlink():
        print(f"metadata path must not be a symlink: {DEFAULT_METADATA}", file=sys.stderr)
        return 1

    try:
        metadata = record_metadata(
            root,
            DEFAULT_DOC,
            DEFAULT_METADATA,
            args.mode,
            args.if_changed,
            args.before_hash,
        )
    except ValueError as error:
        print(str(error), file=sys.stderr)
        return 1
    if args.json:
        print(safe_json_dumps(metadata))
    elif metadata.get("skipped"):
        print(f"metadata unchanged: {DEFAULT_METADATA}")
        print(f"reason: {metadata.get('reason')}")
    elif metadata.get("review_only"):
        print(f"documentation unchanged; review baseline written: {DEFAULT_METADATA}")
        print(f"source_commit: {metadata.get('source_commit_short') or metadata.get('source_commit')}")
        print(f"reviewed_commit: {metadata.get('reviewed_commit')}")
    else:
        print(f"metadata written: {DEFAULT_METADATA}")
        print(f"source_commit: {metadata.get('source_commit_short') or metadata.get('source_commit')}")
        counts = wiki_document_counts(
            DEFAULT_DOC,
            metadata.get("pages", []),
            metadata.get("indexes", []),
        )
        print(format_wiki_document_counts(counts))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
