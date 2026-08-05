from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path, PurePosixPath

from project_context_contract import (
    EXCLUDED_REASON_CODES,
    GENERATOR,
    INVENTORY_VERSION,
    PLAN_RESOLUTIONS,
    PLAN_SCHEMA_VERSION,
    RECORDED_RESOLUTIONS,
    SCHEMA_VERSION,
)
from project_context_coverage import (
    committed_tree_entries,
    coverage_candidate_map,
    coverage_candidates_at_commit,
    is_context_relevant_path,
    public_coverage_candidates,
)
from project_context_domain import (
    domain_candidate_map,
    public_domain_candidates,
    spring_domain_candidates_at_commit,
)
from project_context_evidence import collect_route_sources_by_page
from project_context_index import build_route_index, wiki_inventory
from project_context_markdown import visible_heading_starts, visible_line_spans
from project_context_profile import detect_project_profile
from project_context_repository import (
    DEFAULT_DOC,
    DEFAULT_METADATA,
    DEFAULT_TEMP_PLAN,
    LEGACY_HISTORY,
    LEGACY_TEMP_PLAN,
    code_identifier_present,
    discover_docs,
    docs_content_hash,
    git_head,
    git_show,
    git_show_many,
    git_worktree_change_paths,
    is_generated_doc_path,
    read_json,
    safe_json_dumps,
)
from project_context_safety import (
    atomic_write_text,
    require_git_repository,
    require_regular_file_or_missing,
    run_git_bytes,
    unsafe_text_reasons,
)


HEX_64_RE = re.compile(r"[0-9a-f]{64}")
TERM_LINE_RE = re.compile(r"^\*\*(?P<term>[^*]+)\*\*:\s*$")


def _sha256_json(value: object) -> str:
    payload = json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _file_hash(path: Path) -> str | None:
    if path.is_symlink():
        raise ValueError(f"managed path must be a regular file: {path}")
    if not path.exists():
        return None
    if not path.is_file():
        raise ValueError(f"managed path must be a regular file: {path}")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _previous_metadata(root: Path) -> tuple[dict | None, str | None]:
    require_regular_file_or_missing(root, DEFAULT_METADATA, "metadata path")
    path = root / DEFAULT_METADATA
    digest = _file_hash(path)
    if digest is None:
        return None, None
    metadata = read_json(path)
    if not isinstance(metadata, dict):
        raise ValueError(f"invalid JSON metadata: {DEFAULT_METADATA}")
    if metadata.get("schema_version") != SCHEMA_VERSION:
        raise ValueError(
            "legacy project context is not supported; remove docs/project-context* "
            "and initialize schema v3"
        )
    return metadata, digest


def _route_pages(root: Path, docs: list[str]) -> tuple[list[dict], list[str], list[str]]:
    if not (root / DEFAULT_DOC).is_file():
        return [], [], []
    inventory = wiki_inventory(docs, DEFAULT_DOC, require_indexes=False)
    pages = list(inventory["pages"])
    routes, route_errors = build_route_index(root, DEFAULT_DOC, pages)
    return routes, [*inventory["errors"], *route_errors], pages


def _git_scope_entries(
    root: Path,
    commit: str,
    scope_paths: list[str],
) -> tuple[list[tuple[str, str, str]], list[str]]:
    entries: dict[str, tuple[str, str, str]] = {}
    errors: list[str] = []
    for scope in sorted(set(scope_paths)):
        pure = PurePosixPath(scope)
        if (
            not scope
            or pure.is_absolute()
            or ".." in pure.parts
            or pure.as_posix() != scope
        ):
            errors.append(f"route scope must be repo-relative: {scope}")
            continue
        args = ["--literal-pathspecs", "ls-tree", "-r", "-z", "--full-tree", commit]
        if scope != ".":
            args.extend(["--", scope])
        output = run_git_bytes(root, args)
        found = False
        matched = False
        for record in output.split(b"\0"):
            if not record:
                continue
            meta, separator, raw_path = record.partition(b"\t")
            parts = meta.decode("ascii", errors="replace").split()
            if not separator or len(parts) != 3:
                continue
            mode, object_type, oid = parts
            path = raw_path.decode("utf-8", errors="surrogateescape")
            found = True
            if mode == "120000" or object_type != "blob":
                errors.append(f"route scope contains unsupported Git object: {path}")
                continue
            if not is_context_relevant_path(path):
                continue
            matched = True
            entries[path] = (path, mode, oid)
        if not found:
            errors.append(f"route scope does not exist at {commit}: {scope}")
        elif not matched:
            errors.append(f"route scope has no eligible source files at {commit}: {scope}")
    return sorted(entries.values()), errors


