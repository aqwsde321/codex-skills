from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import Path

from project_context_contract import (
    COVERAGE_VERSION,
    DOMAIN_INVENTORY_VERSION,
    GENERATOR,
    GENERATOR_VERSION,
    SCHEMA_VERSION,
)
from project_context_coverage import coverage_candidate_map, coverage_candidates_at_commit
from project_context_domain import (
    domain_candidate_map,
    spring_domain_candidates_at_commit,
)
from project_context_graph import page_content_hashes
from project_context_index import wiki_document_counts, wiki_inventory
from project_context_markdown import (
    iter_relative_link_targets as iter_relative_links,
    repo_relative_link_path,
)
from project_context_repository import (
    DEFAULT_DOC,
    DEFAULT_DOC_DIR,
    DEFAULT_METADATA,
    collect_doc_sources,
    committed_source_change_paths,
    context_lineage_conflict,
    discover_docs,
    docs_content_hash,
    docs_unchanged_for_recording,
    git_commit_is_ancestor,
    git_head,
    git_output,
    is_generated_doc_path,
    local_context_drift_paths,
    read_json,
    read_source_commit_from_doc,
    read_text,
    safe_json_dumps,
)
from project_context_safety import (
    atomic_write_text,
    canonical_commit_oid,
    is_utc_millisecond_timestamp,
    require_expected_path,
    require_git_repository,
    require_regular_file_or_missing,
    resolve_commit_oid,
)

def _h2_section(markdown: str, heading_pattern: str) -> str:
    heading = re.search(
        rf"(?m)^##\s+{heading_pattern}\s*$",
        markdown,
    )
    if not heading:
        return ""
    next_heading = re.search(r"(?m)^##\s+", markdown[heading.end() :])
    end = heading.end() + next_heading.start() if next_heading else len(markdown)
    return markdown[heading.end() : end]


def collect_evidence_sources_by_page(
    root: Path, pages: list[str]
) -> dict[str, set[str]]:
    sources_by_page: dict[str, set[str]] = {}
    for page in pages:
        path = root / page
        if path.is_symlink() or not path.is_file():
            continue
        sources: set[str] = set()
        section = _h2_section(read_text(path), "근거")
        for link in iter_relative_links(section):
            rel = repo_relative_link_path(page, link)
            if rel is not None and not is_generated_doc_path(rel):
                sources.add(rel)
        sources_by_page[page] = sources
    return sources_by_page


def collect_evidence_sources(root: Path, pages: list[str]) -> set[str]:
    return set().union(*collect_evidence_sources_by_page(root, pages).values())


def _backlog_source_paths(root: Path) -> list[str]:
    primary_path = root / DEFAULT_DOC
    if primary_path.is_symlink() or not primary_path.is_file():
        return []
    markdown = read_text(primary_path)
    section = _h2_section(markdown, r"문서화\s+백로그")
    sources: list[str] = []
    for line in section.splitlines():
        if not re.search(r"(?:사유|reason)\s*:\s*\S", line, re.IGNORECASE):
            continue
        for link in iter_relative_links(line):
            rel = repo_relative_link_path(DEFAULT_DOC, link)
            if rel is not None and not is_generated_doc_path(rel) and rel not in sources:
                sources.append(rel)
    return sources


def _metadata_coverage_resolutions(metadata: dict | None) -> list[dict[str, str]]:
    if not isinstance(metadata, dict):
        return []
    entries = metadata.get("coverage_resolutions")
    if not isinstance(entries, list):
        return []
    normalized: list[dict[str, str]] = []
    seen_ids: set[str] = set()
    for entry in entries:
        if not isinstance(entry, dict):
            return []
        candidate_id = entry.get("id")
        fingerprint = entry.get("fingerprint")
        resolution = entry.get("resolution")
        reason = entry.get("reason")
        if (
            not isinstance(candidate_id, str)
            or not candidate_id
            or candidate_id in seen_ids
            or not isinstance(fingerprint, str)
            or not re.fullmatch(r"[0-9a-f]{64}", fingerprint)
            or resolution not in {"documented", "backlog", "ignored"}
            or not isinstance(reason, str)
        ):
            return []
        seen_ids.add(candidate_id)
        normalized.append(
            {
                "id": candidate_id,
                "fingerprint": fingerprint,
                "resolution": resolution,
                "reason": reason.strip(),
            }
        )
    return sorted(normalized, key=lambda entry: entry["id"])


