from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from project_context_contract import (
    COVERAGE_VERSION,
    DOMAIN_INVENTORY_VERSION,
    DOMAIN_PLAN_RESOLUTIONS,
    GENERATOR,
    GENERATOR_VERSION,
    SCHEMA_VERSION,
)
from project_context_coverage import (
    coverage_candidates_at_commit,
    public_coverage_candidates,
)
from project_context_domain import (
    public_domain_candidates,
    spring_domain_candidates_at_commit,
    summarize_domain_candidates,
)
from project_context_evidence import (
    collect_evidence_sources,
    collect_evidence_sources_by_page,
)
from project_context_graph import (
    collect_semantic_relationships,
    page_content_hashes,
)
from project_context_index import wiki_inventory
from project_context_metadata import (
    _backlog_source_paths,
    _metadata_coverage_resolutions,
    _metadata_domain_resolutions,
    _resolve_coverage_entries,
    _resolve_domain_entries,
    coverage_resolutions_for_plan,
    domain_resolutions_for_plan,
    metadata_coverage_is_in_history,
)
from project_context_profile import detect_project_profile
from project_context_repository import (
    COVERAGE_END_MARKER,
    COVERAGE_START_MARKER,
    DOMAIN_END_MARKER,
    DOMAIN_START_MARKER,
    DEFAULT_TEMP_PLAN,
    LEGACY_PLAN_SENTINELS,
    LOCAL_CONTEXT_END_MARKER,
    LOCAL_CONTEXT_START_MARKER,
    PLAN_SENTINEL,
    UNMAPPED_END_MARKER,
    UNMAPPED_START_MARKER,
    build_git_summary,
    collect_doc_sources,
    collect_git_changes,
    context_lineage_conflict,
    discover_docs,
    docs_content_hash,
    git_head,
    ignored_worktree_source_paths,
    is_agent_reference_only_committed_change,
    is_generated_doc_path,
    is_generated_metadata_path,
    load_last_update_metadata,
    load_previous_context,
    local_context_drift_paths,
    map_affected_docs,
    markdown_scalar,
    parse_status_z,
    path_affects_source,
    read_json,
    read_text,
    require_pinned_head,
    run_git,
    safe_json_dumps,
    soft_diff_budget_warnings,
)
from project_context_safety import (
    atomic_write_text,
    require_expected_path,
    require_git_repository,
    run_git_bytes,
    symlink_parent,
)
from project_context_structure import (
    assess_primary_structure as document_structure_issues,
)
from project_context_wiki import context_index_needs_sync