def _canonical_term_hashes(
    root: Path,
    commit: str,
    context_path: str,
    terms: list[str],
) -> tuple[dict[str, str], list[str]]:
    if not context_path and not terms:
        return {}, []
    if not context_path or not terms:
        return {}, ["canonical_terms and context_path must be declared together"]
    pure = PurePosixPath(context_path)
    if (
        pure.is_absolute()
        or ".." in pure.parts
        or pure.as_posix() != context_path
    ):
        return {}, [f"context_path must be repo-relative: {context_path}"]
    if not is_context_relevant_path(context_path) or is_generated_doc_path(context_path):
        return {}, [f"context_path is excluded from source inventory: {context_path}"]
    markdown = git_show(root, commit, context_path)
    if not markdown:
        return {}, [f"context_path does not exist at {commit}: {context_path}"]
    visible = list(visible_line_spans(markdown))
    heading_starts = visible_heading_starts(markdown)
    term_blocks = [
        (match.group("term"), start, end)
        for _, line, start, end in visible
        if (match := TERM_LINE_RE.fullmatch(line))
        and start not in heading_starts
    ]
    result: dict[str, str] = {}
    errors: list[str] = []
    for term in terms:
        matches = [entry for entry in term_blocks if entry[0] == term]
        if len(matches) != 1:
            errors.append(
                f"canonical term must occur exactly once in {context_path}: {term}"
            )
            continue
        _, block_start, term_line_end = matches[0]
        following_term = next(
            (start for _, start, _ in term_blocks if start > block_start),
            len(markdown),
        )
        following_heading = next(
            (start for start in heading_starts if start >= term_line_end),
            len(markdown),
        )
        block_end = min(following_term, following_heading)
        if not any(
            line.strip()
            for _, line, start, _ in visible
            if term_line_end <= start < block_end
        ):
            errors.append(
                f"canonical term must have visible definition content in {context_path}: {term}"
            )
            continue
        block = markdown[block_start:block_end].rstrip()
        result[term] = hashlib.sha256(block.encode("utf-8")).hexdigest()
    return result, errors


def route_dependency_records(
    root: Path,
    commit: str,
    routes: list[dict],
) -> tuple[dict[str, dict], list[str]]:
    sources_by_page = collect_route_sources_by_page(
        root, [route["route_path"] for route in routes]
    )
    dependencies: dict[str, dict] = {}
    errors: list[str] = []
    for route in routes:
        route_path = route["route_path"]
        source_paths = sorted(sources_by_page.get(route_path, set()))
        entries, scope_errors = _git_scope_entries(root, commit, source_paths)
        term_hashes, term_errors = _canonical_term_hashes(
            root,
            commit,
            str(route.get("context_path") or ""),
            list(route.get("canonical_terms") or []),
        )
        route_errors = [*scope_errors, *term_errors]
        errors.extend(f"{route_path}: {error}" for error in route_errors)
        dependency_paths = list(source_paths)
        context_path = str(route.get("context_path") or "")
        if context_path:
            dependency_paths.append(context_path)
        fingerprint_input = {
            "route_id": route["route_id"],
            "type": route["type"],
            "source_entries": entries,
            "code_terms": list(route.get("code_terms") or []),
            "context_path": context_path,
            "canonical_term_hashes": term_hashes,
        }
        dependencies[route_path] = {
            "source_paths": source_paths,
            "dependency_paths": sorted(set(dependency_paths)),
            "member_paths": [entry[0] for entry in entries],
            "canonical_term_hashes": term_hashes,
            "fingerprint": _sha256_json(fingerprint_input),
        }
    return dependencies, errors


def public_route_dependencies(dependencies: dict[str, dict]) -> dict[str, dict]:
    return {
        route_path: {
            key: value
            for key, value in dependency.items()
            if key != "member_paths"
        }
        for route_path, dependency in dependencies.items()
    }