def _metadata_domain_resolutions(metadata: dict | None) -> list[dict[str, str]]:
    if not isinstance(metadata, dict):
        return []
    entries = metadata.get("domain_resolutions")
    if not isinstance(entries, list):
        return []
    normalized: list[dict[str, str]] = []
    seen_ids: set[str] = set()
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        candidate_id = entry.get("id")
        fingerprint = entry.get("fingerprint")
        resolution = entry.get("resolution")
        concept_path = entry.get("concept_path")
        reason = entry.get("reason")
        if (
            not isinstance(candidate_id, str)
            or not candidate_id
            or candidate_id in seen_ids
            or not isinstance(fingerprint, str)
            or not re.fullmatch(r"[0-9a-f]{64}", fingerprint)
            or resolution not in {"concept", "backlog", "ignored"}
            or not isinstance(concept_path, str)
            or not isinstance(reason, str)
        ):
            continue
        seen_ids.add(candidate_id)
        normalized.append(
            {
                "id": candidate_id,
                "fingerprint": fingerprint,
                "resolution": resolution,
                "concept_path": concept_path.strip(),
                "reason": reason.strip(),
            }
        )
    return sorted(normalized, key=lambda entry: entry["id"])


def metadata_coverage_is_in_history(
    root: Path,
    metadata: dict | None,
    head: str,
) -> bool:
    if not isinstance(metadata, dict):
        return False
    source_ref = metadata.get("source_commit")
    reviewed_ref = metadata.get("reviewed_commit")
    source = (
        canonical_commit_oid(root, source_ref)
        if isinstance(source_ref, str)
        else None
    )
    if source is None:
        document_ref = read_source_commit_from_doc(root, DEFAULT_DOC)
        source = (
            canonical_commit_oid(root, document_ref)
            if document_ref
            else None
        )
    reviewed = (
        canonical_commit_oid(root, reviewed_ref)
        if isinstance(reviewed_ref, str)
        else None
    )
    return bool(
        source
        and reviewed
        and git_commit_is_ancestor(root, source, reviewed)
        and git_commit_is_ancestor(root, reviewed, head)
    )


def _resolve_coverage_entries(
    candidates: list[dict],
    entries: list[dict[str, str]],
    evidence_sources: set[str],
    backlog_sources: list[str],
    *,
    require_exact_entries: bool,
) -> list[dict[str, str]]:
    members_by_id = coverage_candidate_map(candidates)
    fingerprints_by_id = {
        candidate["id"]: candidate["fingerprint"] for candidate in candidates
    }
    by_id = {entry["id"]: dict(entry) for entry in entries}
    candidate_ids = set(members_by_id)
    extra = sorted(set(by_id) - candidate_ids)
    if extra:
        raise ValueError(
            "coverage resolutions contain unknown candidates: " + ", ".join(extra)
        )
    missing = sorted(candidate_ids - set(by_id))
    if require_exact_entries and missing:
        raise ValueError(
            "coverage resolutions are missing candidates: " + ", ".join(missing)
        )

    backlog_source_set = set(backlog_sources)
    resolved: list[dict[str, str]] = []
    for candidate_id in sorted(candidate_ids):
        entry = by_id.get(
            candidate_id,
            {
                "id": candidate_id,
                "fingerprint": fingerprints_by_id[candidate_id],
                "resolution": "pending",
                "reason": "",
            },
        )
        members = members_by_id[candidate_id]
        if entry.get("fingerprint") != fingerprints_by_id[candidate_id]:
            raise ValueError(
                f"coverage candidate membership changed and requires review: {candidate_id}"
            )
        resolution = entry["resolution"]
        reason = entry["reason"].strip()
        if resolution == "backlog" and reason and members & backlog_source_set:
            resolved.append(
                {
                    "id": candidate_id,
                    "fingerprint": fingerprints_by_id[candidate_id],
                    "resolution": "backlog",
                    "reason": reason,
                }
            )
            continue
        if members & evidence_sources:
            resolved.append(
                {
                    "id": candidate_id,
                    "fingerprint": fingerprints_by_id[candidate_id],
                    "resolution": "documented",
                    "reason": "",
                }
            )
            continue
        if resolution == "ignored" and reason:
            resolved.append(
                {
                    "id": candidate_id,
                    "fingerprint": fingerprints_by_id[candidate_id],
                    "resolution": "ignored",
                    "reason": reason,
                }
            )
            continue
        raise ValueError(
            "coverage candidate must be documented with a source link, linked in "
            f"backlog with a reason, or ignored with a reason: {candidate_id}"
        )
    return resolved


