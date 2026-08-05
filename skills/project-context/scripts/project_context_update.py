#!/usr/bin/env python3
from __future__ import annotations

import os
import sys

if __name__ == "__main__" and not sys.flags.dont_write_bytecode:
    os.execv(sys.executable, [sys.executable, "-B", *sys.argv])

import argparse
import re
import stat
from pathlib import Path, PurePosixPath
from urllib.parse import quote


SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from project_context_agents import (  # noqa: E402
    prepare_worktree_agent_removals,
    shared_agent_files,
    shared_context_root,
)
from project_context_contract import SCHEMA_VERSION  # noqa: E402
from project_context_coverage import (  # noqa: E402
    committed_tree_paths,
    is_context_relevant_path,
)
from project_context_index import (  # noqa: E402
    AREA_INDEX_GENERATOR,
    area_index_for_route,
    build_route_index,
    lookup_routes,
    new_area_index_markdown,
    parse_frontmatter,
    remove_context_index,
    render_context_indexes,
    replace_context_index,
    replace_or_insert_home_context_index,
    set_frontmatter_field,
    wiki_inventory,
)
from project_context_metadata import (  # noqa: E402
    build_metadata_candidate,
    utc_now,
    write_metadata,
)
from project_context_plan import (  # noqa: E402
    build_plan,
    delete_plan,
    expand_candidate,
    load_plan,
    revalidate_plan,
    write_plan,
)
from project_context_repository import (  # noqa: E402
    DEFAULT_DOC,
    DEFAULT_DOC_DIR,
    DEFAULT_METADATA,
    DEFAULT_TEMP_PLAN,
    LEGACY_HISTORY,
    LEGACY_TEMP_PLAN,
    discover_docs,
    docs_content_hash,
    is_generated_doc_path,
    page_content_hashes,
    read_json,
    route_scope_status,
    safe_json_dumps,
)
from project_context_safety import (  # noqa: E402
    atomic_write_bytes,
    atomic_write_text,
    context_tree_symlinks,
    require_git_repository,
    require_regular_file_or_missing,
    run_git_bytes,
    symlink_parent,
)


def _snapshot(paths: list[Path]) -> dict[Path, bytes | None]:
    snapshots: dict[Path, bytes | None] = {}
    for path in paths:
        if path.is_symlink():
            raise ValueError(f"managed path must not be a symlink: {path}")
        if path.exists() and not path.is_file():
            raise ValueError(f"managed path must be a regular file: {path}")
        snapshots[path] = path.read_bytes() if path.is_file() else None
    return snapshots


def _regular_file_identity(path: Path) -> tuple[int, int, int, int, int]:
    value = path.lstat()
    if not stat.S_ISREG(value.st_mode):
        raise ValueError(f"managed path must be a regular file: {path}")
    return (
        value.st_dev,
        value.st_ino,
        value.st_mode,
        value.st_size,
        value.st_mtime_ns,
    )


def _require_unchanged_file(
    path: Path,
    identity: tuple[int, int, int, int, int],
    content: bytes,
    label: str,
) -> None:
    try:
        current_identity = _regular_file_identity(path)
        current_content = path.read_bytes()
    except OSError as error:
        raise ValueError(f"{label} changed during removal: {path}") from error
    if current_identity != identity or current_content != content:
        raise ValueError(f"{label} changed during removal: {path}")


def _restore(
    snapshots: dict[Path, bytes | None], owned: dict[Path, bytes | None]
) -> None:
    for path, content in snapshots.items():
        if path not in owned:
            continue
        expected = owned[path]
        if expected is None:
            if path.exists() or path.is_symlink():
                continue
        elif path.is_symlink() or not path.is_file() or path.read_bytes() != expected:
            continue
        if content is None:
            if path.is_file() and not path.is_symlink():
                path.unlink()
            continue
        atomic_write_bytes(path, content)