def build_plan(root: Path, doc_rel: str, metadata_rel: str) -> dict:
    require_git_repository(root)
    full_head, short_head = git_head(root)
    if not full_head:
        raise ValueError("cannot resolve current HEAD for project-context planning")
    project_profile = detect_project_profile(root, full_head)
    git_status = run_git(root, ["status", "--short", "--untracked-files=all"])
    status_changes = parse_status_z(
        run_git_bytes(root, ["status", "--porcelain=v1", "-z", "--untracked-files=all"])
    )
    last_update_metadata, last_update_metadata_source = load_last_update_metadata(root, metadata_rel)
    metadata_path = root / metadata_rel
    persisted_metadata = read_json(metadata_path)
    lineage_conflict = context_lineage_conflict(root, doc_rel, metadata_rel)
    previous_commit, previous_updated_at, previous_source = load_previous_context(root, doc_rel, metadata_rel)
    if lineage_conflict:
        previous_commit = None
        previous_updated_at = None
        previous_source = "foreign-history"
    docs = discover_docs(root, doc_rel)
    inventory = wiki_inventory(docs, doc_rel)
    pages = list(inventory["pages"])
    concepts = list(inventory["concepts"])
    indexes = list(inventory["indexes"])
    drift_pages = sorted(set(pages) | set(inventory["flat_pages"]))
    source_map = collect_doc_sources(root, pages)
    doc_hashes = page_content_hashes(root, pages)
    drift_doc_hashes = page_content_hashes(root, drift_pages)
    index_hashes = page_content_hashes(root, indexes)
    current_content_hash = docs_content_hash(root, docs)
    coverage_candidates_full = coverage_candidates_at_commit(root, full_head)
    coverage_candidates = public_coverage_candidates(coverage_candidates_full)
    persisted_coverage_metadata = (
        persisted_metadata
        if metadata_coverage_is_in_history(root, persisted_metadata, full_head)
        else None
    )
    coverage_resolutions = coverage_resolutions_for_plan(
        root,
        coverage_candidates_full,
        pages,
        persisted_coverage_metadata,
    )
    persisted_coverage = _metadata_coverage_resolutions(
        persisted_coverage_metadata
    )
    coverage_review_required = (
        not persisted_coverage_metadata
        or persisted_coverage_metadata.get("coverage_version") != COVERAGE_VERSION
        or {
            entry["id"]: entry["fingerprint"]
            for entry in persisted_coverage
        }
        != {
            candidate["id"]: candidate["fingerprint"]
            for candidate in coverage_candidates_full
        }
        or any(entry["resolution"] == "pending" for entry in coverage_resolutions)
    )
    if not coverage_review_required:
        try:
            _resolve_coverage_entries(
                coverage_candidates_full,
                persisted_coverage,
                collect_evidence_sources(root, pages),
                _backlog_source_paths(root),
            )
        except ValueError:
            coverage_review_required = True
    domain_candidates_full = spring_domain_candidates_at_commit(
        root, full_head, project_profile
    )
    domain_candidates = summarize_domain_candidates(domain_candidates_full)
    domain_resolutions = domain_resolutions_for_plan(
        root,
        domain_candidates_full,
        concepts,
        persisted_coverage_metadata,
    )
    persisted_domains = _metadata_domain_resolutions(
        persisted_coverage_metadata
    )
    raw_domain_resolutions = (
        persisted_coverage_metadata.get("domain_resolutions")
        if isinstance(persisted_coverage_metadata, dict)
        else None
    )
    domain_fields_declared = bool(
        persisted_coverage_metadata
        and (
            "domain_inventory_version" in persisted_coverage_metadata
            or "domain_resolutions" in persisted_coverage_metadata
        )
    )
    domain_metadata_invalid = domain_fields_declared and (
        not isinstance(raw_domain_resolutions, list)
        or len(persisted_domains) != len(raw_domain_resolutions)
    )
    current_domain_ids = {
        candidate["id"] for candidate in domain_candidates_full
    }
    retired_domain_candidates = (
        [
            {
                "id": entry["id"],
                "fingerprint": entry["fingerprint"],
            }
            for entry in persisted_domains
            if entry["id"] not in current_domain_ids
        ]
        if persisted_coverage_metadata
        and persisted_coverage_metadata.get("domain_inventory_version")
        == DOMAIN_INVENTORY_VERSION
        else []
    )
    domain_resolutions.extend(
        {
            "id": entry["id"],
            "fingerprint": entry["fingerprint"],
            "resolution": "pending",
            "concept_path": "",
            "reason": "",
        }
        for entry in retired_domain_candidates
    )
    domain_resolutions.sort(key=lambda entry: entry["id"])
    domain_inventory_applicable = bool(
        (project_profile and project_profile.get("id") == "spring")
        or (
            persisted_coverage_metadata and domain_fields_declared
        )
    )
    domain_review_required = domain_inventory_applicable and (
        not persisted_coverage_metadata
        or persisted_coverage_metadata.get("domain_inventory_version")
        != DOMAIN_INVENTORY_VERSION
        or domain_metadata_invalid
        or {
            entry["id"]: entry["fingerprint"]
            for entry in persisted_domains
        }
        != {
            candidate["id"]: candidate["fingerprint"]
            for candidate in domain_candidates_full
        }
        or any(entry["resolution"] == "pending" for entry in domain_resolutions)
    )
    if not domain_review_required and domain_inventory_applicable:
        try:
            _resolve_domain_entries(
                domain_candidates_full,
                persisted_domains,
                collect_evidence_sources_by_page(root, concepts),
                _backlog_source_paths(root),
            )
        except ValueError:
            domain_review_required = True
    local_only_context_drift = local_context_drift_paths(
        root,
        docs,
        drift_pages,
        indexes,
        drift_doc_hashes,
        index_hashes,
        persisted_metadata,
        doc_rel,
    )
    previous_doc_hashes = (
        persisted_metadata.get("doc_hashes")
        if isinstance(persisted_metadata, dict)
        and isinstance(persisted_metadata.get("doc_hashes"), dict)
        else None
    )
    changed_context_pages = (
        sorted(
            page
            for page, content_hash in drift_doc_hashes.items()
            if previous_doc_hashes.get(page) != content_hash
        )
        if previous_doc_hashes is not None
        else []
    )
    previous_index_hashes = (
        persisted_metadata.get("index_hashes")
        if isinstance(persisted_metadata, dict)
        and isinstance(persisted_metadata.get("index_hashes"), dict)
        else None
    )
    changed_context_indexes = (
        sorted(
            index
            for index, content_hash in index_hashes.items()
            if previous_index_hashes.get(index) != content_hash
        )
        if previous_index_hashes is not None
        else []
    )
    migration_required = bool(inventory["flat_pages"]) or bool(
        persisted_metadata
        and persisted_metadata.get("schema_version") != SCHEMA_VERSION
    )
    metadata_document_state_stale = not persisted_metadata or any(
        persisted_metadata.get(field) != expected
        for field, expected in {
            "schema_version": SCHEMA_VERSION,
            "primary_doc": doc_rel,
            "pages": pages,
            "indexes": indexes,
            "doc_sources": source_map,
            "doc_hashes": doc_hashes,
            "index_hashes": index_hashes,
            "content_hash": current_content_hash,
        }.items()
    )
    context_index_stale = context_index_needs_sync(root, doc_rel, docs)
    structure_issues = document_structure_issues(root, doc_rel, docs)
    has_previous_context = (
        not lineage_conflict
        and (previous_commit is not None or previous_updated_at is not None)
    )
    missing_last_update_warning = None
    if (root / doc_rel).exists() and not has_previous_context and not lineage_conflict:
        missing_last_update_warning = "No previous project-context update baseline was found; review recent git history before editing."
    commit_label, commit_output, since_label, since_changes, dirty_label, dirty_changes = collect_git_changes(
        root,
        previous_commit,
        previous_updated_at,
    )
    changed_paths = []
    since_rows_for_impact = since_changes if has_previous_context else []
    impact_rows = [*since_rows_for_impact]
    for row in impact_rows:
        old_path = row.get("old_path")
        if isinstance(old_path, str) and old_path not in changed_paths:
            changed_paths.append(old_path)
        path = row.get("path")
        if isinstance(path, str) and path not in changed_paths:
            changed_paths.append(path)
    renamed_paths = []
    for row in impact_rows:
        old_path = row.get("old_path")
        path = row.get("path")
        if isinstance(old_path, str) and isinstance(path, str):
            rename = {"old_path": old_path, "path": path}
            if rename not in renamed_paths:
                renamed_paths.append(rename)
    generated_doc_changes = [path for path in changed_paths if is_generated_doc_path(path)]
    current_change_paths = []
    for row in [*dirty_changes, *status_changes]:
        for key in ("old_path", "path"):
            path = row.get(key)
            if isinstance(path, str) and path not in current_change_paths:
                current_change_paths.append(path)
    generated_context_doc_changes = [
        path
        for path in current_change_paths
        if is_generated_doc_path(path) and not is_generated_metadata_path(path)
    ]
    if metadata_document_state_stale:
        for path in generated_doc_changes:
            if (
                not is_generated_metadata_path(path)
                and path not in generated_context_doc_changes
            ):
                generated_context_doc_changes.append(path)
        if not generated_context_doc_changes:
            generated_context_doc_changes.append(metadata_rel)
    if context_index_stale and doc_rel not in generated_context_doc_changes:
        generated_context_doc_changes.append(doc_rel)
    source_change_paths = [
        path
        for path in changed_paths
        if not is_generated_doc_path(path)
        and not is_agent_reference_only_committed_change(
            root, path, previous_commit, full_head
        )
    ]
    current_ignored_worktree_source_paths = ignored_worktree_source_paths(
        root, [*dirty_changes, *status_changes]
    )
    affected_docs, unmapped_changes = map_affected_docs(
        pages,
        source_map,
        source_change_paths,
        doc_rel,
    )
    semantic_relationships = collect_semantic_relationships(root, concepts)
    review_seed_pages = sorted(
        (set(affected_docs) | set(changed_context_pages)) & set(concepts)
    )
    related_review_candidates = {
        page: [
            neighbor
            for neighbor in semantic_relationships["neighbors"].get(page, [])
            if neighbor not in review_seed_pages
        ]
        for page in review_seed_pages
    }
    related_review_candidates = {
        page: neighbors
        for page, neighbors in related_review_candidates.items()
        if neighbors
    }
    budget_warnings = soft_diff_budget_warnings(source_change_paths, affected_docs, doc_rel)
    if lineage_conflict:
        recommended_action = "reinitialize-diverged-context"
    elif not (root / doc_rel).exists():
        recommended_action = "create-docs"
    elif migration_required:
        recommended_action = "migrate-wiki-schema"
    elif affected_docs:
        recommended_action = "update-affected-docs"
    elif source_change_paths:
        recommended_action = "review-unmapped-changes"
    elif local_only_context_drift:
        recommended_action = "review-local-only-context-drift"
    elif domain_review_required:
        recommended_action = "review-domain-completeness"
    elif coverage_review_required:
        recommended_action = "review-repository-coverage"
    elif generated_context_doc_changes:
        recommended_action = "review-generated-doc-changes"
    elif structure_issues:
        recommended_action = "review-document-structure"
    elif not has_previous_context and since_changes:
        recommended_action = "review-recent-history"
    else:
        recommended_action = "no-op"
    required_actions = [recommended_action]
    if coverage_review_required and "review-repository-coverage" not in required_actions:
        required_actions.append("review-repository-coverage")
    if domain_review_required and "review-domain-completeness" not in required_actions:
        required_actions.append("review-domain-completeness")
    if (
        local_only_context_drift
        and "review-local-only-context-drift" not in required_actions
    ):
        required_actions.append("review-local-only-context-drift")
    if (
        (root / doc_rel).exists()
        and not has_previous_context
        and not lineage_conflict
        and since_changes
        and "review-recent-history" not in required_actions
    ):
        required_actions.append("review-recent-history")
    if structure_issues and recommended_action != "review-document-structure":
        required_actions.append("review-document-structure")
    plan = {
        "generator": GENERATOR,
        "generator_version": GENERATOR_VERSION,
        "current_head": full_head,
        "current_head_short": short_head,
        "git_status_label": "git status --short --untracked-files=all",
        "git_status": git_status,
        "status_changes": status_changes,
        "git_head_label": "git rev-parse HEAD",
        "previous_commit": previous_commit,
        "previous_updated_at": previous_updated_at,
        "last_update_metadata": last_update_metadata,
        "last_update_metadata_source": last_update_metadata_source,
        "context_lineage_conflict": lineage_conflict,
        "has_previous_context": has_previous_context,
        "metadata_present": metadata_path.exists(),
        "missing_last_update_warning": missing_last_update_warning,
        "previous_commit_source": previous_source,
        "metadata_path": metadata_rel,
        "primary_doc": doc_rel,
        "docs": docs,
        "pages": pages,
        "indexes": indexes,
        "wiki_structure_errors": inventory["errors"],
        "migration_required": migration_required,
        "doc_sources": source_map,
        "doc_hashes": doc_hashes,
        "index_hashes": index_hashes,
        "coverage_version": COVERAGE_VERSION,
        "coverage_candidates": coverage_candidates,
        "coverage_resolutions": coverage_resolutions,
        "coverage_review_required": coverage_review_required,
        "domain_inventory_version": DOMAIN_INVENTORY_VERSION,
        "domain_candidates": domain_candidates,
        "domain_resolutions": domain_resolutions,
        "retired_domain_candidates": retired_domain_candidates,
        "domain_metadata_invalid": domain_metadata_invalid,
        "domain_review_required": domain_review_required,
        "local_only_context_drift": local_only_context_drift,
        "changed_context_pages": changed_context_pages,
        "changed_context_indexes": changed_context_indexes,
        "semantic_relationships": semantic_relationships,
        "related_review_candidates": related_review_candidates,
        "commit_evidence_label": commit_label,
        "commit_evidence": commit_output,
        "since_changes_label": since_label,
        "since_changes": since_changes,
        "dirty_changes_label": dirty_label,
        "dirty_changes": dirty_changes,
        "renamed_paths": renamed_paths,
        "source_change_paths": source_change_paths,
        "ignored_worktree_source_paths": current_ignored_worktree_source_paths,
        "generated_doc_changes": generated_doc_changes,
        "generated_context_doc_changes": generated_context_doc_changes,
        "metadata_document_state_stale": metadata_document_state_stale,
        "context_index_stale": context_index_stale,
        "structure_review_required": bool(structure_issues),
        "structure_issues": structure_issues,
        "affected_docs": affected_docs,
        "unmapped_changes": unmapped_changes,
        "soft_diff_budget_warning": "; ".join(budget_warnings) if budget_warnings else None,
        "soft_diff_budget_warnings": budget_warnings,
        "recommended_action": recommended_action,
        "required_actions": required_actions,
    }
    if project_profile:
        plan["project_profile"] = project_profile
    plan["git_summary"] = build_git_summary(plan)
    return plan


