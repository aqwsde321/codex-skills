#!/usr/bin/env python3
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

if __name__ == "__main__" and not sys.flags.dont_write_bytecode:
    os.execv(sys.executable, [sys.executable, "-B", *sys.argv])

import argparse


SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from project_context_agents import (  # noqa: E402
    is_semantically_current_section,
    marked_sections,
)
from project_context_contract import (  # noqa: E402
    GENERATOR,
    GENERATOR_VERSION,
    INVENTORY_VERSION,
    SCHEMA_VERSION,
)
from project_context_coverage import is_context_relevant_path  # noqa: E402
from project_context_evidence import route_source_links  # noqa: E402
from project_context_index import (  # noqa: E402
    INDEX_END_MARKER,
    INDEX_START_MARKER,
    extract_context_index,
    parse_frontmatter,
    render_context_indexes,
    wiki_inventory,
    build_route_index,
)
from project_context_markdown import (  # noqa: E402
    canonical_section_links,
    h2_sections,
    is_external_link_target,
    markdown_link_targets,
    repo_relative_link_path,
    unsafe_link_scheme,
    visible_marker_spans,
    visible_line_spans,
)
from project_context_plan import (  # noqa: E402
    _inventory_candidates,
    metadata_resolutions,
    public_route_dependencies,
    route_dependency_records,
    validate_resolutions,
)
from project_context_repository import (  # noqa: E402
    DEFAULT_DOC,
    DEFAULT_METADATA,
    DEFAULT_TEMP_PLAN,
    LEGACY_HISTORY,
    LEGACY_TEMP_PLAN,
    code_identifier_present,
    discover_docs,
    docs_content_hash,
    git_commit_is_ancestor,
    git_head,
    git_show_many,
    git_worktree_change_paths,
    is_generated_doc_path,
    page_content_hashes,
    read_json,
)
from project_context_safety import (  # noqa: E402
    canonical_commit_oid,
    context_tree_symlinks,
    git_ignored_paths,
    git_path_is_safe_at_commit,
    is_private_url_target,
    is_utc_millisecond_timestamp,
    require_git_repository,
    symlink_parent,
    unsafe_text_reasons,
)


METADATA_FIELDS = {
    "generator",
    "generator_version",
    "schema_version",
    "inventory_version",
    "updated_at",
    "run_mode",
    "source_commit",
    "reviewed_commit",
    "primary_doc",
    "pages",
    "indexes",
    "route_index",
    "route_dependencies",
    "source_map",
    "doc_hashes",
    "index_hashes",
    "content_hash",
    "resolutions",
}
SEARCH_HEADINGS = ("시작 위치", "검색법", "검증 위치", "근거")


def _source_exists(root: Path, commit: str, source: str) -> bool:
    return source == "." or git_path_is_safe_at_commit(root, commit, source)


def _validate_route_documents(
    root: Path,
    routes: list[dict],
    dependencies: dict[str, dict],
    source_commit: str,
    reviewed_commit: str,
) -> list[str]:
    errors: list[str] = []
    for route in routes:
        route_path = str(route["route_path"])
        markdown = (root / route_path).read_text(encoding="utf-8")
        route_type = route["type"]
        required = ("근거",) if route_type == "guide" else SEARCH_HEADINGS
        for heading in required:
            sections = h2_sections(markdown, heading)
            if len(sections) != 1:
                errors.append(f"{route_path}: requires exactly one ## {heading} section")
            elif (
                route_type == "search"
                and heading in {"검색법", "검증 위치"}
                and not any(
                    line.strip()
                    for _, line, _, _ in visible_line_spans(sections[0])
                )
            ):
                errors.append(f"{route_path}: ## {heading} must not be empty")

        scope, scope_errors = route_source_links(route_path, markdown)
        errors.extend(scope_errors)
        if set(dependencies.get(route_path, {}).get("source_paths", [])) != scope:
            errors.append(f"{route_path}: route dependency scope is stale")

        evidence_links, evidence_errors = canonical_section_links(markdown, "근거")
        errors.extend(f"{route_path}: {error}" for error in evidence_errors)
        for target in evidence_links:
            source = repo_relative_link_path(route_path, target)
            if source is None:
                errors.append(f"{route_path}: evidence link escapes repository: {target}")
            elif source != "." and not is_context_relevant_path(source):
                errors.append(f"{route_path}: evidence source is excluded: {source}")
            elif not _source_exists(root, source_commit, source):
                errors.append(
                    f"{route_path}: evidence source does not exist at source_commit: {source}"
                )

        code_terms = list(route.get("code_terms", []))
        if not code_terms:
            continue
        member_paths = list(dependencies.get(route_path, {}).get("member_paths", []))
        try:
            texts = git_show_many(root, reviewed_commit, member_paths)
        except ValueError as error:
            errors.append(f"{route_path}: {error}")
            texts = {}
        for term in code_terms:
            if not code_identifier_present(str(term), texts):
                errors.append(
                    f"{route_path}: code_term not found in reviewed route scope: {term}"
                )
    return errors