def _inventory_candidates(
    root: Path,
    commit: str,
    routes: list[dict],
) -> tuple[list[dict], dict[str, dict], list[str]]:
    dependencies, errors = route_dependency_records(root, commit, routes)
    candidates: list[dict] = []
    tree_entries = committed_tree_entries(root, commit)

    def current_fingerprint(member_paths: set[str]) -> str:
        missing = sorted(member_paths - tree_entries.keys())
        if missing:
            raise ValueError(
                "inventory candidate contains paths missing from pinned tree: "
                + ", ".join(missing)
            )
        fields = (
            field
            for path in sorted(member_paths)
            for field in tree_entries[path]
        )
        return hashlib.sha256(
            "\0".join(fields).encode("utf-8", errors="surrogateescape")
        ).hexdigest()

    coverage = coverage_candidates_at_commit(root, commit)
    coverage_members = coverage_candidate_map(coverage)
    for public in public_coverage_candidates(coverage):
        source_id = public["id"]
        candidate_id = f"coverage:{source_id}"
        candidates.append(
            {
                **public,
                "fingerprint": current_fingerprint(coverage_members[source_id]),
                "id": candidate_id,
                "source_id": source_id,
                "candidate_kind": "coverage",
                "member_paths": sorted(coverage_members[source_id]),
            }
        )

    domains = spring_domain_candidates_at_commit(root, commit)
    domain_members = domain_candidate_map(domains)
    route_code_terms = sorted(
        {
            term
            for route in routes
            for term in route.get("code_terms", [])
            if isinstance(term, str)
        }
    )
    domain_sources = git_show_many(
        root,
        commit,
        sorted({path for members in domain_members.values() for path in members}),
    )
    for public in public_domain_candidates(domains):
        source_id = public["id"]
        candidate_id = f"spring:{source_id}"
        members = sorted(domain_members[source_id])
        member_sources = {
            path: domain_sources[path]
            for path in members
            if path in domain_sources
        }
        candidates.append(
            {
                **public,
                "fingerprint": current_fingerprint(domain_members[source_id]),
                "id": candidate_id,
                "source_id": source_id,
                "candidate_kind": "spring",
                "member_paths": members,
                "candidate_code_terms": [
                    term
                    for term in route_code_terms
                    if code_identifier_present(term, member_sources)
                ],
            }
        )

    for route in routes:
        route_path = route["route_path"]
        dependency = dependencies.get(route_path, {})
        candidates.append(
            {
                "id": f"route:{route['route_id']}",
                "source_id": route["route_id"],
                "candidate_kind": "route",
                "fingerprint": dependency.get("fingerprint", _sha256_json(route)),
                "route_path": route_path,
                "file_count": len(dependency.get("member_paths", [])),
                "sample_paths": dependency.get("member_paths", [])[:3],
                "member_paths": dependency.get("member_paths", []),
            }
        )

    candidates.sort(key=lambda candidate: candidate["id"])
    return candidates, dependencies, errors


def public_inventory_candidates(candidates: list[dict]) -> list[dict]:
    omitted = {"candidate_code_terms", "member_paths"}
    return [
        {key: value for key, value in candidate.items() if key not in omitted}
        for candidate in candidates
    ]


def metadata_resolutions(metadata: dict | None) -> list[dict[str, str]]:
    if not isinstance(metadata, dict):
        return []
    raw_entries = metadata.get("resolutions")
    if not isinstance(raw_entries, list):
        return []
    entries: list[dict[str, str]] = []
    seen: set[str] = set()
    for raw in raw_entries:
        if not isinstance(raw, dict):
            return []
        entry = {
            "id": raw.get("id"),
            "fingerprint": raw.get("fingerprint"),
            "resolution": raw.get("resolution"),
            "target_path": raw.get("target_path"),
            "reason_code": raw.get("reason_code"),
            "reason": raw.get("reason"),
        }
        if (
            not isinstance(entry["id"], str)
            or not entry["id"]
            or entry["id"] in seen
            or not isinstance(entry["fingerprint"], str)
            or HEX_64_RE.fullmatch(entry["fingerprint"]) is None
            or not isinstance(entry["resolution"], str)
            or entry["resolution"] not in RECORDED_RESOLUTIONS
            or not all(
                isinstance(entry[field], str)
                for field in ("target_path", "reason_code", "reason")
            )
        ):
            return []
        if entry["resolution"] == "excluded":
            if (
                entry["target_path"]
                or entry["reason_code"] not in EXCLUDED_REASON_CODES
                or not entry["reason"].strip()
                or unsafe_text_reasons(entry["reason"])
            ):
                return []
        elif (
            not entry["target_path"]
            or entry["reason_code"]
            or entry["reason"]
        ):
            return []
        seen.add(entry["id"])
        entries.append(entry)
    return sorted(entries, key=lambda entry: entry["id"])