def format_changes(rows: list[dict]) -> list[str]:
    if not rows:
        return ["  (none)"]
    lines = []
    for row in rows:
        status = row.get("status", "?")
        path = row.get("path", "")
        old_path = row.get("old_path")
        if old_path:
            lines.append(
                f"  {status} {markdown_scalar(old_path)} -> {markdown_scalar(path)}"
            )
        else:
            lines.append(f"  {status} {markdown_scalar(path)}")
    return lines


def format_block(output: str | None) -> list[str]:
    if not output:
        return ["  (none)"]
    return [f"  {line}" if line else "" for line in output.splitlines()]


def format_json_block(value: dict | None) -> list[str]:
    if value is None:
        return ["  (none)"]
    return [f"  {line}" for line in safe_json_dumps(value).splitlines()]


def format_structure_issues(issues: list[dict]) -> list[str]:
    if not issues:
        return ["- (none)"]
    return [
        f"- [{markdown_scalar(issue.get('code', 'unknown'))}] "
        f"{markdown_scalar(issue.get('path', '(unknown)'))}: "
        f"{markdown_scalar(issue.get('message', '(no message)'))}"
        for issue in issues
    ]


def render_unmapped_resolution_block(paths: list[str]) -> list[str]:
    entries = [
        {"path": path, "resolution": "pending", "reason": ""}
        for path in paths
    ]
    return [
        UNMAPPED_START_MARKER,
        "```json",
        *safe_json_dumps(entries).splitlines(),
        "```",
        UNMAPPED_END_MARKER,
    ]


def render_coverage_resolution_block(entries: list[dict]) -> list[str]:
    return [
        COVERAGE_START_MARKER,
        "```json",
        *safe_json_dumps(entries).splitlines(),
        "```",
        COVERAGE_END_MARKER,
    ]


def render_domain_resolution_block(entries: list[dict]) -> list[str]:
    compact_entries = [
        json.dumps(
            entry,
            ensure_ascii=True,
            sort_keys=True,
            separators=(",", ":"),
        )
        for entry in entries
    ]
    payload = [
        "[",
        *(
            f"{entry}{',' if index + 1 < len(compact_entries) else ''}"
            for index, entry in enumerate(compact_entries)
        ),
        "]",
    ]
    return [
        DOMAIN_START_MARKER,
        "```json",
        *payload,
        "```",
        DOMAIN_END_MARKER,
    ]


def render_local_context_resolution_block(paths: list[str]) -> list[str]:
    entries = [
        {"path": path, "resolution": "pending", "reason": ""}
        for path in paths
    ]
    return [
        LOCAL_CONTEXT_START_MARKER,
        "```json",
        *safe_json_dumps(entries).splitlines(),
        "```",
        LOCAL_CONTEXT_END_MARKER,
    ]