def _validate_indexes(root: Path, docs: list[str]) -> list[str]:
    rendered, errors = render_context_indexes(root, DEFAULT_DOC, docs)
    if errors or rendered is None:
        return errors
    if DEFAULT_DOC not in rendered:
        markdown = (root / DEFAULT_DOC).read_text(encoding="utf-8")
        spans, marker_errors = visible_marker_spans(
            markdown, INDEX_START_MARKER, INDEX_END_MARKER
        )
        if spans or marker_errors:
            errors.append(
                f"{DEFAULT_DOC}: single-page mode must not contain a generated context index"
            )
    for rel, expected in rendered.items():
        markdown = (root / rel).read_text(encoding="utf-8")
        if rel == DEFAULT_DOC and len(h2_sections(markdown, "컨텍스트 인덱스")) != 1:
            errors.append(
                f"{DEFAULT_DOC}: multi-page home requires exactly one "
                "## 컨텍스트 인덱스 heading"
            )
        actual, marker_errors = extract_context_index(markdown)
        errors.extend(f"{rel}: {error}" for error in marker_errors)
        if actual is not None and actual != expected:
            errors.append(f"{rel}: generated context index is stale")
    return errors


def _validate_document_content(
    root: Path,
    docs: list[str],
    source_commit: str | None,
    *,
    managed_docs: list[str] | None = None,
) -> list[str]:
    errors: list[str] = []
    managed = set(docs if managed_docs is None else managed_docs)
    for rel in docs:
        path = root / rel
        if path.is_symlink() or not path.is_file():
            errors.append(f"{rel}: context document must be a regular file")
            continue
        markdown = path.read_text(encoding="utf-8")
        errors.extend(
            f"{rel}: {reason} is not allowed"
            for reason in unsafe_text_reasons(markdown)
        )
        for target in markdown_link_targets(markdown):
            scheme = unsafe_link_scheme(target)
            if scheme:
                errors.append(f"{rel}: unsafe link scheme is not allowed: {scheme}")
                continue
            if is_private_url_target(target):
                errors.append(f"{rel}: private URL is not allowed")
                continue
            if is_external_link_target(target):
                continue
            source = repo_relative_link_path(rel, target)
            if source is None:
                errors.append(f"{rel}: Markdown link escapes the repository")
                continue
            if is_generated_doc_path(source):
                if source not in managed:
                    errors.append(f"{rel}: link targets an unmanaged context path: {source}")
                continue
            if source != "." and not is_context_relevant_path(source):
                errors.append(f"{rel}: local link target is excluded: {source}")
                continue
            parent = symlink_parent(root, source)
            if parent or (root / source).is_symlink():
                errors.append(f"{rel}: local link must not traverse a symlink: {source}")
                continue
            if source_commit and not _source_exists(root, source_commit, source):
                errors.append(
                    f"{rel}: local link target is absent or unsafe at source_commit: {source}"
                )
    return errors