def _set_home_metadata(
    root: Path,
    *,
    head: str,
    multi_page: bool,
) -> str:
    path = root / DEFAULT_DOC
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"primary context document must be a regular file: {DEFAULT_DOC}")
    markdown = path.read_bytes().decode("utf-8")
    fields = parse_frontmatter(markdown)
    if not fields:
        raise ValueError("home must have YAML frontmatter")
    updated = set_frontmatter_field(markdown, "generated_by", "project-context")
    updated = set_frontmatter_field(
        updated, "mode", "multi-page" if multi_page else "single-page"
    )
    if fields.get("source_commit") != head:
        updated = set_frontmatter_field(updated, "source_commit", head)
        updated = set_frontmatter_field(updated, "updated_at", utc_now())
    if updated != markdown:
        atomic_write_text(path, updated)
    return updated


def _context_state(root: Path) -> tuple[list[str], str]:
    docs = discover_docs(root, DEFAULT_DOC)
    return docs, docs_content_hash(root, docs)


def _require_context_state(
    root: Path, expected_docs: list[str], expected_hash: str
) -> None:
    docs, content_hash = _context_state(root)
    if docs != expected_docs or content_hash != expected_hash:
        raise ValueError("project context changed during finalize; rerun plan --write")


def _require_head(root: Path, expected: str) -> None:
    actual = run_git_bytes(root, ["rev-parse", "HEAD"]).decode().strip()
    if actual != expected:
        raise ValueError("HEAD changed during finalize; rerun plan --write")


def _sync_indexes(
    root: Path, owned: dict[Path, bytes | None]
) -> tuple[dict, list[str], str]:
    docs = discover_docs(root, DEFAULT_DOC)
    inventory = wiki_inventory(docs, DEFAULT_DOC, require_indexes=False)
    if inventory["errors"]:
        raise ValueError("\n".join(inventory["errors"]))
    routes = list(inventory["routes"])
    current_indexes = set(inventory["indexes"])
    expected_indexes = {
        index
        for route in routes
        if (index := area_index_for_route(route)) is not None
    }
    changed_paths: list[str] = []
    for index in sorted(expected_indexes - current_indexes):
        area = Path(index).parent.name
        rendered = new_area_index_markdown(area)
        atomic_write_text(root / index, rendered)
        owned[root / index] = rendered.encode("utf-8")
        changed_paths.append(index)
    for index in sorted(current_indexes - expected_indexes):
        path = root / index
        fields = parse_frontmatter(path.read_bytes().decode("utf-8"))
        if fields.get("generated_by") != AREA_INDEX_GENERATOR:
            raise ValueError(f"refusing to remove an unmarked area index: {index}")
        path.unlink()
        owned[path] = None
        changed_paths.append(index)

    docs = discover_docs(root, DEFAULT_DOC)
    inventory = wiki_inventory(docs, DEFAULT_DOC)
    if inventory["errors"]:
        raise ValueError("\n".join(inventory["errors"]))
    routes = list(inventory["routes"])
    if not routes:
        home = root / DEFAULT_DOC
        markdown = home.read_bytes().decode("utf-8")
        updated, changed = remove_context_index(markdown)
        if changed:
            atomic_write_text(home, updated)
            owned[home] = updated.encode("utf-8")
            changed_paths.append(DEFAULT_DOC)
        state = _context_state(root)
        return {"changed_paths": sorted(set(changed_paths)), "indexes": []}, *state

    rendered, errors = render_context_indexes(root, DEFAULT_DOC, docs)
    if errors or rendered is None:
        raise ValueError("\n".join(errors))
    for rel, rendered_index in rendered.items():
        path = root / rel
        markdown = path.read_bytes().decode("utf-8")
        if rel == DEFAULT_DOC:
            updated, changed = replace_or_insert_home_context_index(
                markdown, rendered_index
            )
        else:
            updated, changed = replace_context_index(markdown, rendered_index)
        if changed:
            atomic_write_text(path, updated)
            owned[path] = updated.encode("utf-8")
            changed_paths.append(rel)
    state = _context_state(root)
    return (
        {
            "changed_paths": sorted(set(changed_paths)),
            "indexes": sorted(inventory["indexes"]),
        },
        *state,
    )