def _local_context_baseline_fingerprint(
    metadata_present: bool, paths: list[str] | set[str]
) -> str:
    payload = "\0".join(
        ["metadata", "1" if metadata_present else "0", *sorted(set(paths))]
    ).encode("utf-8", errors="surrogateescape")
    return hashlib.sha256(payload).hexdigest()


def _plan_local_context_baseline(markdown: str) -> tuple[bool, str]:
    metadata_matches = re.findall(
        r"(?m)^- metadata_present: (true|false)\s*$", markdown
    )
    fingerprint_matches = re.findall(
        r"(?m)^- local_context_baseline_fingerprint: ([0-9a-f]{64})\s*$",
        markdown,
    )
    if len(metadata_matches) != 1 or len(fingerprint_matches) != 1:
        raise ValueError(
            "temporary plan local context baseline is missing or ambiguous; "
            "rerun write-plan"
        )
    return metadata_matches[0] == "true", fingerprint_matches[0]


def _parse_json_resolution_block(
    markdown: str,
    start_marker: str,
    end_marker: str,
    label: str,
) -> list[dict]:
    start_matches = list(
        re.finditer(rf"(?m)^{re.escape(start_marker)}\s*$", markdown)
    )
    end_matches = list(
        re.finditer(rf"(?m)^{re.escape(end_marker)}\s*$", markdown)
    )
    if len(start_matches) != 1 or len(end_matches) != 1:
        raise ValueError(f"temporary plan must have one {label} resolution block")
    start = start_matches[0].end()
    end = end_matches[0].start()
    if start > end:
        raise ValueError(f"temporary plan {label} resolution markers are out of order")
    block = markdown[start:end].strip()
    if not block.startswith("```json\n") or not block.endswith("\n```"):
        raise ValueError(
            f"temporary plan {label} resolution block must be fenced JSON"
        )
    try:
        value = json.loads(block[len("```json\n") : -len("\n```")])
    except json.JSONDecodeError as error:
        raise ValueError(
            f"temporary plan {label} resolutions are invalid JSON: {error.msg}"
        ) from error
    if not isinstance(value, list):
        raise ValueError(f"temporary plan {label} resolutions must be a list")
    return value


def parse_coverage_resolutions(markdown: str) -> list[dict[str, str]]:
    value = _parse_json_resolution_block(
        markdown,
        COVERAGE_START_MARKER,
        COVERAGE_END_MARKER,
        "coverage",
    )
    resolutions: list[dict[str, str]] = []
    seen_ids: set[str] = set()
    for entry in value:
        if not isinstance(entry, dict):
            raise ValueError("each coverage resolution must be an object")
        candidate_id = entry.get("id")
        fingerprint = entry.get("fingerprint")
        resolution = entry.get("resolution")
        reason = entry.get("reason")
        if not all(
            isinstance(item, str)
            for item in (candidate_id, fingerprint, resolution, reason)
        ):
            raise ValueError(
                "coverage resolution id, fingerprint, resolution, and reason must be strings"
            )
        if not re.fullmatch(r"[0-9a-f]{64}", fingerprint):
            raise ValueError(
                f"coverage resolution fingerprint is invalid: {candidate_id}"
            )
        if not candidate_id or candidate_id in seen_ids:
            raise ValueError("coverage resolution ids must be non-empty and unique")
        if resolution not in {"pending", "documented", "backlog", "ignored"}:
            raise ValueError(
                f"invalid coverage resolution for {candidate_id}: {resolution}"
            )
        seen_ids.add(candidate_id)
        resolutions.append(
            {
                "id": candidate_id,
                "fingerprint": fingerprint,
                "resolution": resolution,
                "reason": reason.strip(),
            }
        )
    return resolutions


def parse_domain_resolutions(markdown: str) -> list[dict[str, str]]:
    value = _parse_json_resolution_block(
        markdown,
        DOMAIN_START_MARKER,
        DOMAIN_END_MARKER,
        "Spring domain",
    )
    resolutions: list[dict[str, str]] = []
    seen_ids: set[str] = set()
    for entry in value:
        if not isinstance(entry, dict):
            raise ValueError("each Spring domain resolution must be an object")
        candidate_id = entry.get("id")
        fingerprint = entry.get("fingerprint")
        resolution = entry.get("resolution")
        concept_path = entry.get("concept_path")
        reason = entry.get("reason")
        if not all(
            isinstance(item, str)
            for item in (
                candidate_id,
                fingerprint,
                resolution,
                concept_path,
                reason,
            )
        ):
            raise ValueError(
                "Spring domain resolution fields must be strings"
            )
        if not re.fullmatch(r"[0-9a-f]{64}", fingerprint):
            raise ValueError(
                f"Spring domain resolution fingerprint is invalid: {candidate_id}"
            )
        if not candidate_id or candidate_id in seen_ids:
            raise ValueError(
                "Spring domain resolution ids must be non-empty and unique"
            )
        if resolution not in DOMAIN_PLAN_RESOLUTIONS:
            raise ValueError(
                f"invalid Spring domain resolution for {candidate_id}: {resolution}"
            )
        seen_ids.add(candidate_id)
        resolutions.append(
            {
                "id": candidate_id,
                "fingerprint": fingerprint,
                "resolution": resolution,
                "concept_path": concept_path.strip(),
                "reason": reason.strip(),
            }
        )
    return resolutions


def parse_local_context_resolutions(markdown: str) -> list[dict[str, str]]:
    value = _parse_json_resolution_block(
        markdown,
        LOCAL_CONTEXT_START_MARKER,
        LOCAL_CONTEXT_END_MARKER,
        "local context",
    )
    resolutions: list[dict[str, str]] = []
    seen_paths: set[str] = set()
    for entry in value:
        if not isinstance(entry, dict):
            raise ValueError("each local context resolution must be an object")
        path = entry.get("path")
        resolution = entry.get("resolution")
        reason = entry.get("reason")
        if not all(isinstance(item, str) for item in (path, resolution, reason)):
            raise ValueError(
                "local context resolution path, resolution, and reason must be strings"
            )
        if not path or path in seen_paths:
            raise ValueError(
                "local context resolution paths must be non-empty and unique"
            )
        if resolution not in {"pending", "reviewed", "removed"}:
            raise ValueError(
                f"invalid local context resolution for {path}: {resolution}"
            )
        seen_paths.add(path)
        resolutions.append(
            {"path": path, "resolution": resolution, "reason": reason.strip()}
        )
    return resolutions