def seed_resolutions(
    candidates: list[dict],
    routes: list[dict],
    dependencies: dict[str, dict],
    previous_metadata: dict | None,
) -> tuple[list[dict[str, str]], list[str]]:
    previous = {
        entry["id"]: entry for entry in metadata_resolutions(previous_metadata)
    }
    current_ids = {candidate["id"] for candidate in candidates}
    same_version = bool(
        previous_metadata
        and previous_metadata.get("inventory_version") == INVENTORY_VERSION
    )
    route_types = {route["route_path"]: route["type"] for route in routes}
    resolutions: list[dict[str, str]] = []
    for candidate in candidates:
        carried = previous.get(candidate["id"]) if same_version else None
        carried_resolution = carried.get("resolution") if carried else None
        target_path = carried.get("target_path", "") if carried else ""
        semantic_match = False
        if carried_resolution == "excluded":
            semantic_match = candidate["candidate_kind"] != "route"
        elif route_types.get(target_path) == carried_resolution:
            candidate_members = set(candidate.get("member_paths", []))
            route_members = set(
                dependencies.get(target_path, {}).get("member_paths", [])
            )
            semantic_match = (
                target_path == candidate.get("route_path")
                if candidate["candidate_kind"] == "route"
                else candidate_members.issubset(route_members)
            )
            if candidate["candidate_kind"] == "spring":
                semantic_match = semantic_match and bool(
                    set(candidate.get("candidate_code_terms", []))
                    & set(
                        next(
                            (
                                route.get("code_terms", [])
                                for route in routes
                                if route["route_path"] == target_path
                            ),
                            [],
                        )
                    )
                )
        if (
            carried
            and carried["fingerprint"] == candidate["fingerprint"]
            and semantic_match
        ):
            resolutions.append(dict(carried))
            continue
        resolutions.append(
            {
                "id": candidate["id"],
                "fingerprint": candidate["fingerprint"],
                "resolution": "pending",
                "target_path": "",
                "reason_code": "",
                "reason": "",
            }
        )
    removed = sorted(set(previous) - current_ids) if same_version else []
    return resolutions, removed


