from __future__ import annotations

import hashlib
import re
from pathlib import PurePosixPath

from project_context_coverage import committed_tree_paths, is_context_relevant_path
from project_context_profile import detect_project_profile


SAMPLE_PATHS = 3
SOURCE_ROOTS = {("src", "main", "java"), ("src", "main", "kotlin")}
SCOPE_SEGMENTS = {
    "app",
    "application",
    "backend",
    "bos",
    "channel",
    "core",
    "feature",
    "features",
    "module",
    "modules",
    "platform",
    "server",
}
LAYER_SEGMENTS = {
    "adapter",
    "api",
    "client",
    "config",
    "configuration",
    "controller",
    "converter",
    "dao",
    "domain",
    "dto",
    "eenum",
    "entity",
    "enum",
    "exception",
    "filter",
    "handler",
    "history",
    "infrastructure",
    "mapper",
    "model",
    "persistence",
    "repository",
    "request",
    "response",
    "scheduler",
    "service",
    "support",
    "util",
    "utils",
}
BOUNDARY_CATEGORIES = {
    "batch": "batch",
    "external": "integration",
    "integration": "integration",
    "integrations": "integration",
    "job": "batch",
    "jobs": "batch",
    "security": "security",
}
SKIPPED_KEYS = {
    "base",
    "common",
    "config",
    "configuration",
    "constants",
    "converter",
    "dev",
    "dto",
    "eenum",
    "enum",
    "errorcode",
    "etc",
    "exception",
    "generated",
    "init",
    "mapper",
    "model",
    "request",
    "response",
    "shared",
    "support",
    "test",
    "util",
    "utils",
    "validation",
}
ENTRYPOINT_SUFFIXES = (
    "Controller",
    "Endpoint",
    "Resource",
    "ServiceImpl",
    "Service",
    "RepositoryImpl",
    "Repository",
    "Repo",
    "Scheduler",
    "Job",
    "Listener",
    "Consumer",
    "Handler",
    "Facade",
    "UseCase",
)
STRONG_LAYER_SEGMENTS = {
    "controller",
    "dao",
    "domain",
    "entity",
    "job",
    "listener",
    "repository",
    "scheduler",
    "service",
}


def _normalize_segment(value: str) -> str:
    camel = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "-", value)
    return re.sub(r"[^a-z0-9]+", "-", camel.casefold()).strip("-")


def _display_path(path: str) -> str:
    return (
        path.replace("%", "%25")
        .replace("\r", "%0D")
        .replace("\n", "%0A")
        .replace("<", "%3C")
        .replace(">", "%3E")
    )


def _source_coordinates(path: str) -> tuple[str, tuple[str, ...], str] | None:
    pure = PurePosixPath(path)
    if pure.suffix.casefold() not in {".java", ".kt"}:
        return None
    lowered = tuple(part.casefold() for part in pure.parts)
    if any(
        part in {"build", "generated", "generated-sources", "out", "target"}
        for part in lowered[:-1]
    ):
        return None
    for index in range(len(lowered) - 2):
        marker = lowered[index : index + 3]
        if marker not in SOURCE_ROOTS:
            continue
        source_root = "/".join(pure.parts[: index + 3])
        package = tuple(pure.parts[index + 3 : -1])
        return source_root, package, pure.stem
    return None


def _common_prefix(
    values: list[tuple[str, ...]], *, leave_one: bool = True
) -> tuple[str, ...]:
    if not values:
        return ()
    prefix = list(values[0])
    for value in values[1:]:
        length = 0
        while length < min(len(prefix), len(value)) and prefix[length] == value[length]:
            length += 1
        prefix = prefix[:length]
    if leave_one:
        prefix = prefix[: max(0, min(len(value) for value in values) - 1)]
    return tuple(prefix)


def _entrypoint_key(stem: str, scope_prefixes: list[str]) -> str | None:
    for suffix in ENTRYPOINT_SUFFIXES:
        if stem.endswith(suffix) and len(stem) > len(suffix):
            key = _normalize_segment(stem[: -len(suffix)])
            for prefix in scope_prefixes:
                if key.startswith(prefix + "-"):
                    key = key[len(prefix) + 1 :]
                    break
            return key or None
    return None