def parse_unmapped_resolutions(markdown: str) -> list[dict[str, str]]:
    value = _parse_json_resolution_block(
        markdown,
        UNMAPPED_START_MARKER,
        UNMAPPED_END_MARKER,
        "unmapped",
    )

    resolutions: list[dict[str, str]] = []
    seen_paths: set[str] = set()
    for entry in value:
        if not isinstance(entry, dict):
            raise ValueError("each unmapped resolution must be an object")
        path = entry.get("path")
        resolution = entry.get("resolution")
        reason = entry.get("reason")
        if not all(isinstance(item, str) for item in (path, resolution, reason)):
            raise ValueError("unmapped resolution path, resolution, and reason must be strings")
        if not path or path in seen_paths:
            raise ValueError("unmapped resolution paths must be non-empty and unique")
        if resolution not in {"pending", "documented", "backlog", "ignored"}:
            raise ValueError(f"invalid unmapped resolution for {path}: {resolution}")
        seen_paths.add(path)
        resolutions.append(
            {"path": path, "resolution": resolution, "reason": reason.strip()}
        )
    return resolutions


def resolve_coverage_candidates(
    root: Path,
    current_plan: dict,
    plan_markdown: str | None,
) -> list[dict[str, str]]:
    commit = current_plan.get("current_head")
    if not isinstance(commit, str) or not commit:
        raise ValueError("coverage review requires a pinned current HEAD")
    if current_plan.get("coverage_review_required") and plan_markdown is None:
        raise ValueError(
            "repository coverage review requires the temporary plan"
        )
    candidates = coverage_candidates_at_commit(root, commit)
    entries = (
        parse_coverage_resolutions(plan_markdown)
        if plan_markdown is not None
        else current_plan.get("coverage_resolutions", [])
    )
    if not isinstance(entries, list):
        entries = []
    return _resolve_coverage_entries(
        candidates,
        entries,
        collect_evidence_sources(root, current_plan.get("pages", [])),
        _backlog_source_paths(root),
    )


def resolve_domain_candidates(
    root: Path,
    current_plan: dict,
    plan_markdown: str | None,
) -> list[dict[str, str]]:
    commit = current_plan.get("current_head")
    if not isinstance(commit, str) or not commit:
        raise ValueError("Spring domain review requires a pinned current HEAD")
    if current_plan.get("domain_review_required") and plan_markdown is None:
        raise ValueError(
            "Spring domain completeness review requires the temporary plan"
        )
    candidates = spring_domain_candidates_at_commit(
        root, commit, current_plan.get("project_profile")
    )
    entries = (
        parse_domain_resolutions(plan_markdown)
        if plan_markdown is not None
        else current_plan.get("domain_resolutions", [])
    )
    if not isinstance(entries, list):
        entries = []
    retired = current_plan.get("retired_domain_candidates", [])
    if not isinstance(retired, list):
        retired = []
    retired_fingerprints = {
        entry.get("id"): entry.get("fingerprint")
        for entry in retired
        if isinstance(entry, dict)
    }
    entries_by_id = {
        entry.get("id"): entry for entry in entries if isinstance(entry, dict)
    }
    for candidate_id, fingerprint in retired_fingerprints.items():
        entry = entries_by_id.get(candidate_id)
        if (
            not isinstance(candidate_id, str)
            or not candidate_id
            or entry is None
            or entry.get("fingerprint") != fingerprint
            or entry.get("resolution") != "ignored"
            or entry.get("concept_path", "").strip()
            or not entry.get("reason", "").strip()
        ):
            raise ValueError(
                "retired Spring domain candidate must be explicitly ignored with "
                f"a reason: {candidate_id}"
            )
    current_ids = {candidate["id"] for candidate in candidates}
    current_entries = [
        entry for entry in entries if entry.get("id") in current_ids
    ]
    extra = sorted(
        set(entries_by_id) - current_ids - set(retired_fingerprints)
    )
    if extra:
        raise ValueError(
            "domain resolutions contain unknown candidates: " + ", ".join(extra)
        )
    concepts = [
        page
        for page in current_plan.get("pages", [])
        if page != current_plan.get("primary_doc")
    ]
    return _resolve_domain_entries(
        candidates,
        current_entries,
        collect_evidence_sources_by_page(root, concepts),
        _backlog_source_paths(root),
    )


def coverage_candidate_details(
    root: Path,
    source_commit: str,
    candidate_id: str,
) -> dict:
    pinned_source_commit = require_pinned_head(root, source_commit)
    matches = [
        candidate
        for candidate in coverage_candidates_at_commit(root, pinned_source_commit)
        if candidate["id"] == candidate_id
    ]
    if len(matches) != 1:
        raise ValueError(f"unknown repository coverage candidate: {candidate_id}")
    candidate = matches[0]
    return {
        "source_commit": pinned_source_commit,
        **public_coverage_candidates([candidate])[0],
        "member_paths": list(candidate["member_paths"]),
    }


def domain_candidate_details(
    root: Path,
    source_commit: str,
    candidate_id: str,
) -> dict:
    pinned_source_commit = require_pinned_head(root, source_commit)
    matches = [
        candidate
        for candidate in spring_domain_candidates_at_commit(
            root, pinned_source_commit
        )
        if candidate["id"] == candidate_id
    ]
    if len(matches) != 1:
        raise ValueError(f"unknown Spring domain candidate: {candidate_id}")
    candidate = matches[0]
    return {
        "source_commit": pinned_source_commit,
        **public_domain_candidates([candidate])[0],
        "member_paths": list(candidate["member_paths"]),
    }


def resolve_local_context_drift(
    current_plan: dict,
    plan_markdown: str | None,
) -> list[dict[str, str]]:
    current_paths = set(current_plan.get("local_only_context_drift", []))
    if plan_markdown is None:
        if current_paths:
            raise ValueError(
                "local-only context page must be reviewed or removed in the temporary plan: "
                + ", ".join(sorted(current_paths))
            )
        return []
    entries = parse_local_context_resolutions(plan_markdown)
    by_path = {entry["path"]: entry for entry in entries}
    metadata_present_at_plan, baseline_fingerprint = _plan_local_context_baseline(
        plan_markdown
    )
    current_metadata_present = bool(current_plan.get("metadata_present"))
    if metadata_present_at_plan != current_metadata_present:
        raise ValueError(
            "temporary plan local context baseline changed; rerun write-plan"
        )
    if baseline_fingerprint != _local_context_baseline_fingerprint(
        metadata_present_at_plan, set(by_path)
    ):
        raise ValueError(
            "temporary plan local context baseline was altered; rerun write-plan"
        )
    metadata_less_init = not metadata_present_at_plan
    missing = sorted(current_paths - set(by_path)) if metadata_present_at_plan else []
    if missing:
        raise ValueError(
            "local-only context page must be reviewed or removed: "
            + ", ".join(missing)
        )
    resolved: list[dict[str, str]] = []
    for path, entry in sorted(by_path.items()):
        if path not in current_paths:
            resolved.append({"path": path, "resolution": "removed", "reason": ""})
            continue
        if entry["resolution"] != "reviewed" or not entry["reason"]:
            raise ValueError(
                f"local-only context page must be reviewed or removed: {path}"
            )
        resolved.append(entry)
    if metadata_less_init:
        resolved.extend(
            {
                "path": path,
                "resolution": "reviewed",
                "reason": "created after the metadata-less init plan",
            }
            for path in sorted(current_paths - set(by_path))
        )
    return resolved