def validate_resolutions(
    candidates: list[dict],
    routes: list[dict],
    dependencies: dict[str, dict],
    entries: list[dict],
) -> list[dict[str, str]]:
    candidate_by_id = {candidate["id"]: candidate for candidate in candidates}
    route_by_path = {route["route_path"]: route for route in routes}
    if not isinstance(entries, list) or any(not isinstance(entry, dict) for entry in entries):
        raise ValueError("plan resolutions must be a JSON array of objects")
    if any(
        not isinstance(entry.get("id"), str) or not entry["id"]
        for entry in entries
    ):
        raise ValueError("plan resolution ids must be non-empty strings")
    by_id = {entry.get("id"): entry for entry in entries}
    if len(by_id) != len(entries) or set(by_id) != set(candidate_by_id):
        missing = sorted(set(candidate_by_id) - set(by_id))
        extra = sorted(set(by_id) - set(candidate_by_id), key=str)
        raise ValueError(
            f"resolution ids must exactly match candidates; missing={missing}; extra={extra}"
        )
    normalized: list[dict[str, str]] = []
    for candidate_id in sorted(candidate_by_id):
        candidate = candidate_by_id[candidate_id]
        raw = by_id[candidate_id]
        fingerprint = raw.get("fingerprint")
        resolution = raw.get("resolution")
        target_path = raw.get("target_path", "")
        reason_code = raw.get("reason_code", "")
        reason = raw.get("reason", "")
        if fingerprint != candidate["fingerprint"]:
            raise ValueError(f"candidate fingerprint changed: {candidate_id}")
        if not isinstance(resolution, str) or resolution not in PLAN_RESOLUTIONS:
            raise ValueError(f"invalid resolution for {candidate_id}: {resolution}")
        if resolution == "pending":
            raise ValueError(f"candidate remains pending: {candidate_id}")
        if not all(isinstance(value, str) for value in (target_path, reason_code, reason)):
            raise ValueError(f"resolution fields must be strings: {candidate_id}")
        if resolution == "excluded":
            if candidate["candidate_kind"] == "route":
                raise ValueError(
                    f"route candidate must resolve to its own route: {candidate_id}"
                )
            if target_path:
                raise ValueError(f"excluded candidate must not have target_path: {candidate_id}")
            if reason_code not in EXCLUDED_REASON_CODES or not reason.strip():
                raise ValueError(
                    f"excluded candidate requires an allowed reason_code and reason: {candidate_id}"
                )
            if unsafe_text_reasons(reason):
                raise ValueError(f"excluded candidate reason contains unsafe text: {candidate_id}")
        else:
            route = route_by_path.get(target_path)
            if not route or route["type"] != resolution:
                raise ValueError(
                    f"{candidate_id} must target an existing {resolution} route"
                )
            if reason_code or reason:
                raise ValueError(f"route resolution must not include a reason: {candidate_id}")
            route_members = set(
                dependencies.get(target_path, {}).get("member_paths", [])
            )
            candidate_members = set(candidate.get("member_paths", []))
            if candidate["candidate_kind"] == "route":
                if target_path != candidate.get("route_path"):
                    raise ValueError(
                        f"route candidate must resolve to itself: {candidate_id}"
                    )
            elif not candidate_members.issubset(route_members):
                missing = sorted(candidate_members - route_members)[:3]
                raise ValueError(
                    f"route scope does not cover {candidate_id}; missing={missing}"
                )
            if candidate["candidate_kind"] == "spring":
                candidate_terms = set(candidate.get("candidate_code_terms", []))
                if not candidate_terms.intersection(route.get("code_terms", [])):
                    hints = sorted(
                        {
                            PurePosixPath(path).stem
                            for path in candidate.get("member_paths", [])
                        }
                    )[:3]
                    raise ValueError(
                        f"{candidate_id} target route must declare a code_term from "
                        f"the candidate members; try one of {hints}"
                    )
        normalized.append(
            {
                "id": candidate_id,
                "fingerprint": candidate["fingerprint"],
                "resolution": resolution,
                "target_path": target_path,
                "reason_code": reason_code,
                "reason": reason.strip(),
            }
        )
    return normalized


def _plan_baseline(plan: dict) -> dict:
    return {
        key: value
        for key, value in plan.items()
        if key not in {"plan_id", "resolutions"}
    }


def _plan_id(plan: dict) -> str:
    return _sha256_json(_plan_baseline(plan))


def build_plan(root: Path) -> dict:
    require_git_repository(root)
    require_regular_file_or_missing(root, DEFAULT_DOC, "primary context document")
    if (root / LEGACY_TEMP_PLAN).exists() or (root / LEGACY_HISTORY).exists():
        raise ValueError(
            "legacy _plan.md/HISTORY.md is not supported; remove it before schema v3"
        )
    head, _ = git_head(root)
    if not head:
        raise ValueError("HEAD must resolve to a commit")
    metadata, metadata_hash = _previous_metadata(root)
    docs = discover_docs(root, DEFAULT_DOC)
    routes, route_errors, pages = _route_pages(root, docs)
    candidates, dependencies, dependency_errors = _inventory_candidates(
        root, head, routes
    )
    resolutions, removed = seed_resolutions(
        candidates, routes, dependencies, metadata
    )
    profile = detect_project_profile(root, head)
    dirty_source_paths = [
        path
        for path in git_worktree_change_paths(root)
        if is_context_relevant_path(path) and not is_generated_doc_path(path)
    ]
    plan = {
        "generator": GENERATOR,
        "plan_schema_version": PLAN_SCHEMA_VERSION,
        "inventory_version": INVENTORY_VERSION,
        "head": head,
        "metadata_hash": metadata_hash,
        "context_hash": docs_content_hash(root, docs),
        "mode": "update" if metadata else "init",
        "project_profile": profile,
        "worktree_source_changes": dirty_source_paths,
        "warnings": [
            f"uncommitted source is excluded from the pinned review: {path}"
            for path in dirty_source_paths
        ],
        "routes": routes,
        "route_errors": route_errors,
        "dependency_errors": dependency_errors,
        "candidates": public_inventory_candidates(candidates),
        "resolutions": resolutions,
        "removed_candidates": removed,
        "required_actions": [
            *([] if (root / DEFAULT_DOC).is_file() else ["create-context"]),
            *(
                ["fix-route-contract"]
                if route_errors or dependency_errors
                else []
            ),
            *(
                ["resolve-candidates"]
                if any(entry["resolution"] == "pending" for entry in resolutions)
                else []
            ),
        ],
        "pages": pages,
    }
    plan["plan_id"] = _plan_id(plan)
    return plan