def _entity_key(stem: str, scope_prefixes: list[str]) -> str | None:
    key = _normalize_segment(stem)
    if key.endswith("-entity"):
        key = key[: -len("-entity")]
    for prefix in scope_prefixes:
        if key.startswith(prefix + "-"):
            key = key[len(prefix) + 1 :]
            break
    return key or None


def _candidate_identity(
    relative_package: tuple[str, ...], stem: str
) -> tuple[str, str, str] | None:
    raw_normalized = [
        segment for part in relative_package if (segment := _normalize_segment(part))
    ]
    normalized = list(raw_normalized)
    scope_prefixes = []
    while normalized and normalized[0] in SCOPE_SEGMENTS:
        scope_prefixes.append(normalized.pop(0))
    normalized = [
        segment for segment in normalized if segment not in LAYER_SEGMENTS
    ]
    category = "business"
    if normalized and normalized[0] in BOUNDARY_CATEGORIES:
        category = BOUNDARY_CATEGORIES[normalized.pop(0)]
    origin = "package" if normalized else "type"
    key = normalized[0] if normalized else ""
    if not key:
        key = _entrypoint_key(stem, scope_prefixes) or (
            _entity_key(stem, scope_prefixes)
            if set(raw_normalized) & {"domain", "entity"}
            else ""
        )
    if not key:
        return None
    if (
        key in SKIPPED_KEYS
        or key.startswith("test-")
        or key.endswith("-test")
        or key.endswith("-exception")
        or key.endswith("-revision")
    ):
        return None
    return category, key, origin


def _has_domain_signal(relative_package: tuple[str, ...], stem: str) -> bool:
    normalized = [
        segment for part in relative_package if (segment := _normalize_segment(part))
    ]
    if normalized and normalized[0] not in (
        SCOPE_SEGMENTS | LAYER_SEGMENTS | set(BOUNDARY_CATEGORIES)
    ):
        return True
    if normalized and normalized[0] in BOUNDARY_CATEGORIES:
        return True
    if set(normalized) & STRONG_LAYER_SEGMENTS:
        return True
    return _entrypoint_key(stem, []) is not None