def finalize_context(root: Path) -> dict:
    from validate_project_context import validate

    require_git_repository(root)
    if shared_agent_files(root):
        raise ValueError(
            "project context writes are disabled in a shared worktree; use the canonical worktree"
        )
    plan = load_plan(root)
    if plan is None:
        raise ValueError(f"missing plan: {DEFAULT_TEMP_PLAN}; run plan --write")
    current, resolutions, dependencies = revalidate_plan(root, plan)
    baseline_docs, baseline_hash = _context_state(root)
    if baseline_hash != current["context_hash"]:
        raise ValueError("project context changed during finalize; rerun plan --write")
    route_paths = [route["route_path"] for route in current["routes"]]
    expected_indexes = {
        index
        for route_path in route_paths
        if route_path != DEFAULT_DOC
        if (index := area_index_for_route(route_path)) is not None
    }
    current_docs = discover_docs(root, DEFAULT_DOC)
    current_inventory = wiki_inventory(
        current_docs, DEFAULT_DOC, require_indexes=False
    )
    managed_paths = {
        root / DEFAULT_DOC,
        root / DEFAULT_METADATA,
        root / DEFAULT_TEMP_PLAN,
        *(root / path for path in current_inventory["indexes"]),
        *(root / path for path in expected_indexes),
    }
    snapshots = _snapshot(sorted(managed_paths, key=str))
    owned: dict[Path, bytes | None] = {}
    try:
        _require_head(root, current["head"])
        _require_context_state(root, baseline_docs, baseline_hash)
        expected_home = _set_home_metadata(
            root,
            head=current["head"],
            multi_page=bool(route_paths and route_paths != [DEFAULT_DOC]),
        )
        home_path = root / DEFAULT_DOC
        expected_home_bytes = expected_home.encode("utf-8")
        if snapshots[home_path] != expected_home_bytes:
            owned[home_path] = expected_home_bytes
        if home_path.read_bytes().decode("utf-8") != expected_home:
            raise ValueError("project context changed during finalize; rerun plan --write")
        sync, expected_docs, expected_hash = _sync_indexes(root, owned)
        _require_context_state(root, expected_docs, expected_hash)
        pages = list(
            wiki_inventory(discover_docs(root, DEFAULT_DOC), DEFAULT_DOC)["pages"]
        )
        routes, route_errors = build_route_index(root, DEFAULT_DOC, pages)
        if route_errors:
            raise ValueError("\n".join(route_errors))
        if [route["route_id"] for route in routes] != [
            route["route_id"] for route in current["routes"]
        ]:
            raise ValueError("route inventory changed during deterministic index sync")
        candidate = build_metadata_candidate(
            root,
            reviewed_commit=current["head"],
            run_mode=current["mode"],
            resolutions=resolutions,
            dependencies=dependencies,
        )
        code, messages, warnings = validate(
            root,
            metadata_override=candidate,
            allow_temp_plan=True,
        )
        if code:
            raise ValueError("candidate validation failed:\n" + "\n".join(messages))
        _require_head(root, current["head"])
        _require_context_state(root, expected_docs, expected_hash)
        plan_deleted = delete_plan(root)
        if plan_deleted:
            owned[root / DEFAULT_TEMP_PLAN] = None
        metadata_written = write_metadata(root, candidate)
        if metadata_written:
            owned[root / DEFAULT_METADATA] = (
                safe_json_dumps(candidate) + "\n"
            ).encode("utf-8")
        final_code, final_messages, final_warnings = validate(root)
        if final_code:
            raise ValueError(
                "final project-context validation failed:\n"
                + "\n".join(final_messages)
            )
        _require_head(root, current["head"])
        _require_context_state(root, expected_docs, expected_hash)
    except BaseException:
        _restore(snapshots, owned)
        raise
    inventory = wiki_inventory(discover_docs(root, DEFAULT_DOC), DEFAULT_DOC)
    route_count = sum(page != DEFAULT_DOC for page in inventory["pages"])
    index_count = len(inventory["indexes"])
    return {
        "metadata_written": metadata_written,
        "plan_deleted": plan_deleted,
        "index_sync": sync,
        "document_counts": {
            "home": int(DEFAULT_DOC in inventory["pages"]),
            "routes": route_count,
            "indexes": index_count,
            "documents": 1 + route_count + index_count,
        },
        "warnings": final_warnings,
    }