def coverage_resolutions_for_plan(
    root: Path,
    candidates: list[dict],
    pages: list[str],
    previous_metadata: dict | None,
) -> list[dict[str, str]]:
    previous_by_id = {
        entry["id"]: entry
        for entry in _metadata_coverage_resolutions(previous_metadata)
    }
    backlog_sources = _backlog_source_paths(root)
    evidence_sources = collect_evidence_sources(root, pages)
    backlog_source_set = set(backlog_sources)
    members_by_id = coverage_candidate_map(candidates)
    fingerprints_by_id = {
        candidate["id"]: candidate["fingerprint"] for candidate in candidates
    }
    resolutions: list[dict[str, str]] = []
    for candidate_id in sorted(members_by_id):
        members = members_by_id[candidate_id]
        previous = previous_by_id.get(candidate_id)
        if previous and previous.get("fingerprint") != fingerprints_by_id[candidate_id]:
            previous = None
        if previous and previous["resolution"] == "backlog":
            if previous["reason"] and members & backlog_source_set:
                resolutions.append(dict(previous))
                continue
        if members & evidence_sources:
            resolutions.append(
                {
                    "id": candidate_id,
                    "fingerprint": fingerprints_by_id[candidate_id],
                    "resolution": "documented",
                    "reason": "",
                }
            )
            continue
        if previous and previous["resolution"] == "ignored" and previous["reason"]:
            resolutions.append(dict(previous))
            continue
        resolutions.append(
            {
                "id": candidate_id,
                "fingerprint": fingerprints_by_id[candidate_id],
                "resolution": "pending",
                "reason": "",
            }
        )
    return resolutions


def _resolve_domain_entries(
    candidates: list[dict],
    entries: list[dict[str, str]],
    evidence_sources_by_page: dict[str, set[str]],
    backlog_sources: list[str],
    *,
    require_exact_entries: bool,
) -> list[dict[str, str]]:
    members_by_id = domain_candidate_map(candidates)
    fingerprints_by_id = {
        candidate["id"]: candidate["fingerprint"] for candidate in candidates
    }
    by_id = {entry["id"]: dict(entry) for entry in entries}
    candidate_ids = set(members_by_id)
    extra = sorted(set(by_id) - candidate_ids)
    if extra:
        raise ValueError(
            "domain resolutions contain unknown candidates: " + ", ".join(extra)
        )
    missing = sorted(candidate_ids - set(by_id))
    if require_exact_entries and missing:
        raise ValueError(
            "domain resolutions are missing candidates: " + ", ".join(missing)
        )

    backlog_source_set = set(backlog_sources)
    used_concepts: set[str] = set()
    resolved: list[dict[str, str]] = []
    for candidate_id in sorted(candidate_ids):
        entry = by_id.get(
            candidate_id,
            {
                "id": candidate_id,
                "fingerprint": fingerprints_by_id[candidate_id],
                "resolution": "pending",
                "concept_path": "",
                "reason": "",
            },
        )
        members = members_by_id[candidate_id]
        if entry.get("fingerprint") != fingerprints_by_id[candidate_id]:
            raise ValueError(
                f"Spring domain candidate membership changed and requires review: {candidate_id}"
            )
        resolution = entry.get("resolution")
        concept_path = str(entry.get("concept_path", "")).strip()
        reason = str(entry.get("reason", "")).strip()
        if resolution == "concept":
            if concept_path in used_concepts:
                raise ValueError(
                    "one concept page may resolve only one Spring domain candidate: "
                    + concept_path
                )
            if not concept_path or not (
                members & evidence_sources_by_page.get(concept_path, set())
            ):
                raise ValueError(
                    "Spring domain concept must be a dedicated concept page with source evidence: "
                    + candidate_id
                )
            used_concepts.add(concept_path)
            resolved.append(
                {
                    "id": candidate_id,
                    "fingerprint": fingerprints_by_id[candidate_id],
                    "resolution": "concept",
                    "concept_path": concept_path,
                    "reason": "",
                }
            )
            continue
        if resolution == "backlog" and reason and members & backlog_source_set:
            resolved.append(
                {
                    "id": candidate_id,
                    "fingerprint": fingerprints_by_id[candidate_id],
                    "resolution": "backlog",
                    "concept_path": "",
                    "reason": reason,
                }
            )
            continue
        if resolution == "ignored" and reason:
            resolved.append(
                {
                    "id": candidate_id,
                    "fingerprint": fingerprints_by_id[candidate_id],
                    "resolution": "ignored",
                    "concept_path": "",
                    "reason": reason,
                }
            )
            continue
        raise ValueError(
            "Spring domain candidate must have a dedicated concept page, be linked "
            f"in backlog with a reason, or be ignored with a reason: {candidate_id}"
        )
    return resolved


