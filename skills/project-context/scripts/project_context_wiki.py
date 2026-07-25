from __future__ import annotations

import os
import re
from pathlib import Path
from urllib.parse import quote, unquote

from project_context_contract import SCHEMA_VERSION
from project_context_index import (
    CONCEPT_FIELD_LIMITS,
    INDEX_END_MARKER,
    INDEX_FIELD_LIMITS,
    INDEX_START_MARKER,
    new_area_index_markdown,
    parse_frontmatter,
    remove_context_index,
    render_context_indexes,
    replace_context_index,
    replace_or_insert_home_context_index,
    set_frontmatter_field,
    validate_entry_fields,
    wiki_inventory,
)
from project_context_markdown import (
    is_external_link_target as is_external_target,
    iter_inline_links,
)
from project_context_repository import (
    DEFAULT_DOC,
    DEFAULT_DOC_DIR,
    DEFAULT_METADATA,
    DEFAULT_TEMP_PLAN,
    discover_docs,
    is_generated_doc_path,
    read_json,
    read_source_commit_from_doc,
    read_text,
    snapshot_file_bytes,
)
from project_context_safety import (
    atomic_write_bytes,
    atomic_write_text,
    normalize_utc_millisecond_timestamp,
    require_expected_path,
    require_git_repository,
    require_regular_file_or_missing,
    resolve_commit_oid,
    symlink_parent,
)

def context_index_needs_sync(root: Path, doc_rel: str, docs: list[str]) -> bool:
    try:
        _, pending_writes = _prepare_context_index_sync(root, doc_rel, docs)
    except (OSError, ValueError):
        return True
    return bool(pending_writes)


def _split_link_suffix(target: str) -> tuple[str, str]:
    positions = [position for marker in ("#", "?") if (position := target.find(marker)) >= 0]
    if not positions:
        return target, ""
    split_at = min(positions)
    return target[:split_at], target[split_at:]


def _rewrite_migrated_links(
    root: Path,
    markdown: str,
    old_doc: str,
    new_doc: str,
    moves: dict[str, str],
) -> str:
    replacements: list[tuple[int, int, str]] = []
    old_dir = (root / old_doc).parent
    new_dir = (root / new_doc).parent
    for target, start, end in iter_inline_links(markdown):
        path_part, suffix = _split_link_suffix(target)
        if (
            not path_part
            or is_external_target(target)
            or path_part.startswith("/")
        ):
            continue
        old_target = (old_dir / unquote(path_part)).resolve()
        try:
            old_target_rel = old_target.relative_to(root).as_posix()
        except ValueError:
            continue
        next_target_rel = moves.get(old_target_rel, old_target_rel)
        if old_doc == new_doc and next_target_rel == old_target_rel:
            continue
        relative = Path(
            os.path.relpath(root / next_target_rel, start=new_dir)
        ).as_posix()
        replacements.append((start, end, quote(relative, safe="/:@") + suffix))

    result = markdown
    for start, end, replacement in reversed(replacements):
        result = result[:start] + replacement + result[end:]
    return result


def _ensure_index_markers(markdown: str, doc: str) -> str:
    start_count = markdown.count(INDEX_START_MARKER)
    end_count = markdown.count(INDEX_END_MARKER)
    if start_count == end_count == 1:
        return markdown
    if start_count or end_count:
        raise ValueError(f"{doc}: context index must have exactly one start and end marker")
    block = f"{INDEX_START_MARKER}\n{INDEX_END_MARKER}"
    evidence = re.search(r"(?m)^##\s+근거\s*$", markdown)
    if evidence:
        return markdown[: evidence.start()].rstrip() + f"\n\n{block}\n\n" + markdown[evidence.start() :]
    return markdown.rstrip() + f"\n\n{block}\n"