def _managed_removal_paths(root: Path) -> tuple[list[Path], list[Path], list[str]]:
    require_regular_file_or_missing(
        root, DEFAULT_DOC, "primary context document"
    )
    parent_symlink = symlink_parent(root, DEFAULT_DOC_DIR)
    if parent_symlink:
        raise ValueError(
            f"managed path parent must not be a symlink: {parent_symlink}"
        )
    directory = root / DEFAULT_DOC_DIR
    if directory.is_symlink():
        raise ValueError(f"managed path must not be a symlink: {DEFAULT_DOC_DIR}")
    if directory.exists() and not directory.is_dir():
        raise ValueError(f"managed path must be a directory: {DEFAULT_DOC_DIR}")
    known_auxiliary = {
        DEFAULT_METADATA,
        DEFAULT_TEMP_PLAN,
        LEGACY_TEMP_PLAN,
        LEGACY_HISTORY,
    }
    for rel in known_auxiliary:
        require_regular_file_or_missing(root, rel, rel)
    symlinks = context_tree_symlinks(root, DEFAULT_DOC_DIR)
    if symlinks:
        raise ValueError(
            "context document tree must not contain symlinks: "
            + ", ".join(symlinks)
        )

    removable = []
    home = root / DEFAULT_DOC
    if home.is_file():
        removable.append(home)
    preserved = []
    directories = []
    if directory.is_dir():
        for path in sorted(directory.rglob("*")):
            rel = path.relative_to(root).as_posix()
            if path.is_dir():
                if path.suffix.casefold() == ".md" or rel in known_auxiliary:
                    raise ValueError(f"managed path must be a regular file: {rel}")
                directories.append(path)
            elif not path.is_file():
                raise ValueError(f"managed path must be a regular file: {rel}")
            elif path.suffix.casefold() == ".md" or rel in known_auxiliary:
                removable.append(path)
            else:
                preserved.append(rel)
        directories.append(directory)
    directories = sorted(
        set(directories), key=lambda path: len(path.parts), reverse=True
    )
    return removable, directories, preserved


def remove_context(
    root: Path,
    *,
    write: bool = False,
    share_worktrees: bool = False,
) -> dict:
    root = root.resolve()
    require_git_repository(root)
    if shared_agent_files(root):
        raise ValueError(
            "project context removal must run from the canonical worktree"
        )
    removable, directories, preserved = _managed_removal_paths(root)
    all_agent_actions, worktree_reports = prepare_worktree_agent_removals(root)
    consumer_actions = [
        action for action in all_agent_actions if action["worktree"] != root
    ]
    requires_share = bool(consumer_actions)
    if write and requires_share and not share_worktrees:
        raise ValueError(
            "shared worktree markers exist; rerun remove --write --share-worktrees"
        )
    agent_actions = (
        all_agent_actions
        if share_worktrees
        else [action for action in all_agent_actions if action["worktree"] == root]
    )
    warnings = [
        f"{report['worktree']}: {report['reason']}"
        for report in worktree_reports
        if report.get("reason")
    ]
    result = {
        "written": write,
        "removed_paths": [],
        "marker_paths": [
            f"{action['worktree']}:{action['path'].name}"
            for action in agent_actions
        ],
        "preserved_paths": preserved,
        "requires_share_worktrees": requires_share,
        "worktrees": worktree_reports,
        "warnings": warnings,
    }
    if not write:
        result["delete_paths"] = [
            path.relative_to(root).as_posix() for path in removable
        ]
        return result

    managed_paths = [*removable, *(action["path"] for action in agent_actions)]
    snapshots = _snapshot(sorted(set(managed_paths), key=str))
    identities = {
        path: _regular_file_identity(path) for path in set(managed_paths)
    }
    owned: dict[Path, bytes | None] = {}
    try:
        for action in agent_actions:
            _require_unchanged_file(
                action["path"],
                identities[action["path"]],
                action["before"],
                "agent file",
            )
        for path in removable:
            _require_unchanged_file(
                path, identities[path], snapshots[path], "managed file"
            )
        for action in agent_actions:
            if action["after"] is None:
                _require_unchanged_file(
                    action["path"],
                    identities[action["path"]],
                    action["before"],
                    "agent file",
                )
                action["path"].unlink()
            else:
                atomic_write_bytes(
                    action["path"],
                    action["after"],
                    before_replace=lambda action=action: _require_unchanged_file(
                        action["path"],
                        identities[action["path"]],
                        action["before"],
                        "agent file",
                    ),
                )
            owned[action["path"]] = action["after"]
        remaining_actions, current_reports = prepare_worktree_agent_removals(root)
        initial_topology = {
            report["worktree"]: report["topology_state"]
            for report in worktree_reports
        }
        current_topology = {
            report["worktree"]: report["topology_state"]
            for report in current_reports
        }
        if remaining_actions or current_topology != initial_topology:
            raise ValueError("worktree marker topology changed during removal")
        for path in removable:
            _require_unchanged_file(
                path, identities[path], snapshots[path], "managed file"
            )
            path.unlink()
            owned[path] = None
        for directory in directories:
            if directory.is_dir() and not any(directory.iterdir()):
                directory.rmdir()
    except BaseException:
        _restore(snapshots, owned)
        raise

    result["removed_paths"] = [
        path.relative_to(root).as_posix() for path in removable
    ]
    return result