def domain_resolutions_for_plan(
    root: Path,
    candidates: list[dict],
    concepts: list[str],
    previous_metadata: dict | None,
) -> list[dict[str, str]]:
    previous_by_id = {
        entry["id"]: entry
        for entry in _metadata_domain_resolutions(previous_metadata)
    }
    evidence_by_page = collect_evidence_sources_by_page(root, concepts)
    backlog_sources = set(_backlog_source_paths(root))
    members_by_id = domain_candidate_map(candidates)
    fingerprints_by_id = {
        candidate["id"]: candidate["fingerprint"] for candidate in candidates
    }
    used_concepts: set[str] = set()
    resolutions: list[dict[str, str]] = []
    for candidate_id in sorted(members_by_id):
        members = members_by_id[candidate_id]
        previous = previous_by_id.get(candidate_id)
        if previous and previous.get("fingerprint") != fingerprints_by_id[candidate_id]:
            previous = None
        previous_concept = previous.get("concept_path", "") if previous else ""
        if (
            previous
            and previous["resolution"] == "concept"
            and previous_concept not in used_concepts
            and members & evidence_by_page.get(previous_concept, set())
        ):
            used_concepts.add(previous_concept)
            resolutions.append(dict(previous))
            continue
        if (
            previous
            and previous["resolution"] == "backlog"
            and previous["reason"]
            and members & backlog_sources
        ):
            resolutions.append(dict(previous))
            continue
        if previous and previous["resolution"] == "ignored" and previous["reason"]:
            resolutions.append(dict(previous))
            continue
        resolutions.append(
            {
                "id": candidate_id,
                "fingerprint": fingerprints_by_id[candidate_id],
                "resolution": "pending",
                "concept_path": "",
                "reason": "",
            }
        )
    return resolutions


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
    writer=atomic_write_text,
) -> dict:
    require_expected_path("primary context document", doc_rel, DEFAULT_DOC)
    require_expected_path("metadata path", metadata_rel, DEFAULT_METADATA)
    require_git_repository(root)
    require_regular_file_or_missing(root, metadata_rel, "metadata path")
    full_head, short_head = git_head(root)
    lineage_conflict = context_lineage_conflict(root, doc_rel, metadata_rel)
    if lineage_conflict:
        raise ValueError(lineage_conflict["message"])
    docs = discover_docs(root, doc_rel)
    inventory = wiki_inventory(docs, doc_rel)
    if inventory["errors"]:
        raise ValueError("\n".join(inventory["errors"]))
    pages = list(inventory["pages"])
    concepts = list(inventory["concepts"])
    indexes = list(inventory["indexes"])
    document_counts = wiki_document_counts(doc_rel, pages, indexes)
    source_map = collect_doc_sources(root, pages)
    doc_hashes = page_content_hashes(root, pages)
    index_hashes = page_content_hashes(root, indexes)
    content_hash = docs_content_hash(root, docs)
    previous_metadata = read_json(root / metadata_rel) or {}
    local_drift = local_context_drift_paths(
        root,
        docs,
        pages,
        indexes,
        doc_hashes,
        index_hashes,
        previous_metadata,
        doc_rel,
    )
    reviewed_local_paths = {
        entry.get("path")
        for entry in (local_context_resolutions or [])
        if isinstance(entry, dict)
        and entry.get("resolution") == "reviewed"
        and isinstance(entry.get("reason"), str)
        and entry["reason"].strip()
    }
    unresolved_local_drift = sorted(set(local_drift) - reviewed_local_paths)
    if unresolved_local_drift:
        raise ValueError(
            "local-only context page must be reviewed or removed in the temporary plan: "
            + ", ".join(unresolved_local_drift)
        )
    resolutions = unmapped_resolutions or []
    override_reviewed_commit = (
        canonical_commit_oid(root, reviewed_commit_override)
        if reviewed_commit_override
        else None
    )
    if reviewed_commit_override and override_reviewed_commit is None:
        raise ValueError("reviewed_commit override must be a canonical full commit ID")
    target_reviewed_commit = override_reviewed_commit or full_head
    coverage_candidates = coverage_candidates_at_commit(
        root, target_reviewed_commit
    )
    previous_coverage_is_valid = metadata_coverage_is_in_history(
        root,
        previous_metadata,
        target_reviewed_commit,
    )
    coverage_entries = (
        coverage_resolutions
        if coverage_resolutions is not None
        else (
            _metadata_coverage_resolutions(previous_metadata)
            if previous_coverage_is_valid
            else []
        )
    )
    previous_coverage_field = previous_metadata.get("coverage_resolutions")
    if not allow_pending_coverage and coverage_resolutions is None and (
        previous_metadata.get("coverage_version") != COVERAGE_VERSION
        or not previous_coverage_is_valid
        or not isinstance(previous_coverage_field, list)
        or (bool(previous_coverage_field) and not coverage_entries)
    ):
        raise ValueError(
            "repository coverage review requires explicit plan resolutions"
        )
    if allow_pending_coverage:
        candidate_ids = {candidate["id"] for candidate in coverage_candidates}
        candidate_fingerprints = {
            candidate["id"]: candidate["fingerprint"]
            for candidate in coverage_candidates
        }
        entry_ids = [
            entry.get("id")
            for entry in coverage_entries
            if isinstance(entry, dict)
        ]
        if (
            len(entry_ids) != len(set(entry_ids))
            or set(entry_ids) != candidate_ids
            or any(
                not isinstance(entry, dict)
                or entry.get("fingerprint")
                != candidate_fingerprints.get(entry.get("id"))
                or entry.get("resolution")
                not in {"pending", "documented", "backlog", "ignored"}
                or not isinstance(entry.get("reason"), str)
                for entry in coverage_entries
            )
        ):
            raise ValueError(
                "migration coverage entries must exactly match the reviewed inventory"
            )
        resolved_coverage = sorted(
            (dict(entry) for entry in coverage_entries),
            key=lambda entry: entry["id"],
        )
    else:
        resolved_coverage = _resolve_coverage_entries(
            coverage_candidates,
            coverage_entries,
            collect_evidence_sources(root, pages),
            _backlog_source_paths(root),
            require_exact_entries=True,
        )
    domain_candidates = spring_domain_candidates_at_commit(
        root, target_reviewed_commit
    )
    domain_entries = (
        domain_resolutions
        if domain_resolutions is not None
        else (
            _metadata_domain_resolutions(previous_metadata)
            if previous_coverage_is_valid
            else []
        )
    )
    previous_domain_field = previous_metadata.get("domain_resolutions")
    if (
        domain_candidates
        and not allow_pending_domains
        and domain_resolutions is None
        and (
            previous_metadata.get("domain_inventory_version")
            != DOMAIN_INVENTORY_VERSION
            or not previous_coverage_is_valid
            or not isinstance(previous_domain_field, list)
            or (bool(previous_domain_field) and not domain_entries)
        )
    ):
        raise ValueError(
            "Spring domain completeness review requires explicit plan resolutions"
        )
    if allow_pending_domains:
        candidate_ids = {candidate["id"] for candidate in domain_candidates}
        fingerprints = {
            candidate["id"]: candidate["fingerprint"]
            for candidate in domain_candidates
        }
        entry_ids = [
            entry.get("id") for entry in domain_entries if isinstance(entry, dict)
        ]
        if (
            len(entry_ids) != len(set(entry_ids))
            or set(entry_ids) != candidate_ids
            or any(
                not isinstance(entry, dict)
                or entry.get("fingerprint")
                != fingerprints.get(entry.get("id"))
                or entry.get("resolution")
                not in {"pending", "concept", "backlog", "ignored"}
                or not isinstance(entry.get("concept_path"), str)
                or not isinstance(entry.get("reason"), str)
                for entry in domain_entries
            )
        ):
            raise ValueError(
                "migration domain entries must exactly match the reviewed inventory"
            )
        resolved_domains = sorted(
            (dict(entry) for entry in domain_entries),
            key=lambda entry: entry["id"],
        )
    else:
        resolved_domains = _resolve_domain_entries(
            domain_candidates,
            domain_entries,
            collect_evidence_sources_by_page(root, concepts),
            _backlog_source_paths(root),
            require_exact_entries=True,
        )
    docs_unchanged = docs_unchanged_for_recording(
        root,
        previous_metadata,
        if_changed,
        before_hash,
        content_hash,
    )
    previous_source_commit = previous_metadata.get("source_commit")
    valid_previous_source_commit = (
        canonical_commit_oid(root, previous_source_commit)
        if isinstance(previous_source_commit, str)
        else None
    )
    document_source_ref = read_source_commit_from_doc(root, doc_rel)
    valid_document_source_commit = (
        canonical_commit_oid(root, document_source_ref)
        if document_source_ref
        else None
    )
    review_source_commit = valid_document_source_commit or valid_previous_source_commit
    if override_reviewed_commit and review_source_commit and (
        not git_commit_is_ancestor(root, review_source_commit, override_reviewed_commit)
        or not git_commit_is_ancestor(root, override_reviewed_commit, "HEAD")
    ):
        raise ValueError(
            "reviewed_commit override must be between source_commit and HEAD"
        )
    previous_reviewed_commit = previous_metadata.get("reviewed_commit")
    canonical_previous_reviewed_commit = (
        canonical_commit_oid(root, previous_reviewed_commit)
        if isinstance(previous_reviewed_commit, str)
        else None
    )
    valid_previous_reviewed_commit = (
        canonical_previous_reviewed_commit
        if canonical_previous_reviewed_commit
        and review_source_commit
        and git_commit_is_ancestor(root, review_source_commit, canonical_previous_reviewed_commit)
        and git_commit_is_ancestor(root, canonical_previous_reviewed_commit, "HEAD")
        else None
    )
    previous_source_commit_short = previous_metadata.get("source_commit_short")
    resolved_previous_source_commit_short = (
        resolve_commit_oid(root, previous_source_commit_short)
        if isinstance(previous_source_commit_short, str)
        else None
    )
    source_metadata_needs_repair = bool(valid_document_source_commit) and (
        valid_previous_source_commit != valid_document_source_commit
        or resolved_previous_source_commit_short != valid_document_source_commit
    )
    review_baseline = (
        valid_previous_reviewed_commit
        or valid_previous_source_commit
        or valid_document_source_commit
    )
    committed_source_changes = (
        committed_source_change_paths(root, review_baseline)
        if docs_unchanged
        and review_baseline
        and full_head
        and git_output(root, ["rev-parse", review_baseline]) != full_head
        else []
    )
    expected_derived_metadata = {
        "generator": GENERATOR,
        "generator_version": GENERATOR_VERSION,
        "schema_version": SCHEMA_VERSION,
        "primary_doc": doc_rel,
        "pages": pages,
        "indexes": indexes,
        "doc_sources": source_map,
        "doc_hashes": doc_hashes,
        "index_hashes": index_hashes,
        "unmapped_resolutions": resolutions,
        "coverage_version": COVERAGE_VERSION,
        "coverage_resolutions": resolved_coverage,
        "domain_inventory_version": DOMAIN_INVENTORY_VERSION,
        "domain_resolutions": resolved_domains,
        "content_hash": content_hash,
    }
    previous_updated_at = previous_metadata.get("updated_at")
    metadata_needs_rewrite = (
        valid_previous_reviewed_commit is None
        or (
            override_reviewed_commit is not None
            and valid_previous_reviewed_commit != override_reviewed_commit
        )
        or source_metadata_needs_repair
        or not isinstance(previous_updated_at, str)
        or not is_utc_millisecond_timestamp(previous_updated_at)
        or previous_metadata.get("run_mode") not in {"init", "update"}
        or any(
            previous_metadata.get(field) != expected
            for field, expected in expected_derived_metadata.items()
        )
    )

    if docs_unchanged and not metadata_needs_rewrite and not committed_source_changes:
        result = {
            "skipped": True,
            "reason": "documentation unchanged and no committed source review baseline to advance",
            "metadata_path": metadata_rel,
            "source_commit": previous_metadata.get("source_commit"),
            "source_commit_short": previous_metadata.get("source_commit_short"),
            "reviewed_commit": previous_metadata.get("reviewed_commit"),
            "pages": pages,
            "indexes": indexes,
            "document_counts": document_counts,
            "content_hash": content_hash,
        }
        if not write:
            result["candidate"] = previous_metadata
        return result

    updated_at = datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    if docs_unchanged:
        # ponytail: reviewed_commit covers committed HEAD only; add a worktree fingerprint if repeated pre-commit reviews become costly.
        source_commit = valid_document_source_commit or valid_previous_source_commit
        source_commit_short = (
            git_output(root, ["rev-parse", "--short", source_commit])
            if source_commit
            else previous_metadata.get("source_commit_short")
        )
    elif override_reviewed_commit:
        source_commit = review_source_commit or override_reviewed_commit
        source_commit_short = (
            git_output(root, ["rev-parse", "--short", source_commit])
            if source_commit
            else None
        )
    else:
        source_commit = full_head
        source_commit_short = short_head
    if source_commit and target_reviewed_commit and (
        not git_commit_is_ancestor(root, source_commit, target_reviewed_commit)
        or not git_commit_is_ancestor(root, target_reviewed_commit, "HEAD")
    ):
        raise ValueError("reviewed_commit must be between source_commit and HEAD")

    metadata = {
        "generator": GENERATOR,
        "generator_version": GENERATOR_VERSION,
        "schema_version": SCHEMA_VERSION,
        "updated_at": updated_at,
        "run_mode": run_mode,
        "source_commit": source_commit,
        "source_commit_short": source_commit_short,
        "reviewed_commit": target_reviewed_commit,
        "primary_doc": doc_rel,
        "pages": pages,
        "indexes": indexes,
        "doc_sources": source_map,
        "doc_hashes": doc_hashes,
        "index_hashes": index_hashes,
        "unmapped_resolutions": resolutions,
        "coverage_version": COVERAGE_VERSION,
        "coverage_resolutions": resolved_coverage,
        "domain_inventory_version": DOMAIN_INVENTORY_VERSION,
        "domain_resolutions": resolved_domains,
        "content_hash": content_hash,
    }
    if not write:
        return {
            "skipped": False,
            "review_only": docs_unchanged,
            "candidate": metadata,
            "document_counts": document_counts,
        }
    metadata_path = root / metadata_rel
    writer(metadata_path, f"{safe_json_dumps(metadata)}\n")
    return {**metadata, "review_only": True} if docs_unchanged else metadata