def _validate_migration_fields(
    documents: dict[str, str],
    concepts: list[str],
    indexes: list[str],
) -> list[str]:
    errors: list[str] = []
    for doc, limits in [
        *((concept, CONCEPT_FIELD_LIMITS) for concept in concepts),
        *((index, INDEX_FIELD_LIMITS) for index in indexes),
    ]:
        _, field_errors = validate_entry_fields(
            doc, parse_frontmatter(documents[doc]), limits
        )
        errors.extend(field_errors)
    return errors


def _resolve_migration_commit_oid(root: Path, value: object) -> str | None:
    if (
        not isinstance(value, str)
        or re.fullmatch(r"[0-9a-fA-F]{7,64}", value.strip()) is None
    ):
        return None
    return resolve_commit_oid(root, value.strip())


def _migration_source_commit(
    root: Path,
    doc_rel: str,
    metadata: dict,
) -> str:
    for candidate in (
        metadata.get("source_commit"),
        read_source_commit_from_doc(root, doc_rel),
    ):
        resolved = _resolve_migration_commit_oid(root, candidate)
        if resolved:
            return resolved
    raise ValueError(
        "migration requires a resolvable full or abbreviated source_commit "
        "in metadata or primary frontmatter"
    )


def _migration_updated_at(root: Path, doc_rel: str) -> str:
    fields = parse_frontmatter(read_text(root / doc_rel))
    normalized = normalize_utc_millisecond_timestamp(fields.get("updated_at"))
    if normalized is None:
        raise ValueError(
            f"{doc_rel}: migration requires an ISO-8601 updated_at with timezone"
        )
    return normalized


def _prepare_wiki_migration(root: Path, doc_rel: str) -> tuple[dict, dict[str, str]]:
    require_git_repository(root)
    require_expected_path("primary context document", doc_rel, DEFAULT_DOC)
    docs = [doc for doc in discover_docs(root, doc_rel) if doc != DEFAULT_TEMP_PLAN]
    metadata_path = root / DEFAULT_METADATA
    metadata = read_json(metadata_path)
    if metadata_path.exists() and metadata is None:
        raise ValueError(
            f"invalid migration metadata; repair or remove {DEFAULT_METADATA}"
        )
    metadata = metadata or {}
    migration_source_commit = _migration_source_commit(root, doc_rel, metadata)
    migration_updated_at = _migration_updated_at(root, doc_rel)
    source_schema_version = metadata.get("schema_version", 1)
    if source_schema_version not in {1, SCHEMA_VERSION}:
        raise ValueError(
            f"unsupported project-context schema_version: {source_schema_version}"
        )
    inventory = wiki_inventory(docs, doc_rel, require_indexes=False)
    errors = [
        error
        for error in inventory["errors"]
        if "legacy flat page must be migrated" not in error
    ]
    moves: dict[str, str] = {}
    for flat_doc in inventory["flat_pages"]:
        stem = Path(flat_doc).stem
        destination = f"{DEFAULT_DOC_DIR}/{stem}/overview.md"
        destination_path = root / destination
        if destination in docs or destination_path.exists() or destination_path.is_symlink():
            errors.append(f"{flat_doc}: migration destination already exists: {destination}")
        moves[flat_doc] = destination

    future_concepts = sorted([*inventory["concepts"], *moves.values()])
    future_indexes = sorted(
        {
            f"{DEFAULT_DOC_DIR}/{Path(concept).parent.name}/index.md"
            for concept in future_concepts
        }
    )
    existing_indexes = set(inventory["indexes"])
    empty_indexes = sorted(existing_indexes - set(future_indexes))
    for index in empty_indexes:
        errors.append(f"{index}: empty area index is not allowed")
    if errors:
        raise ValueError("\n".join(errors))

    documents: dict[str, str] = {}
    source_docs = [doc_rel, *inventory["concepts"], *inventory["flat_pages"], *inventory["indexes"]]
    for old_doc in source_docs:
        path = root / old_doc
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"context document must be a regular file: {old_doc}")
        new_doc = moves.get(old_doc, old_doc)
        markdown = _rewrite_migrated_links(
            root, read_text(path), old_doc, new_doc, moves
        )
        if new_doc in future_concepts and not parse_frontmatter(markdown).get("type"):
            markdown = set_frontmatter_field(markdown, "type", "concept")
        if new_doc == doc_rel:
            markdown = set_frontmatter_field(
                markdown, "source_commit", migration_source_commit
            )
            markdown = set_frontmatter_field(
                markdown, "updated_at", migration_updated_at
            )
            markdown = set_frontmatter_field(
                markdown, "mode", "multi-page" if future_concepts else "single-page"
            )
            if future_concepts:
                markdown = _ensure_index_markers(markdown, new_doc)
        elif new_doc in future_indexes:
            markdown = set_frontmatter_field(
                markdown, "generated_by", "project-context-index"
            )
            markdown = _ensure_index_markers(markdown, new_doc)
        documents[new_doc] = markdown

    created_indexes = sorted(set(future_indexes) - existing_indexes)
    for index_doc in created_indexes:
        area = Path(index_doc).parent.name
        documents[index_doc] = new_area_index_markdown(area)

    field_errors = _validate_migration_fields(
        documents, future_concepts, future_indexes
    )
    if field_errors:
        raise ValueError("\n".join(field_errors))

    plan = {
        "from_schema_version": source_schema_version,
        "to_schema_version": SCHEMA_VERSION,
        "moves": moves,
        "created_indexes": created_indexes,
        "updated_docs": sorted(documents),
        "pages": [doc_rel, *future_concepts],
        "indexes": future_indexes,
    }
    return plan, documents