def _metadata_envelope(
    root: Path, metadata: dict
) -> tuple[list[str], str | None, str | None]:
    errors: list[str] = []
    stack: list[object] = [metadata]
    while stack:
        value = stack.pop()
        if isinstance(value, dict):
            stack.extend(value.values())
        elif isinstance(value, list):
            stack.extend(value)
        elif isinstance(value, str) and unsafe_text_reasons(value):
            errors.append("metadata contains unsafe text")
            break
    missing = sorted(METADATA_FIELDS - set(metadata))
    extra = sorted(set(metadata) - METADATA_FIELDS)
    if missing or extra:
        errors.append(f"metadata fields mismatch; missing={missing}; extra={extra}")

    expected_scalars = {
        "generator": GENERATOR,
        "generator_version": GENERATOR_VERSION,
        "schema_version": SCHEMA_VERSION,
        "inventory_version": INVENTORY_VERSION,
        "primary_doc": DEFAULT_DOC,
    }
    for field, expected in expected_scalars.items():
        if metadata.get(field) != expected:
            errors.append(f"metadata {field} must be {expected!r}")
    if metadata.get("run_mode") not in {"init", "update"}:
        errors.append("metadata run_mode must be init or update")
    if not is_utc_millisecond_timestamp(metadata.get("updated_at")):
        errors.append("metadata updated_at must be a UTC millisecond timestamp")

    source_ref = metadata.get("source_commit")
    reviewed_ref = metadata.get("reviewed_commit")
    source_commit = (
        canonical_commit_oid(root, source_ref) if isinstance(source_ref, str) else None
    )
    reviewed_commit = (
        canonical_commit_oid(root, reviewed_ref)
        if isinstance(reviewed_ref, str)
        else None
    )
    head, _ = git_head(root)
    if source_commit is None:
        errors.append("metadata source_commit must be a canonical full commit ID")
    if reviewed_commit is None:
        errors.append("metadata reviewed_commit must be a canonical full commit ID")
    if source_commit and reviewed_commit and not git_commit_is_ancestor(
        root, source_commit, reviewed_commit
    ):
        errors.append("metadata source_commit must be an ancestor of reviewed_commit")
    if reviewed_commit and head and not git_commit_is_ancestor(root, reviewed_commit, head):
        errors.append("metadata reviewed_commit must be an ancestor of HEAD")
    return errors, source_commit, reviewed_commit


def validate_lookup_projection(root: Path, metadata: dict) -> tuple[dict | None, list[str]]:
    errors, source_commit, reviewed_commit = _metadata_envelope(root, metadata)
    docs = discover_docs(root, DEFAULT_DOC)
    inventory = wiki_inventory(docs, DEFAULT_DOC)
    errors.extend(inventory["errors"])
    pages = list(inventory["pages"])
    indexes = list(inventory["indexes"])
    routes, route_errors = build_route_index(root, DEFAULT_DOC, pages)
    errors.extend(route_errors)
    if errors or source_commit is None or reviewed_commit is None:
        return None, errors

    expected = {
        "pages": pages,
        "indexes": indexes,
        "route_index": routes,
        "doc_hashes": page_content_hashes(root, pages),
        "index_hashes": page_content_hashes(root, indexes),
        "content_hash": docs_content_hash(root, docs),
    }
    for field, value in expected.items():
        if metadata.get(field) != value:
            errors.append(f"metadata {field} is stale or invalid")

    recorded_dependencies = metadata.get("route_dependencies")
    recorded_source_map = metadata.get("source_map")
    if not isinstance(recorded_dependencies, dict) or not isinstance(
        recorded_source_map, dict
    ):
        errors.append("metadata route dependencies are missing")
        recorded_dependencies = {}
        recorded_source_map = {}
    route_paths = {route["route_path"] for route in routes}
    if set(recorded_dependencies) != route_paths or set(recorded_source_map) != route_paths:
        errors.append("metadata route dependency paths are stale or invalid")
    for route in routes:
        route_path = route["route_path"]
        markdown = (root / route_path).read_text(encoding="utf-8")
        source_paths, scope_errors = route_source_links(route_path, markdown)
        errors.extend(scope_errors)
        dependency = recorded_dependencies.get(route_path)
        if not isinstance(dependency, dict):
            continue
        expected_sources = sorted(source_paths)
        expected_dependencies = list(expected_sources)
        context_path = route.get("context_path")
        if isinstance(context_path, str) and context_path:
            expected_dependencies.append(context_path)
        if dependency.get("source_paths") != expected_sources:
            errors.append(f"{route_path}: recorded source scope is stale")
        if dependency.get("dependency_paths") != sorted(set(expected_dependencies)):
            errors.append(f"{route_path}: recorded dependency scope is stale")
        if recorded_source_map.get(route_path) != expected_sources:
            errors.append(f"{route_path}: source map is stale")

    resolutions = metadata_resolutions(metadata)
    by_id = {entry["id"]: entry for entry in resolutions}
    for route in routes:
        entry = by_id.get(f"route:{route['route_id']}")
        if not entry or entry.get("resolution") != route["type"] or entry.get(
            "target_path"
        ) != route["route_path"]:
            errors.append(f"{route['route_path']}: route resolution is stale or invalid")

    home_fields = parse_frontmatter((root / DEFAULT_DOC).read_text(encoding="utf-8"))
    if home_fields.get("generated_by") != GENERATOR:
        errors.append(f"{DEFAULT_DOC}: generated_by must be {GENERATOR}")
    if home_fields.get("source_commit") != source_commit:
        errors.append(f"{DEFAULT_DOC}: source_commit must match metadata")
    expected_mode = "multi-page" if any(page != DEFAULT_DOC for page in pages) else "single-page"
    if home_fields.get("mode") != expected_mode:
        errors.append(f"{DEFAULT_DOC}: mode must be {expected_mode}")
    errors.extend(_validate_indexes(root, docs))
    errors.extend(
        _validate_document_content(
            root,
            [DEFAULT_DOC, *indexes],
            source_commit,
            managed_docs=docs,
        )
    )
    if errors:
        return None, errors
    return {
        "docs": docs,
        "routes": routes,
        "dependencies": recorded_dependencies,
        "source_commit": source_commit,
        "reviewed_commit": reviewed_commit,
    }, []