def build_spring_domain_candidates(
    paths: list[str], entrypoints: list[str]
) -> list[dict]:
    records = []
    for path in sorted(set(paths)):
        if not is_context_relevant_path(path):
            continue
        coordinates = _source_coordinates(path)
        if coordinates is not None:
            records.append((path, *coordinates))

    entrypoint_packages: dict[str, list[tuple[str, ...]]] = {}
    for path in entrypoints:
        coordinates = _source_coordinates(path)
        if coordinates is None:
            continue
        source_root, package, _ = coordinates
        entrypoint_packages.setdefault(source_root, []).append(package)

    packages_by_root: dict[str, list[tuple[str, ...]]] = {}
    for _, source_root, package, _ in records:
        packages_by_root.setdefault(source_root, []).append(package)
    base_packages = {}
    for source_root, packages in packages_by_root.items():
        entrypoint_base = entrypoint_packages.get(source_root)
        base_packages[source_root] = _common_prefix(
            entrypoint_base or packages,
            leave_one=not bool(entrypoint_base),
        )

    identified = []
    unidentified = []
    for path, source_root, package, stem in records:
        base = base_packages[source_root]
        relative = package[len(base) :] if package[: len(base)] == base else package
        identity = _candidate_identity(relative, stem)
        if identity is None:
            unidentified.append((path, source_root, relative, stem))
            continue
        identified.append(
            (
                path,
                source_root,
                identity,
                _has_domain_signal(relative, stem),
            )
        )

    raw_identities = {
        (category, key)
        for _, _, (category, key, _), _ in identified
    }
    package_identities = {
        (category, key)
        for _, _, (category, key, origin), _ in identified
        if origin == "package"
    }

    def canonical_identity(category: str, key: str, origin: str) -> tuple[str, str]:
        if category == "batch":
            return "batch", "batch"
        if category == "security":
            return "security", "security"
        if origin == "type":
            parents = sorted(
                (
                    (root_category, root_key)
                    for root_category, root_key in raw_identities
                    if root_key != key
                    and len(root_key) >= 3
                    and (
                        key.startswith(root_key + "-")
                        or key.endswith("-" + root_key)
                    )
                    and (
                        root_category == category
                        or category == "business"
                    )
                ),
                key=lambda item: (
                    item in package_identities,
                    key.startswith(item[1] + "-"),
                    -len(item[1]),
                    item[0],
                    item[1],
                ),
            )
            if parents:
                category, key = parents[-1]
        return category, key

    normalized_identified = [
        (
            path,
            source_root,
            canonical_identity(category, key, origin),
            signal,
        )
        for path, source_root, (category, key, origin), signal in identified
    ]

    normalized_identities = {
        identity for _, _, identity, _ in normalized_identified
    }
    for path, source_root, relative, stem in unidentified:
        raw_relative = [
            segment
            for part in relative
            if (segment := _normalize_segment(part))
        ]
        scope_prefixes = []
        while raw_relative and raw_relative[0] in SCOPE_SEGMENTS:
            scope_prefixes.append(raw_relative.pop(0))
        stem_key = _entity_key(stem, scope_prefixes)
        matches = sorted(
            (
                identity
                for identity in normalized_identities
                if stem_key == identity[1]
                or stem_key.startswith(identity[1] + "-")
                or stem_key.endswith("-" + identity[1])
            ),
            key=lambda item: (len(item[1]), item[0], item[1]),
        )
        if matches:
            normalized_identified.append(
                (path, source_root, matches[-1], False)
            )

    integration_keys = {
        key
        for _, _, (category, key), _ in normalized_identified
        if category == "integration"
    }
    security_keys = {
        key
        for _, _, (category, key), _ in normalized_identified
        if category == "security"
    }
    grouped: dict[tuple[str, str], dict[str, object]] = {}
    for path, source_root, identity, signal in normalized_identified:
        category, key = identity
        if category == "business" and key in integration_keys:
            identity = ("integration", key)
        elif category == "business" and key in security_keys:
            identity = ("security", key)
        candidate = grouped.setdefault(
            identity, {"members": set(), "source_roots": set(), "signal": False}
        )
        candidate["members"].add(path)
        candidate["source_roots"].add(source_root)
        candidate["signal"] = bool(candidate["signal"] or signal)

    # ponytail: path-only grouping cannot split multiple workflows hidden inside one
    # package; revisit when a package-complete run still omits a verified domain.
    candidates = []
    for (category, key), grouped_candidate in sorted(grouped.items()):
        if not grouped_candidate["signal"]:
            continue
        members = tuple(sorted(grouped_candidate["members"]))
        fingerprint = hashlib.sha256(
            "\0".join(members).encode("utf-8", errors="surrogateescape")
        ).hexdigest()
        candidates.append(
            {
                "id": f"spring-domain:{category}:{key}",
                "fingerprint": fingerprint,
                "category": category,
                "key": key,
                "file_count": len(members),
                "source_roots": tuple(sorted(grouped_candidate["source_roots"])),
                "sample_paths": list(members[:SAMPLE_PATHS]),
                "member_paths": members,
            }
        )
    return candidates


def spring_domain_candidates_at_commit(
    root, commit: str, profile: dict | None = None
) -> list[dict]:
    project_profile = profile if profile is not None else detect_project_profile(root, commit)
    if not project_profile or project_profile.get("id") != "spring":
        return []
    return build_spring_domain_candidates(
        committed_tree_paths(root, commit),
        list(project_profile.get("entrypoints", [])),
    )


def public_domain_candidates(candidates: list[dict]) -> list[dict]:
    return [
        {
            "id": candidate["id"],
            "fingerprint": candidate["fingerprint"],
            "category": candidate["category"],
            "key": candidate["key"],
            "file_count": candidate["file_count"],
            "source_roots": [
                _display_path(path) for path in candidate["source_roots"]
            ],
            "sample_paths": [
                _display_path(path) for path in candidate["sample_paths"]
            ],
        }
        for candidate in candidates
    ]


def summarize_domain_candidates(candidates: list[dict]) -> list[dict]:
    return [
        {
            "id": candidate["id"],
            "file_count": candidate["file_count"],
            "sample_path": (
                _display_path(candidate["sample_paths"][0])
                if candidate["sample_paths"]
                else ""
            ),
        }
        for candidate in candidates
    ]


def domain_candidate_map(candidates: list[dict]) -> dict[str, set[str]]:
    return {
        candidate["id"]: set(candidate["member_paths"])
        for candidate in candidates
    }