def build_wiki_migration(root: Path, doc_rel: str) -> dict:
    plan, _ = _prepare_wiki_migration(root, doc_rel)
    return plan

def _prepare_context_index_sync(
    root: Path,
    doc_rel: str,
    docs: list[str] | None = None,
) -> tuple[dict, dict[str, str]]:
    require_git_repository(root)
    require_expected_path("primary context document", doc_rel, DEFAULT_DOC)
    doc_path = root / doc_rel
    if doc_path.is_symlink() or not doc_path.is_file():
        raise ValueError(f"primary context document must be a regular file: {doc_rel}")
    current_docs = docs if docs is not None else discover_docs(root, doc_rel)
    current_docs = [doc for doc in current_docs if doc != DEFAULT_TEMP_PLAN]
    inventory = wiki_inventory(current_docs, doc_rel, require_indexes=False)
    if inventory["errors"]:
        raise ValueError("\n".join(inventory["errors"]))
    concepts = list(inventory["concepts"])
    documents = {
        concept: read_text(root / concept)
        for concept in concepts
    }
    field_errors = _validate_migration_fields(documents, concepts, [])
    if field_errors:
        raise ValueError("\n".join(field_errors))

    created_documents: dict[str, str] = {}
    for index_doc in inventory["expected_indexes"]:
        index_path = root / index_doc
        if index_doc in inventory["indexes"]:
            continue
        parent_symlink = symlink_parent(root, index_doc)
        if parent_symlink:
            raise ValueError(
                f"area index parent must not be a symlink: {parent_symlink}"
            )
        if index_path.exists() or index_path.is_symlink():
            raise ValueError(
                f"area index must be a regular file or absent: {index_doc}"
            )
        created_documents[index_doc] = new_area_index_markdown(
            Path(index_doc).parent.name
        )

    future_docs = sorted(set(current_docs) | set(created_documents))
    rendered_indexes, errors = render_context_indexes(
        root,
        doc_rel,
        future_docs,
        markdown_overrides=created_documents,
    )
    if errors or rendered_indexes is None:
        raise ValueError("\n".join(errors))
    if not rendered_indexes:
        current_markdown = read_text(doc_path)
        next_markdown, changed = remove_context_index(current_markdown)
        pending_writes = {doc_rel: next_markdown} if changed else {}
        return {
            "changed": changed,
            "skipped": not changed,
            "reason": "wiki has no concept pages",
            "doc": doc_rel,
            "changed_docs": [doc_rel] if changed else [],
            "created_indexes": [],
            "indexes": 0,
        }, pending_writes

    pending_writes: dict[str, str] = {}
    for index_doc, rendered_index in rendered_indexes.items():
        index_path = root / index_doc
        current_markdown = created_documents.get(index_doc)
        if current_markdown is None and (
            index_path.is_symlink() or not index_path.is_file()
        ):
            raise ValueError(f"index document must be a regular file: {index_doc}")
        current_markdown = current_markdown or read_text(index_path)
        replace_index = (
            replace_or_insert_home_context_index
            if index_doc == doc_rel
            else replace_context_index
        )
        next_markdown, changed = replace_index(current_markdown, rendered_index)
        if changed:
            pending_writes[index_doc] = next_markdown
    created_indexes = sorted(created_documents)
    return {
        "changed": bool(created_indexes or pending_writes),
        "skipped": False,
        "doc": doc_rel,
        "changed_docs": sorted(set(created_indexes) | set(pending_writes)),
        "created_indexes": created_indexes,
        "indexes": len(rendered_indexes) - 1,
    }, pending_writes