def _git_object_kind(root: Path, head: str, path: str) -> str | None:
    output = run_git_bytes(
        root,
        ["--literal-pathspecs", "ls-tree", "-d", "-z", head, "--", path],
    )
    if not output:
        output = run_git_bytes(
            root,
            ["--literal-pathspecs", "ls-tree", "-z", head, "--", path],
        )
    record = next((item for item in output.split(b"\0") if item), None)
    if record is None:
        return None
    meta = record.partition(b"\t")[0].decode("ascii", errors="replace").split()
    if len(meta) != 3 or meta[0] == "120000" or meta[1] == "commit":
        return None
    return "directory" if meta[1] == "tree" else "file"


def _direct_source_path(root: Path, query: str) -> dict | None:
    stripped = query.strip().strip("`'\"")
    candidates: list[str] = []
    if stripped and not any(character.isspace() for character in stripped):
        candidates.append(stripped)
    candidates.extend(match.strip() for match in re.findall(r"`([^`]+)`", query))
    candidates.extend(
        token.strip("'\"`()[]{}<>,;:!?")
        for token in query.split()
        if "/" in token or "." in token
    )
    candidates = list(dict.fromkeys(candidate for candidate in candidates if candidate))
    if not candidates:
        return None
    head = run_git_bytes(root, ["rev-parse", "HEAD"]).decode().strip()
    files = [
        path
        for path in committed_tree_paths(root, head)
        if is_context_relevant_path(path) and not is_generated_doc_path(path)
    ]
    directories = {
        parent.as_posix()
        for path in files
        for parent in Path(path).parents
        if parent.as_posix() not in {".", ""}
    }
    matches: set[str] = set()
    for candidate in candidates:
        if candidate in files or candidate in directories:
            matches.add(candidate)
        elif "/" not in candidate:
            matches.update(
                path
                for path in [*files, *directories]
                if Path(path).name == candidate
            )
    if len(matches) != 1:
        return None
    path = next(iter(matches))
    kind = _git_object_kind(root, head, path)
    if kind is None:
        return None
    current = root / path
    if (
        symlink_parent(root, path)
        or current.is_symlink()
        or (kind == "file" and not current.is_file())
        or (kind == "directory" and not current.is_dir())
    ):
        return None
    return {
        "mode": "path",
        "path": path,
        "path_kind": kind,
        "bypass_project_context": True,
    }


IMPACT_QUERY_RE = re.compile(
    r"(?i)(?:영향|파급|impact|affect(?:ed|s|ing)?|blast\s+radius)"
)