def validate_lookup_routes(
    root: Path, projection: dict, routes: list[dict]
) -> tuple[dict[str, dict] | None, list[str]]:
    if not routes:
        return {}, []
    dependencies, errors = route_dependency_records(
        root, projection["reviewed_commit"], routes
    )
    recorded = projection["dependencies"]
    public = public_route_dependencies(dependencies)
    for route in routes:
        route_path = route["route_path"]
        if public.get(route_path) != recorded.get(route_path):
            errors.append(f"{route_path}: recorded route dependency is stale")
    errors.extend(
        _validate_route_documents(
            root,
            routes,
            dependencies,
            projection["source_commit"],
            projection["reviewed_commit"],
        )
    )
    errors.extend(
        _validate_document_content(
            root,
            [route["route_path"] for route in routes],
            projection["source_commit"],
            managed_docs=projection["docs"],
        )
    )
    return (None, errors) if errors else (dependencies, [])


def _validate_agent_reference(root: Path) -> list[str]:
    errors: list[str] = []
    existing = 0
    for name in ("AGENTS.md", "CLAUDE.md"):
        path = root / name
        if path.is_symlink():
            errors.append(f"{name}: must not be a symlink")
            continue
        if not path.exists():
            continue
        if not path.is_file():
            errors.append(f"{name}: must be a regular file")
            continue
        existing += 1
        sections = marked_sections(path.read_text(encoding="utf-8"))
        if len(sections) != 1:
            errors.append(f"{name}: must contain exactly one project-context section")
            continue
        if not is_semantically_current_section(sections[0]):
            errors.append(f"{name}: managed project-context section is stale")
    if not existing:
        errors.append("AGENTS.md or CLAUDE.md must exist with one project-context section")
    return errors


def _validate_metadata(
    root: Path,
    metadata: dict,
    docs: list[str],
    pages: list[str],
    indexes: list[str],
    routes: list[dict],
) -> list[str]:
    errors, source_commit, reviewed_commit = _metadata_envelope(root, metadata)
    if not source_commit or not reviewed_commit:
        return errors

    dependencies, dependency_errors = route_dependency_records(
        root, reviewed_commit, routes
    )
    errors.extend(dependency_errors)
    candidates, candidate_dependencies, candidate_errors = _inventory_candidates(
        root, reviewed_commit, routes
    )
    errors.extend(candidate_errors)
    if candidate_dependencies != dependencies:
        errors.append("internal route dependency inventory is inconsistent")
    try:
        resolutions = validate_resolutions(
            candidates,
            routes,
            dependencies,
            metadata.get("resolutions"),
        )
    except ValueError as error:
        errors.append(str(error))
        resolutions = None

    source_map = {
        route["route_path"]: dependencies.get(route["route_path"], {}).get(
            "source_paths", []
        )
        for route in routes
    }
    expected = {
        "pages": pages,
        "indexes": indexes,
        "route_index": routes,
        "route_dependencies": public_route_dependencies(dependencies),
        "source_map": source_map,
        "doc_hashes": page_content_hashes(root, pages),
        "index_hashes": page_content_hashes(root, indexes),
        "content_hash": docs_content_hash(root, docs),
    }
    if resolutions is not None:
        expected["resolutions"] = resolutions
    for field, value in expected.items():
        if metadata.get(field) != value:
            errors.append(f"metadata {field} is stale or invalid")

    home_fields = parse_frontmatter(
        (root / DEFAULT_DOC).read_text(encoding="utf-8")
    )
    if home_fields.get("generated_by") != GENERATOR:
        errors.append(f"{DEFAULT_DOC}: generated_by must be {GENERATOR}")
    if home_fields.get("source_commit") != source_commit:
        errors.append(f"{DEFAULT_DOC}: source_commit must match metadata")
    if not is_utc_millisecond_timestamp(home_fields.get("updated_at")):
        errors.append(f"{DEFAULT_DOC}: updated_at must be a UTC millisecond timestamp")
    expected_mode = "multi-page" if any(page != DEFAULT_DOC for page in pages) else "single-page"
    if home_fields.get("mode") != expected_mode:
        errors.append(f"{DEFAULT_DOC}: mode must be {expected_mode}")

    errors.extend(
        _validate_route_documents(
            root,
            routes,
            dependencies,
            source_commit,
            reviewed_commit,
        )
    )
    return errors