def resolve_unmapped_changes(
    root: Path,
    current_plan: dict,
    plan_markdown: str | None,
) -> list[dict[str, str]]:
    entries = (
        parse_unmapped_resolutions(plan_markdown)
        if plan_markdown is not None
        else []
    )
    by_path = {entry["path"]: entry for entry in entries}
    source_changes = set(current_plan.get("source_change_paths", []))
    unmapped = set(current_plan.get("unmapped_changes", []))
    missing = sorted(unmapped - set(by_path))
    if missing:
        raise ValueError(
            "unmapped source changes require a plan resolution: " + ", ".join(missing)
        )

    backlog_sources = _backlog_source_paths(root)
    resolved: list[dict[str, str]] = []
    for path in sorted(source_changes & set(by_path)):
        entry = dict(by_path[path])
        resolution = entry["resolution"]
        reason = entry["reason"]
        if path not in unmapped:
            if resolution == "backlog":
                if not reason:
                    raise ValueError(f"backlog resolution requires a reason: {path}")
                if not any(
                    path_affects_source(path, source) for source in backlog_sources
                ):
                    raise ValueError(
                        f"backlog resolution must be linked from ## 문서화 백로그: {path}"
                    )
            else:
                entry["resolution"] = "documented"
                entry["reason"] = reason
            resolved.append(entry)
            continue

        if resolution != "ignored" or not reason:
            raise ValueError(
                f"unmapped source change must be documented, linked in backlog, "
                f"or ignored with a reason: {path}"
            )
        resolved.append(entry)
    return resolved


def format_related_review_candidates(
    related_candidates: dict[str, list[str]],
) -> list[str]:
    if not related_candidates:
        return ["- (none)"]
    lines: list[str] = []
    for doc, related_docs in related_candidates.items():
        lines.append(f"- {markdown_scalar(doc)}")
        lines.extend(
            f"  - 검토: {markdown_scalar(related_doc)}"
            for related_doc in related_docs
        )
    return lines


def format_plan(plan: dict) -> str:
    required_actions = plan.get("required_actions") or [plan.get("recommended_action")]
    lines = [
        "# 프로젝트 컨텍스트 갱신 계획",
        "",
        f"- current_head: {plan.get('current_head_short') or plan.get('current_head') or '(unknown)'}",
        "- source_scope: committed HEAD only",
        f"- previous_commit: {plan.get('previous_commit') or '(none)'}",
        f"- previous_updated_at: {plan.get('previous_updated_at') or '(none)'}",
        f"- previous_commit_source: {plan.get('previous_commit_source')}",
        f"- metadata_path: {plan.get('metadata_path')}",
        f"- last_update_metadata_source: {plan.get('last_update_metadata_source') or '(none)'}",
        f"- recommended_action: {plan.get('recommended_action')}",
        f"- required_actions: {', '.join(action for action in required_actions if action)}",
        f"- migration_required: {str(bool(plan.get('migration_required'))).lower()}",
        f"- coverage_review_required: {str(bool(plan.get('coverage_review_required'))).lower()}",
        f"- domain_review_required: {str(bool(plan.get('domain_review_required'))).lower()}",
        f"- domain_metadata_invalid: {str(bool(plan.get('domain_metadata_invalid'))).lower()}",
        f"- context_lineage_conflict: {safe_json_dumps(plan.get('context_lineage_conflict')) if plan.get('context_lineage_conflict') else '(none)'}",
        f"- missing_last_update_warning: {plan.get('missing_last_update_warning') or '(none)'}",
        f"- soft_diff_budget_warning: {plan.get('soft_diff_budget_warning') or '(none)'}",
        "",
        "## 소프트 diff 예산 경고",
    ]
    budget_warnings = plan.get("soft_diff_budget_warnings", [])
    if budget_warnings:
        lines.extend(f"- {warning}" for warning in budget_warnings)
    else:
        lines.append("- (none)")
    lines.extend([
        "",
        "## 문서 구조 문제",
        *format_structure_issues(plan.get("structure_issues", [])),
    ])
    wiki_errors = plan.get("wiki_structure_errors", [])
    lines.extend(["", "## 위키 구조 오류"])
    if wiki_errors:
        lines.extend(f"- {markdown_scalar(error)}" for error in wiki_errors)
    else:
        lines.append("- (none)")
    lines.extend([
        "",
        "## 프로젝트 컨텍스트 Git 요약",
        "",
        *format_block(plan.get("git_summary")),
        "",
        "## 마지막 갱신 메타데이터",
        *format_json_block(plan.get("last_update_metadata")),
        *(
            ["", "## 프로젝트 프로필", *format_json_block(plan["project_profile"])]
            if plan.get("project_profile")
            else []
        ),
        "",
        f"## {plan.get('git_status_label')}",
        *format_block(plan.get("git_status")),
        "",
        f"## {plan.get('git_head_label')}",
        *format_block(plan.get("current_head")),
        "",
        f"## {plan.get('commit_evidence_label')}",
        *format_block(plan.get("commit_evidence")),
        "",
        f"## {plan.get('since_changes_label')}",
        *format_changes(plan.get("since_changes", [])),
        "",
        f"## {plan.get('dirty_changes_label')}",
        *format_changes(plan.get("dirty_changes", [])),
        "",
        "## 반영하지 않은 워크트리 소스",
        *(
            [
                f"- {markdown_scalar(path)}"
                for path in plan.get("ignored_worktree_source_paths", [])
            ]
            or ["- (none)"]
        ),
        "",
        "## 저장소 커버리지 후보",
        *(
            format_json_block(
                {"candidates": plan.get("coverage_candidates", [])}
            )
            or ["- (none)"]
        ),
        "",
        "## Spring 도메인 후보",
        f"- current: {len(plan.get('domain_candidates', []))}",
        f"- retired: {len(plan.get('retired_domain_candidates', []))}",
        "- 상세 member는 domain-members로 필요한 후보만 펼친다.",
        "",
        "## 로컬 전용 컨텍스트 드리프트",
        *(
            [
                f"- {markdown_scalar(path)}"
                for path in plan.get("local_only_context_drift", [])
            ]
            or ["- (none)"]
        ),
        "",
        "## 문서 목록",
    ])
    doc_sources = plan.get("doc_sources", {})
    for doc in plan.get("docs", []):
        sources = doc_sources.get(doc, [])
        lines.append(f"- {markdown_scalar(doc)}")
        if sources:
            for source in sources:
                lines.append(f"  - 소스: {markdown_scalar(source)}")
        else:
            lines.append("  - 소스: (없음)")
    lines.extend(["", "## 영향 문서"])
    affected_docs = plan.get("affected_docs", {})
    if affected_docs:
        for doc, paths in affected_docs.items():
            lines.append(f"- {markdown_scalar(doc)}")
            for path in paths:
                lines.append(f"  - 변경: {markdown_scalar(path)}")
    else:
        lines.append("- (none)")
    lines.extend(["", "## 관련 1-hop 검토 후보"])
    lines.extend(
        format_related_review_candidates(
            plan.get("related_review_candidates", {})
        )
    )
    lines.extend(["", "## 매핑되지 않은 변경"])
    unmapped = plan.get("unmapped_changes", [])
    if unmapped:
        lines.extend(f"- {markdown_scalar(path)}" for path in unmapped)
    else:
        lines.append("- (none)")

    lines.extend(["", "## 생성 문서 변경"])
    generated_doc_changes = plan.get("generated_doc_changes", [])
    if generated_doc_changes:
        lines.extend(
            f"- {markdown_scalar(path)}" for path in generated_doc_changes
        )
    else:
        lines.append("- (none)")
    lines.extend(["", "## 생성 컨텍스트 문서 변경"])
    generated_context_doc_changes = plan.get("generated_context_doc_changes", [])
    if generated_context_doc_changes:
        lines.extend(
            f"- {markdown_scalar(path)}"
            for path in generated_context_doc_changes
        )
    else:
        lines.append("- (none)")
    lines.extend(["", "## 이름 변경 경로"])
    renamed_paths = plan.get("renamed_paths", [])
    if renamed_paths:
        for renamed_path in renamed_paths:
            lines.append(
                f"- {markdown_scalar(renamed_path.get('old_path'))} -> "
                f"{markdown_scalar(renamed_path.get('path'))}"
            )
    else:
        lines.append("- (none)")
    return "\n".join(lines)