def _requests_impact_guide(query: str, path: str) -> bool:
    prose = query
    for path_form in sorted(
        {path, PurePosixPath(path).name}, key=len, reverse=True
    ):
        prose = prose.replace(path_form, " ")
    return IMPACT_QUERY_RE.search(prose) is not None


def _related_guide(
    route_index: list[dict], dependencies: dict[str, dict], path: str
) -> dict | None:
    matches: list[tuple[int, int, str, dict]] = []
    for route in route_index:
        if route.get("type") != "guide":
            continue
        scopes = dependencies.get(route["route_path"], {}).get(
            "source_paths", []
        )
        overlapping = [
            scope
            for scope in scopes
            if scope == "."
            or path == scope
            or path.startswith(f"{scope.rstrip('/')}/")
            or scope.startswith(f"{path.rstrip('/')}/")
        ]
        if not overlapping:
            continue
        matches.append(
            (
                int(path in overlapping),
                max(len(PurePosixPath(scope).parts) for scope in overlapping),
                route["route_id"],
                route,
            )
        )
    if not matches:
        return None
    best_score = max((exact, depth) for exact, depth, _, _ in matches)
    best = [
        route
        for exact, depth, _, route in matches
        if (exact, depth) == best_score
    ]
    return best[0] if len(best) == 1 else None


def _context_href(consumer_root: Path, context_root: Path, route_path: str) -> str:
    relative = Path(os.path.relpath(context_root / route_path, consumer_root)).as_posix()
    return quote(relative, safe="/._-")


def _safe_metadata_route(context_root: Path, route: object) -> bool:
    if not isinstance(route, dict):
        return False
    route_path = route.get("route_path")
    if not isinstance(route_path, str):
        return False
    if route_path == DEFAULT_DOC:
        valid_shape = (
            route.get("route_id") == "home"
            and route.get("type") == "guide"
            and route.get("area_path") is None
        )
    else:
        expected_area = area_index_for_route(route_path)
        valid_shape = expected_area is not None and route.get("area_path") == expected_area
    if not valid_shape or symlink_parent(context_root, route_path):
        return False
    path = context_root / route_path
    return bool(not path.is_symlink() and path.is_file())


def _safe_dependency_path(value: object) -> bool:
    if not isinstance(value, str) or not value or "\0" in value:
        return False
    path = PurePosixPath(value)
    return not path.is_absolute() and ".." not in path.parts and path.as_posix() == value


def _safe_metadata_dependencies(route_index: list[dict], value: object) -> bool:
    route_paths = {route["route_path"] for route in route_index}
    if not isinstance(value, dict) or set(value) != route_paths:
        return False
    for route_path, dependency in value.items():
        if not isinstance(route_path, str) or not isinstance(dependency, dict):
            return False
        source_paths = dependency.get("source_paths")
        dependency_paths = dependency.get("dependency_paths")
        if not isinstance(source_paths, list) or not isinstance(dependency_paths, list):
            return False
        if not all(_safe_dependency_path(path) for path in [*source_paths, *dependency_paths]):
            return False
        if not set(source_paths).issubset(dependency_paths):
            return False
    return True


def _safe_context_home_href(
    consumer_root: Path, context_root: Path
) -> str | None:
    try:
        home = context_root / DEFAULT_DOC
        if (
            symlink_parent(context_root, DEFAULT_DOC)
            or home.is_symlink()
            or not home.is_file()
        ):
            return None
        from validate_project_context import _validate_document_content

        docs = discover_docs(context_root, DEFAULT_DOC)
        if _validate_document_content(
            context_root, [DEFAULT_DOC], None, managed_docs=docs
        ):
            return None
        return _context_href(consumer_root, context_root, DEFAULT_DOC)
    except (OSError, UnicodeError, ValueError):
        return None


def _routing_failure(home_href: str | None, reason: str, **extra: object) -> dict:
    result = {"mode": "routing", "matched": False, "reason": reason, **extra}
    if home_href is not None:
        result["fallback"] = {"home_path": home_href}
    return result