def write_plan(root: Path, plan: dict) -> Path:
    require_regular_file_or_missing(root, DEFAULT_TEMP_PLAN, "plan path")
    legacy = root / LEGACY_TEMP_PLAN
    if legacy.exists() or legacy.is_symlink():
        raise ValueError(f"legacy plan must be removed: {LEGACY_TEMP_PLAN}")
    path = root / DEFAULT_TEMP_PLAN
    atomic_write_text(path, safe_json_dumps(plan) + "\n")
    return path


def load_plan(root: Path) -> dict | None:
    legacy = root / LEGACY_TEMP_PLAN
    if legacy.exists() or legacy.is_symlink():
        raise ValueError(f"legacy plan must be removed: {LEGACY_TEMP_PLAN}")
    require_regular_file_or_missing(root, DEFAULT_TEMP_PLAN, "plan path")
    path = root / DEFAULT_TEMP_PLAN
    if not path.exists():
        return None
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"plan must be a regular file: {DEFAULT_TEMP_PLAN}")
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError(f"invalid JSON plan: {error}") from error
    if not isinstance(value, dict):
        raise ValueError("plan must be a JSON object")
    return value


def delete_plan(root: Path) -> bool:
    require_regular_file_or_missing(root, DEFAULT_TEMP_PLAN, "plan path")
    path = root / DEFAULT_TEMP_PLAN
    if not path.exists():
        return False
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"plan must be a regular file: {DEFAULT_TEMP_PLAN}")
    path.unlink()
    return True


def revalidate_plan(root: Path, plan: dict) -> tuple[dict, list[dict], dict[str, dict]]:
    if plan.get("plan_schema_version") != PLAN_SCHEMA_VERSION:
        raise ValueError("plan schema version mismatch")
    if plan.get("inventory_version") != INVENTORY_VERSION:
        raise ValueError("plan inventory version mismatch")
    if plan.get("plan_id") != _plan_id(plan):
        raise ValueError("plan immutable baseline was modified")
    current = build_plan(root)
    if _plan_baseline(plan) != _plan_baseline(current):
        raise ValueError("plan baseline changed; rerun plan --write")
    routes = current["routes"]
    internal, dependencies, errors = _inventory_candidates(
        root, current["head"], routes
    )
    if current["route_errors"] or errors:
        raise ValueError(
            "route dependencies are invalid:\n"
            + "\n".join([*current["route_errors"], *errors])
        )
    resolutions = validate_resolutions(
        internal,
        routes,
        dependencies,
        plan.get("resolutions"),
    )
    return current, resolutions, dependencies


def expand_candidate(root: Path, candidate_id: str) -> dict:
    plan = build_plan(root)
    routes = plan["routes"]
    internal, _, _ = _inventory_candidates(root, plan["head"], routes)
    candidate = next(
        (candidate for candidate in internal if candidate["id"] == candidate_id),
        None,
    )
    if candidate is None:
        raise ValueError(f"unknown candidate: {candidate_id}")
    return {
        "id": candidate["id"],
        "fingerprint": candidate["fingerprint"],
        "candidate_kind": candidate["candidate_kind"],
        "head": plan["head"],
        "member_paths": candidate.get("member_paths", []),
    }
