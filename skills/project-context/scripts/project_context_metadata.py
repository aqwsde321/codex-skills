from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from project_context_contract import (
    GENERATOR,
    GENERATOR_VERSION,
    INVENTORY_VERSION,
    SCHEMA_VERSION,
)
from project_context_index import build_route_index, parse_frontmatter, wiki_inventory
from project_context_plan import public_route_dependencies
from project_context_repository import (
    DEFAULT_DOC,
    DEFAULT_METADATA,
    discover_docs,
    docs_content_hash,
    git_commit_is_ancestor,
    page_content_hashes,
    read_json,
    safe_json_dumps,
)
from project_context_safety import (
    atomic_write_text,
    canonical_commit_oid,
    is_utc_millisecond_timestamp,
    require_expected_path,
    require_git_repository,
    require_regular_file_or_missing,
)


def utc_now() -> str:
    return (
        datetime.now(timezone.utc)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


def build_metadata_candidate(
    root: Path,
    *,
    reviewed_commit: str,
    run_mode: str,
    resolutions: list[dict[str, str]],
    dependencies: dict[str, dict],
) -> dict:
    require_git_repository(root)
    if run_mode not in {"init", "update"}:
        raise ValueError("run_mode must be init or update")
    docs = discover_docs(root, DEFAULT_DOC)
    inventory = wiki_inventory(docs, DEFAULT_DOC)
    if inventory["errors"]:
        raise ValueError("\n".join(inventory["errors"]))
    pages = list(inventory["pages"])
    indexes = list(inventory["indexes"])
    routes, route_errors = build_route_index(root, DEFAULT_DOC, pages)
    if route_errors:
        raise ValueError("\n".join(route_errors))
    home = root / DEFAULT_DOC
    if home.is_symlink() or not home.is_file():
        raise ValueError(f"primary context document must be a regular file: {DEFAULT_DOC}")
    home_fields = parse_frontmatter(home.read_text(encoding="utf-8"))
    source_ref = home_fields.get("source_commit")
    source_commit = (
        canonical_commit_oid(root, source_ref)
        if isinstance(source_ref, str)
        else None
    )
    if source_commit is None:
        raise ValueError("home source_commit must be a canonical full commit ID")
    reviewed = canonical_commit_oid(root, reviewed_commit)
    if reviewed is None:
        raise ValueError("reviewed_commit must be a canonical full commit ID")
    if not git_commit_is_ancestor(root, source_commit, reviewed):
        raise ValueError("source_commit must be an ancestor of reviewed_commit")
    source_map = {
        route["route_path"]: list(
            dependencies.get(route["route_path"], {}).get("source_paths", [])
        )
        for route in routes
    }
    return {
        "generator": GENERATOR,
        "generator_version": GENERATOR_VERSION,
        "schema_version": SCHEMA_VERSION,
        "inventory_version": INVENTORY_VERSION,
        "updated_at": utc_now(),
        "run_mode": run_mode,
        "source_commit": source_commit,
        "reviewed_commit": reviewed,
        "primary_doc": DEFAULT_DOC,
        "pages": pages,
        "indexes": indexes,
        "route_index": routes,
        "route_dependencies": public_route_dependencies(dependencies),
        "source_map": source_map,
        "doc_hashes": page_content_hashes(root, pages),
        "index_hashes": page_content_hashes(root, indexes),
        "content_hash": docs_content_hash(root, docs),
        "resolutions": resolutions,
    }


def write_metadata(root: Path, candidate: dict) -> bool:
    require_expected_path("metadata path", DEFAULT_METADATA, DEFAULT_METADATA)
    require_regular_file_or_missing(root, DEFAULT_METADATA, "metadata path")
    previous = read_json(root / DEFAULT_METADATA)
    changed = (
        not isinstance(previous, dict)
        or set(previous) != set(candidate)
        or not is_utc_millisecond_timestamp(previous.get("updated_at"))
        or previous.get("run_mode") not in {"init", "update"}
        or any(
            previous.get(key) != value
            for key, value in candidate.items()
            if key not in {"updated_at", "run_mode"}
        )
    )
    if changed:
        atomic_write_text(root / DEFAULT_METADATA, safe_json_dumps(candidate) + "\n")
    return changed