def _verified_metadata_projection(
    context_root: Path, metadata: dict, route_index: list[dict]
) -> dict | None:
    try:
        from validate_project_context import validate_lookup_projection

        projection, errors = validate_lookup_projection(context_root, metadata)
        if (
            errors
            or projection is None
            or projection["routes"] != route_index
            or read_json(context_root / DEFAULT_METADATA) != metadata
        ):
            return None
        return projection
    except (KeyError, OSError, UnicodeError, ValueError):
        return None


def lookup_context(root: Path, query: str, *, area: str | None = None) -> dict:
    require_git_repository(root)
    direct = _direct_source_path(root, query)
    if direct and not _requests_impact_guide(query, direct["path"]):
        return direct
    canonical = shared_context_root(root) or root
    home_href = _safe_context_home_href(root, canonical)

    def fail(reason: str, **extra: object) -> dict:
        if direct is not None:
            return direct
        return _routing_failure(home_href, reason, **extra)

    metadata_path = canonical / DEFAULT_METADATA
    if (
        symlink_parent(canonical, DEFAULT_METADATA)
        or metadata_path.is_symlink()
        or (metadata_path.exists() and not metadata_path.is_file())
    ):
        return fail("unsafe-metadata-path")
    metadata = read_json(metadata_path)
    if not isinstance(metadata, dict) or metadata.get("schema_version") != SCHEMA_VERSION:
        return fail("missing-or-invalid-metadata")
    route_index = metadata.get("route_index")
    doc_hashes = metadata.get("doc_hashes")
    if not isinstance(route_index, list) or not isinstance(doc_hashes, dict):
        return fail("missing-route-index")
    if not route_index or not all(
        _safe_metadata_route(canonical, route) for route in route_index
    ):
        return fail("unsafe-route-index")
    dependencies = metadata.get("route_dependencies")
    if not _safe_metadata_dependencies(route_index, dependencies):
        return fail("unsafe-route-dependencies")
    stale = [
        route.get("route_path")
        for route in route_index
        if isinstance(route, dict)
        and isinstance(route.get("route_path"), str)
        and page_content_hashes(canonical, [route["route_path"]]).get(
            route["route_path"]
        )
        != doc_hashes.get(route["route_path"])
    ]
    if stale:
        return fail("stale-route-index", stale_routes=stale)
    verified = _verified_metadata_projection(canonical, metadata, route_index)
    if verified is None:
        return fail("stale-or-invalid-metadata")
    route_index = verified["routes"]
    dependencies = verified["dependencies"]
    routes_by_id = {route["route_id"]: route for route in route_index}

    def validate_selected(routes: list[dict]) -> bool:
        nonlocal dependencies
        route_ids = {
            route.get("route_id")
            for route in routes
            if isinstance(route.get("route_id"), str)
        }
        if any(route_id not in routes_by_id for route_id in route_ids):
            return False
        try:
            from validate_project_context import validate_lookup_routes

            selected_dependencies, errors = validate_lookup_routes(
                canonical,
                verified,
                [routes_by_id[route_id] for route_id in sorted(route_ids)],
            )
        except (KeyError, OSError, UnicodeError, ValueError):
            return False
        if errors or selected_dependencies is None:
            return False
        dependencies = {**dependencies, **selected_dependencies}
        return read_json(canonical / DEFAULT_METADATA) == metadata

    def enrich(route: dict) -> dict:
        route_path = route["route_path"]
        dependency = dependencies.get(route_path, {})
        status = route_scope_status(
            root,
            verified["source_commit"],
            list(dependency.get("dependency_paths") or []),
        )
        unsafe_paths = [
            path
            for path in dependency.get("dependency_paths", [])
            if path != "."
            and (
                symlink_parent(root, path) is not None
                or (root / path).is_symlink()
            )
        ]
        status["unsafe_paths"] = unsafe_paths
        status["trusted"] = bool(
            status["trusted"] and not unsafe_paths
        )
        return {
            **route,
            "route_href": _context_href(root, canonical, route_path),
            "source_paths": [
                path
                for path in dependency.get("source_paths", [])
                if path not in unsafe_paths
            ],
            "guide_body_trusted": bool(
                route.get("type") == "guide" and status["trusted"]
            ),
            "scope_status": status,
        }

    if direct is not None:
        related = _related_guide(route_index, dependencies, direct["path"])
        if related is not None and validate_selected([related]):
            direct["related_guide"] = enrich(related)
        return direct

    result = lookup_routes(route_index, query, area=area)
    exposed: list[dict] = []
    selected = result.get("selected_routes")
    if isinstance(selected, dict) and isinstance(selected.get("primary"), dict):
        exposed.append(selected["primary"])
    for key in ("candidates", "preview"):
        value = result.get(key)
        if isinstance(value, list):
            exposed.extend(route for route in value if isinstance(route, dict))
    if not validate_selected(exposed):
        return fail("stale-or-invalid-metadata")

    if isinstance(selected, dict) and isinstance(selected.get("primary"), dict):
        selected["primary"] = enrich(selected["primary"])
    if isinstance(result.get("candidates"), list):
        result["candidates"] = [enrich(route) for route in result["candidates"]]
    if isinstance(result.get("preview"), list):
        result["preview"] = [enrich(route) for route in result["preview"]]
    fallback = result.get("fallback")
    if isinstance(fallback, dict):
        if fallback.get("kind") == "area-index" and isinstance(
            fallback.get("area_path"), str
        ):
            fallback["area_href"] = _context_href(
                root, canonical, fallback["area_path"]
            )
        else:
            fallback["home_path"] = home_href
    else:
        result.pop("fallback", None)
    result["mode"] = "routing"
    return result


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Plan, finalize, validate, remove, or query project-context schema v3."
    )
    parser.add_argument(
        "command", choices=["plan", "finalize", "validate", "remove", "lookup"]
    )
    parser.add_argument("repo_root", nargs="?", default=".")
    parser.add_argument(
        "--write", action="store_true", help="Write _plan.json or apply removal."
    )
    parser.add_argument("--expand", help="Expand one current candidate ID.")
    parser.add_argument("--query", help="Question or exact source path for lookup.")
    parser.add_argument(
        "--area", help="Restrict lookup by area directory name or full index path."
    )
    parser.add_argument(
        "--share-worktrees",
        action="store_true",
        help="Remove matching shared worktree markers with canonical context.",
    )
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    if args.share_worktrees and args.command != "remove":
        parser.error("--share-worktrees requires remove")
    root = Path(args.repo_root).resolve()
    if not root.is_dir():
        print(f"repo root is not a directory: {root}", file=sys.stderr)
        return 2
    try:
        if args.command == "plan":
            if args.write and args.expand:
                raise ValueError("plan --write and --expand are mutually exclusive")
            if args.write and shared_agent_files(root):
                raise ValueError(
                    "project context writes are disabled in a shared worktree"
                )
            result = (
                expand_candidate(root, args.expand)
                if args.expand
                else build_plan(root)
            )
            if args.write:
                path = write_plan(root, result)
                result = {
                    "plan_path": path.relative_to(root).as_posix(),
                    "plan_id": result["plan_id"],
                    "head": result["head"],
                    "candidate_count": len(result["candidates"]),
                    "pending_count": sum(
                        entry["resolution"] == "pending"
                        for entry in result["resolutions"]
                    ),
                    "required_actions": result["required_actions"],
                }
        elif args.command == "finalize":
            result = finalize_context(root)
        elif args.command == "validate":
            from validate_project_context import validate

            code, messages, warnings = validate(root)
            result = {"ok": code == 0, "errors": messages, "warnings": warnings}
            if args.json:
                print(safe_json_dumps(result))
            else:
                for message in messages:
                    print(f"ERROR: {message}")
                for warning in warnings:
                    print(f"WARNING: {warning}")
            return code
        elif args.command == "remove":
            result = remove_context(
                root,
                write=args.write,
                share_worktrees=args.share_worktrees,
            )
        else:
            if not args.query:
                raise ValueError("lookup requires --query")
            result = lookup_context(root, args.query, area=args.area)
    except (OSError, ValueError) as error:
        print(str(error), file=sys.stderr)
        return 1
    print(safe_json_dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