def format_temp_plan(plan: dict) -> str:
    required_actions = plan.get("required_actions") or [plan.get("recommended_action")]
    metadata_present = bool(plan.get("metadata_present"))
    lines = [
        PLAN_SENTINEL,
        "",
        "project-context 실행을 마치기 전에 이 파일을 삭제한다.",
        "",
        "## 실행 요약",
        "",
        f"- current_head: {plan.get('current_head_short') or plan.get('current_head') or '(unknown)'}",
        "- source_scope: committed HEAD only",
        f"- previous_commit: {plan.get('previous_commit') or '(none)'}",
        f"- previous_updated_at: {plan.get('previous_updated_at') or '(none)'}",
        f"- metadata_present: {str(metadata_present).lower()}",
        "- local_context_baseline_fingerprint: "
        + _local_context_baseline_fingerprint(
            metadata_present,
            plan.get("local_only_context_drift", [])
        ),
        f"- recommended_action: {plan.get('recommended_action')}",
        f"- required_actions: {', '.join(action for action in required_actions if action)}",
        f"- migration_required: {str(bool(plan.get('migration_required'))).lower()}",
        f"- coverage_review_required: {str(bool(plan.get('coverage_review_required'))).lower()}",
        f"- domain_review_required: {str(bool(plan.get('domain_review_required'))).lower()}",
        f"- domain_metadata_invalid: {str(bool(plan.get('domain_metadata_invalid'))).lower()}",
        f"- context_lineage_conflict: {safe_json_dumps(plan.get('context_lineage_conflict')) if plan.get('context_lineage_conflict') else '(none)'}",
        f"- missing_last_update_warning: {plan.get('missing_last_update_warning') or '(none)'}",
        f"- soft_diff_budget_warning: {plan.get('soft_diff_budget_warning') or '(none)'}",
        f"- last_update_metadata_source: {plan.get('last_update_metadata_source') or '(none)'}",
        "",
        "## 프로젝트 컨텍스트 Git 요약",
        "",
        *format_block(plan.get("git_summary")),
        "",
        "## 마지막 갱신 메타데이터",
        "",
        *format_json_block(plan.get("last_update_metadata")),
        *(
            [
                "",
                "## 프로젝트 프로필",
                "",
                *format_json_block(plan["project_profile"]),
            ]
            if plan.get("project_profile")
            else []
        ),
        "",
        "## 소프트 diff 예산 경고",
        "",
    ]
    budget_warnings = plan.get("soft_diff_budget_warnings", [])
    if budget_warnings:
        lines.extend(f"- {warning}" for warning in budget_warnings)
    else:
        lines.append("- (none)")

    lines.extend([
        "",
        "## 문서 구조 문제",
        "",
        *format_structure_issues(plan.get("structure_issues", [])),
    ])
    wiki_errors = plan.get("wiki_structure_errors", [])
    lines.extend(["", "## 위키 구조 오류", ""])
    if wiki_errors:
        lines.extend(f"- {markdown_scalar(error)}" for error in wiki_errors)
    else:
        lines.append("- (none)")

    lines.extend(["", "## 반영하지 않은 워크트리 소스", ""])
    ignored_worktree_sources = plan.get("ignored_worktree_source_paths", [])
    if ignored_worktree_sources:
        lines.extend(
            f"- {markdown_scalar(path)}" for path in ignored_worktree_sources
        )
    else:
        lines.append("- (none)")

    lines.extend([
        "",
        "## 예정 문서",
        "",
    ])
    for doc in plan.get("docs", []):
        lines.append(f"- {markdown_scalar(doc)}")
    if not plan.get("docs"):
        lines.append("- docs/project-context.md")

    lines.extend(["", "## 문서 영향 계획", ""])
    affected_docs = plan.get("affected_docs", {})
    if affected_docs:
        for doc, paths in affected_docs.items():
            lines.append(f"- 문서: {markdown_scalar(doc)}")
            for path in paths:
                lines.append(f"  - 소스 변경: {markdown_scalar(path)}")
                lines.append("    - 필요한 수정: 바뀐 동작을 확인하고 오래된 주장만 갱신")
                lines.append("    - 사유: 이전 성공 실행 이후 연결된 소스가 변경됨")
    else:
        lines.append("- (none)")

    lines.extend(["", "## 관련 1-hop 검토 후보", ""])
    lines.extend(
        format_related_review_candidates(
            plan.get("related_review_candidates", {})
        )
    )

    lines.extend(["", "## 매핑되지 않은 변경", ""])
    unmapped = plan.get("unmapped_changes", [])
    if unmapped:
        for path in unmapped:
            lines.append(f"- 소스 변경: {markdown_scalar(path)}")
            lines.append("  - 영향 문서: 새 섹션이나 소스 링크가 필요한지 확인")
            lines.append("  - 사유: 이 소스를 연결한 기존 컨텍스트 문서가 없음")
    else:
        lines.append("- (none)")

    lines.extend(
        [
            "",
            "## 매핑되지 않은 변경 처리",
            "",
            "각 항목을 documented, backlog, ignored 중 하나로 바꾸고 backlog/ignored에는 reason을 쓴다.",
            "",
            *render_unmapped_resolution_block(unmapped),
        ]
    )

    lines.extend(["", "## 저장소 커버리지 후보", ""])
    coverage_candidates = plan.get("coverage_candidates", [])
    if coverage_candidates:
        lines.extend(
            [
                "```json",
                *safe_json_dumps(coverage_candidates).splitlines(),
                "```",
            ]
        )
    else:
        lines.append("- (none)")
    lines.extend(
        [
            "",
            "## 저장소 커버리지 처리",
            "",
            "각 후보는 documented, backlog, ignored 중 하나로 끝낸다. "
            "documented는 해당 후보 source link, backlog는 홈 링크와 사유, "
            "ignored는 구체적 사유가 필요하다.",
            "group-*의 전체 범위는 pinned current_head와 candidate id로 "
            "coverage-members 명령을 실행해 필요한 후보만 펼친다.",
            "",
            *render_coverage_resolution_block(
                plan.get("coverage_resolutions", [])
            ),
        ]
    )

    lines.extend(["", "## Spring 도메인 후보", ""])
    domain_candidates = plan.get("domain_candidates", [])
    lines.append(f"- current: {len(domain_candidates)}")
    lines.append(
        f"- retired: {len(plan.get('retired_domain_candidates', []))}"
    )
    lines.append(
        "- 후보 이름은 아래 resolution block, 전체 member는 domain-members로 확인한다."
    )
    lines.extend(
        [
            "",
            "## Spring 도메인 완전성 처리",
            "",
            "각 후보는 concept, backlog, ignored 중 하나로 끝낸다. "
            "concept는 다른 후보와 공유하지 않는 concept_path와 그 문서의 후보 source 근거가 필요하다. "
            "backlog는 홈 링크와 사유, ignored는 구체적 사유가 필요하다.",
            "retired 후보는 ignored와 제거를 승인하는 구체적 사유가 필요하다.",
            "초기 concept 12개 soft cap은 이 후보의 독립 concept 생성을 제한하지 않는다.",
            "",
            *render_domain_resolution_block(
                plan.get("domain_resolutions", [])
            ),
        ]
    )

    lines.extend(["", "## 로컬 전용 컨텍스트 드리프트", ""])
    local_context_drift = plan.get("local_only_context_drift", [])
    if local_context_drift:
        lines.extend(f"- {markdown_scalar(path)}" for path in local_context_drift)
    else:
        lines.append("- (none)")
    lines.extend(
        [
            "",
            "기존 metadata 밖 로컬 문서는 reviewed와 사유를 기록해 채택하거나 "
            "파일을 제거한다.",
            "",
            *render_local_context_resolution_block(local_context_drift),
        ]
    )

    lines.extend(["", "## 생성 컨텍스트 문서 변경", ""])
    generated_context_doc_changes = plan.get("generated_context_doc_changes", [])
    if generated_context_doc_changes:
        for path in generated_context_doc_changes:
            lines.append(
                f"- 컨텍스트 문서 변경: {markdown_scalar(path)}"
            )
            lines.append("  - 조치: 로컬 문서 수정이 의도됐는지, 오래됐는지, 기록할지 확인")
    else:
        lines.append("- (none)")

    lines.extend(["", "## 이름 변경 경로", ""])
    renamed_paths = plan.get("renamed_paths", [])
    if renamed_paths:
        for renamed_path in renamed_paths:
            lines.append(
                f"- {markdown_scalar(renamed_path.get('old_path'))} -> "
                f"{markdown_scalar(renamed_path.get('path'))}"
            )
    else:
        lines.append("- (none)")

    lines.extend(["", "## 근거 기반 관계", ""])
    lines.append("- (아직 없음; 관련 개념은 소스 개념 -> 관계 의미 -> 대상 개념 형식 사용)")

    lines.extend(["", "## 보류한 범위", ""])
    lines.append("- (아직 없음; 문서 생성을 보류하면 영역, 소스 근거, 사유를 기록)")

    lines.extend(["", "## 소스 근거", ""])
    doc_sources = plan.get("doc_sources", {})
    if doc_sources:
        for doc, sources in doc_sources.items():
            lines.append(f"- {markdown_scalar(doc)}")
            if sources:
                for source in sources:
                    lines.append(f"  - {markdown_scalar(source)}")
            else:
                lines.append("  - (아직 없음)")
    else:
        lines.append("- (아직 없음)")

    lines.extend(["", "## 남은 질문", "", "- (아직 없음)"])
    return "\n".join(lines) + "\n"