def validate(
    root: Path,
    doc_rel: str = DEFAULT_DOC,
    *,
    metadata_override: dict | None = None,
    allow_temp_plan: bool = False,
) -> tuple[int, list[str], list[str]]:
    root = root.resolve()
    errors: list[str] = []
    warnings: list[str] = []
    if Path(doc_rel).as_posix() != DEFAULT_DOC:
        return 1, [f"primary context document must be {DEFAULT_DOC}"], warnings
    try:
        require_git_repository(root)
        for managed in (DEFAULT_DOC, DEFAULT_METADATA, DEFAULT_TEMP_PLAN):
            parent = symlink_parent(root, managed)
            if parent:
                raise ValueError(f"managed path parent must not be a symlink: {parent}")
        symlinks = context_tree_symlinks(root, "docs/project-context")
        if symlinks:
            errors.append("context tree must not contain symlinks: " + ", ".join(symlinks))
        for legacy in (LEGACY_TEMP_PLAN, LEGACY_HISTORY):
            if (root / legacy).exists() or (root / legacy).is_symlink():
                errors.append(f"legacy project-context artifact must be removed: {legacy}")
        plan_path = root / DEFAULT_TEMP_PLAN
        if not allow_temp_plan and (plan_path.exists() or plan_path.is_symlink()):
            errors.append(f"temporary plan must be finalized or removed: {DEFAULT_TEMP_PLAN}")

        docs = discover_docs(root, DEFAULT_DOC)
        inventory = wiki_inventory(docs, DEFAULT_DOC)
        errors.extend(inventory["errors"])
        pages = list(inventory["pages"])
        indexes = list(inventory["indexes"])
        routes, route_errors = build_route_index(root, DEFAULT_DOC, pages)
        errors.extend(route_errors)
        home_fields = parse_frontmatter(
            (root / DEFAULT_DOC).read_text(encoding="utf-8")
        )
        source_ref = home_fields.get("source_commit")
        document_source_commit = (
            canonical_commit_oid(root, source_ref)
            if isinstance(source_ref, str)
            else None
        )
        errors.extend(_validate_document_content(root, docs, document_source_commit))
        errors.extend(_validate_indexes(root, docs))
        errors.extend(_validate_agent_reference(root))
        dirty_source_paths = [
            path
            for path in git_worktree_change_paths(root)
            if is_context_relevant_path(path) and not is_generated_doc_path(path)
        ]
        warnings.extend(
            f"uncommitted source is excluded from the pinned review: {path}"
            for path in dirty_source_paths
        )
        context_paths = [*docs, DEFAULT_METADATA, "AGENTS.md", "CLAUDE.md"]
        ignored_context = git_ignored_paths(
            root,
            [
                path
                for path in context_paths
                if not (root / path).is_symlink() and (root / path).is_file()
            ],
        )
        if ignored_context:
            warnings.append(
                "local-only project context is ignored by Git: "
                + ", ".join(ignored_context)
            )

        metadata = metadata_override
        if metadata is None:
            metadata = read_json(root / DEFAULT_METADATA)
        if not isinstance(metadata, dict):
            errors.append(f"missing or invalid metadata: {DEFAULT_METADATA}")
        elif not route_errors and not inventory["errors"]:
            errors.extend(
                _validate_metadata(root, metadata, docs, pages, indexes, routes)
            )
    except (OSError, ValueError) as error:
        errors.append(str(error))
    return (1 if errors else 0), list(dict.fromkeys(errors)), warnings


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate project-context schema v3")
    parser.add_argument("root", nargs="?", default=".")
    parser.add_argument("--doc", default=DEFAULT_DOC)
    args = parser.parse_args()
    code, errors, warnings = validate(Path(args.root), args.doc)
    for warning in warnings:
        print(f"WARNING: {warning}")
    for error in errors:
        print(f"ERROR: {error}")
    if not code:
        print("project-context validation passed")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