def _restore_context_writes(
    root: Path,
    originals: dict[str, bytes | None],
    label: str = "context index path",
) -> None:
    for doc in sorted(originals, reverse=True):
        path = root / doc
        original = originals[doc]
        require_regular_file_or_missing(root, doc, label)
        if original is None:
            path.unlink(missing_ok=True)
        else:
            atomic_write_bytes(path, original)


def _snapshot_migration_state(
    root: Path,
    paths: list[str],
) -> tuple[dict[str, bytes | None], list[str]]:
    originals: dict[str, bytes | None] = {}
    created_parent_dirs: set[str] = set()
    for rel_path in paths:
        if not is_generated_doc_path(rel_path):
            raise ValueError(f"migration path is outside managed docs: {rel_path}")
        require_regular_file_or_missing(root, rel_path, "migration path")
        originals[rel_path] = snapshot_file_bytes(root / rel_path)
        for parent in Path(rel_path).parents:
            parent_rel = parent.as_posix()
            if not parent_rel.startswith(f"{DEFAULT_DOC_DIR}/"):
                continue
            parent_path = root / parent
            if not parent_path.exists() and not parent_path.is_symlink():
                created_parent_dirs.add(parent_rel)
    return originals, sorted(created_parent_dirs)


def _remove_created_context_directories(root: Path, directories: list[str]) -> None:
    for directory in sorted(
        directories,
        key=lambda item: (len(Path(item).parts), item),
        reverse=True,
    ):
        path = root / directory
        if path.exists():
            path.rmdir()


def _apply_context_writes(
    root: Path,
    pending_writes: dict[str, str],
    *,
    writer=atomic_write_text,
) -> dict[str, bytes | None]:
    originals: dict[str, bytes | None] = {}
    for doc in pending_writes:
        if doc != DEFAULT_DOC and not doc.startswith(f"{DEFAULT_DOC_DIR}/"):
            raise ValueError(f"context index path is outside managed docs: {doc}")
        require_regular_file_or_missing(root, doc, "context index path")
        originals[doc] = snapshot_file_bytes(root / doc)
    try:
        for doc, markdown in pending_writes.items():
            writer(root / doc, markdown)
    except BaseException:
        _restore_context_writes(root, originals)
        raise
    return originals


def sync_context_index(root: Path, doc_rel: str, *, writer=atomic_write_text) -> dict:
    result, pending_writes = _prepare_context_index_sync(root, doc_rel)
    docs = [
        doc
        for doc in discover_docs(root, doc_rel)
        if doc != DEFAULT_TEMP_PLAN
    ]
    _apply_context_writes(root, pending_writes, writer=writer)
    return result