def has_project_context_plan_sentinel(markdown: str) -> bool:
    return any(
        markdown.startswith(f"{sentinel}\n")
        for sentinel in (PLAN_SENTINEL, *LEGACY_PLAN_SENTINELS)
    )


def write_temp_plan(
    root: Path,
    plan_rel: str,
    plan: dict,
    *,
    writer=atomic_write_text,
) -> Path:
    require_git_repository(root)
    require_expected_path("temporary plan path", plan_rel, DEFAULT_TEMP_PLAN)
    symlink = symlink_parent(root, plan_rel)
    if symlink:
        raise ValueError(f"temporary plan parent must not be a symlink: {symlink}")
    plan_path = root / plan_rel
    if plan_path.is_symlink():
        raise ValueError(f"temporary plan path must not be a symlink: {plan_rel}")
    if plan_path.exists():
        if not plan_path.is_file():
            raise ValueError(f"temporary plan path must be a regular file: {plan_rel}")
        if not has_project_context_plan_sentinel(read_text(plan_path)):
            raise ValueError("refusing to overwrite a non-project-context plan")
    plan_path.parent.mkdir(parents=True, exist_ok=True)
    writer(plan_path, format_temp_plan(plan))
    return plan_path


def delete_temp_plan(root: Path, plan_rel: str) -> tuple[str, bool]:
    require_git_repository(root)
    require_expected_path("temporary plan path", plan_rel, DEFAULT_TEMP_PLAN)
    symlink = symlink_parent(root, plan_rel)
    if symlink:
        raise ValueError(f"temporary plan parent must not be a symlink: {symlink}")
    plan_path = root / plan_rel
    if not plan_path.exists() and not plan_path.is_symlink():
        return f"temporary plan absent: {plan_rel}", False
    if plan_path.is_symlink():
        raise ValueError(f"temporary plan path must not be a symlink: {plan_rel}")
    if not plan_path.is_file():
        raise ValueError(f"temporary plan path must be a regular file: {plan_rel}")
    if not has_project_context_plan_sentinel(read_text(plan_path)):
        raise ValueError("refusing to delete a non-project-context plan")
    plan_path.unlink()
    return f"temporary plan deleted: {plan_rel}", True
