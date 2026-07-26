from __future__ import annotations

import hashlib
import re
from pathlib import PurePosixPath
from typing import NamedTuple

from project_context_coverage import is_context_relevant_path
from project_context_profile import (
    detect_project_profile_scope,
    module_owner,
    source_code_only,
)
from project_context_repository import git_show_many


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
    "connector",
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
    "gateway",
    "handler",
    "history",
    "impl",
    "implementation",
    "infrastructure",
    "internal",
    "jpa",
    "mapper",
    "model",
    "mongo",
    "mongodb",
    "persistence",
    "provider",
    "repository",
    "request",
    "response",
    "scheduler",
    "service",
    "support",
    "tasklet",
    "util",
    "utils",
}
VERSION_SEGMENT_RE = re.compile(r"v[0-9]+(?:-[0-9]+)*")
BOUNDARY_CATEGORIES = {
    "batch": "batch",
    "external": "integration",
    "integration": "integration",
    "integrations": "integration",
    "job": "batch",
    "jobs": "batch",
    "security": "security",
}
TECHNICAL_ROOT_SEGMENTS = (
    frozenset(BOUNDARY_CATEGORIES) | SCOPE_SEGMENTS | LAYER_SEGMENTS
)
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
    "Entity",
)
INTEGRATION_SUFFIXES = ("Connector", "Gateway", "Adapter", "Client")
BOUNDARY_TYPE_SUFFIXES = {
    "batch": (
        "JobConfiguration",
        "BatchConfiguration",
        "StepConfiguration",
        "JobConfig",
        "BatchConfig",
        "StepConfig",
        "ItemProcessor",
        "ItemReader",
        "ItemWriter",
        "Tasklet",
        "Configuration",
        "Config",
    ),
    "security": (
        "AuthenticationProvider",
        "AuthenticationConverter",
        "TokenConverter",
        "Converter",
        "AuthenticationManager",
        "AuthorizationManager",
        "SecurityConfigurer",
        "SecurityConfiguration",
        "SecurityConfig",
        "TokenProvider",
        "Provider",
        "Configuration",
        "Config",
        "Filter",
    ),
}
HOSTED_NAMESPACE_SEGMENTS = {
    "bitbucket",
    "codeberg",
    "gitee",
    "github",
    "gitlab",
}
STRONG_LAYER_SEGMENTS = {
    "controller",
    "dao",
    "domain",
    "entity",
    "job",
    "listener",
    "persistence",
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


JAVA_TYPE_RE = re.compile(
    r"(?<![A-Za-z0-9_$])(?:@interface|class|interface|enum|record)\s+"
    r"(?P<name>[A-Za-z_$][A-Za-z0-9_$]*)"
)
KOTLIN_TYPE_RE = re.compile(
    r"(?<![A-Za-z0-9_])(?:class|interface|object|typealias)\s+"
    r"(?P<name>[A-Za-z_][A-Za-z0-9_]*)"
)
ANNOTATION_RE = re.compile(
    r"@(?:[A-Za-z_$][A-Za-z0-9_$]*\.)*"
    r"(?P<name>[A-Za-z_$][A-Za-z0-9_$]*)"
)
ENTITY_ANNOTATIONS = {"Document", "Entity"}
SPRING_APPLICATION_ANNOTATION = "SpringBootApplication"
PERSISTENCE_TECHNICAL_SUFFIXES = (
    "Configuration",
    "Config",
    "Converter",
    "MapperImpl",
    "Mapper",
    "Properties",
    "Utils",
    "Util",
)
PERSISTENCE_CONTAINER_SEGMENTS = {
    "entity",
    "jpa",
    "mongo",
    "mongodb",
    "persistence",
}
HELPER_PRIORITY_CATEGORIES = frozenset({"batch", "security"})


class PersistenceTypeRole(NamedTuple):
    entity_derived: bool
    helper_key: str | None


class CandidateClassification(NamedTuple):
    category: str
    key: str
    key_origin: str
    entity_derived: bool


class DomainIdentity(NamedTuple):
    module_root: str
    category: str
    key: str


class SupportingMember(NamedTuple):
    path: str
    module_root: str
    source_root: str
    relative_package: tuple[str, ...]
    stem: str
    helper_key: str | None


def _top_level_type_declarations(
    text: str, suffix: str
) -> dict[str, frozenset[str]]:
    pattern = JAVA_TYPE_RE if suffix.casefold() == ".java" else KOTLIN_TYPE_RE
    masked = source_code_only(text)
    declarations: dict[str, frozenset[str]] = {}
    cursor = 0
    declaration_boundary = 0
    depth = 0
    for match in pattern.finditer(masked):
        between = masked[cursor : match.start()]
        depth += between.count("{") - between.count("}")
        if depth == 0:
            header_start = max(
                declaration_boundary,
                masked.rfind("}", declaration_boundary, match.start()) + 1,
                masked.rfind(";", declaration_boundary, match.start()) + 1,
            )
            declarations[match.group("name")] = frozenset(
                annotation.group("name")
                for annotation in ANNOTATION_RE.finditer(
                    masked[header_start : match.start()]
                )
            )
            declaration_boundary = match.end()
        cursor = match.start()
    return dict(sorted(declarations.items()))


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


def _namespace_length(package: tuple[str, ...]) -> int:
    if package and _normalize_segment(package[0]) in TECHNICAL_ROOT_SEGMENTS:
        return 0
    if (
        len(package) >= 3
        and _normalize_segment(package[1]) in HOSTED_NAMESPACE_SEGMENTS
    ):
        return 3
    return min(2, len(package))


def _library_package_bases(
    packages: list[tuple[str, ...]],
) -> dict[tuple[str, ...], tuple[str, ...]]:
    packages_by_namespace: dict[tuple[str, ...], list[tuple[str, ...]]] = {}
    bases: dict[tuple[str, ...], tuple[str, ...]] = {}
    for package in packages:
        namespace_length = _namespace_length(package)
        if namespace_length == 0:
            bases[package] = ()
            continue
        namespace = tuple(part.casefold() for part in package[:namespace_length])
        packages_by_namespace.setdefault(namespace, []).append(package)
    for namespace_packages in packages_by_namespace.values():
        common = _common_prefix(namespace_packages, leave_one=False)
        namespace_length = _namespace_length(namespace_packages[0])
        base = (
            common
            if len(common) <= namespace_length
            else _common_prefix(namespace_packages, leave_one=True)
        )
        for package in namespace_packages:
            bases[package] = base
    return bases


def _source_boundary_category(package: tuple[str, ...]) -> str | None:
    for part in package[_namespace_length(package) :]:
        segment = _normalize_segment(part)
        if (
            segment in SCOPE_SEGMENTS
            or segment in LAYER_SEGMENTS
            or VERSION_SEGMENT_RE.fullmatch(segment)
        ):
            continue
        category = BOUNDARY_CATEGORIES.get(segment)
        if category in HELPER_PRIORITY_CATEGORIES:
            return category
    return None


def _scope_key(value: str, scope_prefixes: list[str]) -> str | None:
    key = _normalize_segment(value)
    for prefix in scope_prefixes:
        if key.startswith(prefix + "-"):
            key = key[len(prefix) + 1 :]
            break
    return key or None


def _type_key(
    stem: str, suffixes: tuple[str, ...], scope_prefixes: list[str]
) -> str | None:
    for suffix in suffixes:
        if stem.endswith(suffix) and len(stem) > len(suffix):
            return _scope_key(stem[: -len(suffix)], scope_prefixes)
    return None


def _entrypoint_key(stem: str, scope_prefixes: list[str]) -> str | None:
    return _type_key(stem, ENTRYPOINT_SUFFIXES, scope_prefixes)


def _integration_key(stem: str, scope_prefixes: list[str]) -> str | None:
    return _type_key(stem, INTEGRATION_SUFFIXES, scope_prefixes)


def _boundary_key(
    stem: str, category: str, scope_prefixes: list[str]
) -> str | None:
    return _type_key(
        stem,
        BOUNDARY_TYPE_SUFFIXES.get(category, ()),
        scope_prefixes,
    )


def _entity_key(stem: str, scope_prefixes: list[str]) -> str | None:
    value = stem[: -len("Entity")] if stem.endswith("Entity") else stem
    return _scope_key(value, scope_prefixes)


def _persistence_type_role(
    source_package: tuple[str, ...],
    relative_package: tuple[str, ...],
    stem: str,
    *,
    is_annotated_entity: bool,
) -> PersistenceTypeRole:
    source_normalized = {
        segment
        for part in source_package
        if (segment := _normalize_segment(part))
    }
    relative_normalized = [
        segment
        for part in relative_package
        if (segment := _normalize_segment(part))
    ]
    scope_prefixes = [
        segment for segment in relative_normalized if segment in SCOPE_SEGMENTS
    ]
    in_persistence_container = bool(
        source_normalized & PERSISTENCE_CONTAINER_SEGMENTS
    )
    helper_key = (
        _type_key(stem, PERSISTENCE_TECHNICAL_SUFFIXES, scope_prefixes)
        if in_persistence_container
        and not is_annotated_entity
        and not stem.endswith("Entity")
        else None
    )
    entity_derived = bool(
        is_annotated_entity
        or stem.endswith("Entity")
        or (
            in_persistence_container
            and helper_key is None
            and _entrypoint_key(stem, scope_prefixes) is None
            and _integration_key(stem, scope_prefixes) is None
        )
    )
    return PersistenceTypeRole(entity_derived, helper_key)


def _domain_type_family_key(
    raw_normalized: list[str],
    stem: str,
    scope_prefixes: list[str],
    *,
    is_entity: bool,
) -> str | None:
    persistence_family = bool(
        set(raw_normalized) & ({"domain"} | PERSISTENCE_CONTAINER_SEGMENTS)
    )
    if not is_entity and (
        not persistence_family
        or any(stem.endswith(suffix) for suffix in PERSISTENCE_TECHNICAL_SUFFIXES)
    ):
        return None
    return _entity_key(stem, scope_prefixes)


def _candidate_identity(
    relative_package: tuple[str, ...],
    stem: str,
    *,
    allow_type_fallback: bool = True,
    entity_derived: bool = False,
    source_boundary_category: str | None = None,
    boundary_fallbacks: frozenset[str] = frozenset(),
) -> CandidateClassification | None:
    raw_normalized = [
        segment for part in relative_package if (segment := _normalize_segment(part))
    ]
    scope_prefixes = [
        segment for segment in raw_normalized if segment in SCOPE_SEGMENTS
    ]
    category = "business"
    key = ""
    for segment in raw_normalized:
        if segment in SCOPE_SEGMENTS or segment in LAYER_SEGMENTS:
            continue
        if VERSION_SEGMENT_RE.fullmatch(segment):
            continue
        if segment in BOUNDARY_CATEGORIES:
            category = BOUNDARY_CATEGORIES[segment]
            continue
        key = segment
        break

    if category == "business" and source_boundary_category is not None:
        category = source_boundary_category

    key_origin = "package" if key else "type"
    integration_key = (
        _integration_key(stem, scope_prefixes) if allow_type_fallback else None
    )
    if integration_key:
        category = "integration"
        key = integration_key
        key_origin = "type"
    if not key and category == "business" and allow_type_fallback:
        for fallback in sorted(boundary_fallbacks):
            fallback_key = _boundary_key(stem, fallback, scope_prefixes)
            if fallback_key:
                category = fallback
                key = fallback_key
                key_origin = "type"
                break
    if not key and allow_type_fallback:
        key = _boundary_key(stem, category, scope_prefixes) or ""
    if not key and allow_type_fallback:
        entrypoint_key = _entrypoint_key(stem, scope_prefixes)
        family_key = _domain_type_family_key(
            raw_normalized,
            stem,
            scope_prefixes,
            is_entity=entity_derived,
        )
        if family_key and entity_derived:
            key = family_key
            key_origin = "type"
        else:
            key = entrypoint_key or family_key or ""
    if not key and category != "business":
        key = category
        key_origin = "boundary"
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
    return CandidateClassification(
        category,
        key,
        key_origin,
        entity_derived,
    )


def _has_domain_signal(
    relative_package: tuple[str, ...],
    stem: str,
    *,
    is_entity: bool = False,
    candidate_category: str = "business",
) -> bool:
    if candidate_category != "business":
        return True
    normalized = [
        segment for part in relative_package if (segment := _normalize_segment(part))
    ]
    category = "business"
    for segment in normalized:
        if segment in SCOPE_SEGMENTS or segment in LAYER_SEGMENTS:
            continue
        if VERSION_SEGMENT_RE.fullmatch(segment):
            continue
        if segment in BOUNDARY_CATEGORIES:
            category = BOUNDARY_CATEGORIES[segment]
            continue
        return True
    if category != "business":
        return True
    if is_entity or set(normalized) & STRONG_LAYER_SEGMENTS:
        return True
    return (
        _entrypoint_key(stem, []) is not None
        or _integration_key(stem, []) is not None
    )


def build_spring_domain_candidates(
    paths: list[str],
    entrypoints: list[str],
    *,
    declared_types: dict[str, tuple[str, ...]] | None = None,
    declared_annotations: dict[str, dict[str, frozenset[str]]] | None = None,
    module_roots: tuple[str, ...] | None = None,
    module_capabilities: dict[str, frozenset[str]] | None = None,
) -> list[dict]:
    scoped_module_roots = tuple(sorted(set(module_roots or ("",))))
    records = []
    for path in sorted(set(paths)):
        if not is_context_relevant_path(path):
            continue
        coordinates = _source_coordinates(path)
        if coordinates is not None:
            source_root, package, stem = coordinates
            type_names = (
                tuple(sorted(set(declared_types.get(path, ()))))
                if declared_types is not None
                else (stem,)
            )
            records.append(
                (
                    path,
                    module_owner(path, scoped_module_roots),
                    source_root,
                    package,
                    stem,
                    type_names,
                )
            )

    entrypoint_packages: dict[str, list[tuple[str, ...]]] = {}
    for path in entrypoints:
        coordinates = _source_coordinates(path)
        if coordinates is None:
            continue
        _, package, _ = coordinates
        module_root = module_owner(path, scoped_module_roots)
        entrypoint_packages.setdefault(module_root, []).append(package)

    packages_by_module: dict[str, list[tuple[str, ...]]] = {}
    for _, module_root, _, package, _, _ in records:
        packages_by_module.setdefault(module_root, []).append(package)
    base_packages: dict[tuple[str, tuple[str, ...]], tuple[str, ...]] = {}
    for module_root, packages in packages_by_module.items():
        module_entrypoints = entrypoint_packages.get(module_root, [])
        fallback_bases = _library_package_bases(packages)
        if module_entrypoints:
            for package in set(packages):
                prefixes = [
                    _common_prefix([entrypoint, package], leave_one=False)
                    for entrypoint in module_entrypoints
                ]
                entrypoint_base = max(
                    prefixes,
                    key=lambda prefix: (len(prefix), prefix),
                )
                base_packages[(module_root, package)] = (
                    entrypoint_base
                    if _namespace_length(package)
                    and len(entrypoint_base) >= _namespace_length(package)
                    else fallback_bases[package]
                )
            continue
        for package in packages:
            base_packages[(module_root, package)] = fallback_bases[package]

    identified = []
    unidentified = []
    for path, module_root, source_root, package, stem, type_names in records:
        if path in entrypoints and declared_types is None:
            continue
        base = base_packages[(module_root, package)]
        relative = package[len(base) :] if package[: len(base)] == base else package
        annotations_by_type = (
            declared_annotations.get(path, {})
            if declared_annotations is not None
            else {}
        )
        if path in entrypoints and declared_types is not None:
            application_types = {
                name
                for name in type_names
                if SPRING_APPLICATION_ANNOTATION
                in annotations_by_type.get(name, frozenset())
            }
            type_names = tuple(
                name
                for name in type_names
                if name not in (application_types or {stem})
            )
        names = (
            tuple((type_name, True) for type_name in type_names)
            if type_names
            else (() if declared_types is not None else ((stem, True),))
        )
        boundary_fallbacks = (
            frozenset({"batch"})
            if "batch"
            in (module_capabilities or {}).get(module_root, frozenset())
            else frozenset()
        )
        source_boundary_category = _source_boundary_category(package)
        for type_name, allow_type_fallback in names:
            is_annotated_entity = bool(
                ENTITY_ANNOTATIONS
                & annotations_by_type.get(type_name, frozenset())
            )
            role = _persistence_type_role(
                package,
                relative,
                type_name,
                is_annotated_entity=is_annotated_entity,
            )
            classification = _candidate_identity(
                relative,
                type_name,
                allow_type_fallback=allow_type_fallback,
                entity_derived=role.entity_derived,
                source_boundary_category=source_boundary_category,
                boundary_fallbacks=boundary_fallbacks,
            )
            has_boundary_suffix = bool(
                classification is not None
                and classification.category in HELPER_PRIORITY_CATEGORIES
                and _boundary_key(type_name, classification.category, []) is not None
            )
            if (
                allow_type_fallback
                and role.helper_key is not None
                and not has_boundary_suffix
            ):
                unidentified.append(
                    SupportingMember(
                        path,
                        module_root,
                        source_root,
                        relative,
                        type_name,
                        role.helper_key,
                    )
                )
                continue
            if classification is None:
                if allow_type_fallback:
                    unidentified.append(
                        SupportingMember(
                            path,
                            module_root,
                            source_root,
                            relative,
                            type_name,
                            None,
                        )
                    )
                continue
            identified.append(
                (
                    path,
                    module_root,
                    source_root,
                    classification,
                    _has_domain_signal(
                        relative,
                        type_name,
                        is_entity=classification.entity_derived,
                        candidate_category=classification.category,
                    ),
                )
            )

    raw_identities = {
        DomainIdentity(module_root, classification.category, classification.key)
        for _, module_root, _, classification, _ in identified
    }
    package_identities = {
        DomainIdentity(module_root, classification.category, classification.key)
        for _, module_root, _, classification, _ in identified
        if classification.key_origin == "package"
    }

    def canonical_identity(
        module_root: str,
        classification: CandidateClassification,
    ) -> DomainIdentity:
        identity = DomainIdentity(
            module_root,
            classification.category,
            classification.key,
        )
        if (
            classification.key_origin == "type"
            and not classification.entity_derived
        ):
            parents = sorted(
                (
                    parent
                    for parent in raw_identities
                    if parent.module_root == module_root
                    and (parent.category, parent.key)
                    != (classification.category, classification.key)
                    and len(parent.key) >= 3
                    and (
                        classification.key == parent.key
                        or classification.key.startswith(parent.key + "-")
                        or classification.key.endswith("-" + parent.key)
                    )
                    and parent.category == classification.category
                ),
                key=lambda parent: (
                    parent in package_identities,
                    classification.key == parent.key,
                    len(parent.key),
                    classification.key.startswith(parent.key + "-"),
                    parent.category,
                    parent.key,
                ),
            )
            if parents:
                identity = parents[-1]
        return identity

    normalized_identified = []
    business_entity_identities = set()
    for path, module_root, source_root, classification, signal in identified:
        identity = canonical_identity(module_root, classification)
        normalized_identified.append(
            (path, module_root, source_root, identity, signal)
        )
        if classification.category == "business" and classification.entity_derived:
            business_entity_identities.add(identity)

    normalized_identities = {
        identity for _, _, _, identity, _ in normalized_identified
    }
    for member in unidentified:
        raw_relative = [
            segment
            for part in member.relative_package
            if (segment := _normalize_segment(part))
        ]
        scope_prefixes = [
            segment for segment in raw_relative if segment in SCOPE_SEGMENTS
        ]
        stem_key = member.helper_key or _entity_key(member.stem, scope_prefixes)
        matches = sorted(
            (
                identity
                for identity in (
                    business_entity_identities
                    if member.helper_key is not None
                    else normalized_identities
                )
                if identity.module_root == member.module_root
                and (
                    stem_key == identity.key
                    or (
                        member.helper_key is None
                        and (
                            stem_key.startswith(identity.key + "-")
                            or stem_key.endswith("-" + identity.key)
                        )
                    )
                )
            ),
            key=lambda identity: (
                len(identity.key),
                identity.category,
                identity.key,
            ),
        )
        if matches:
            normalized_identified.append(
                (
                    member.path,
                    member.module_root,
                    member.source_root,
                    matches[-1],
                    False,
                )
            )

    grouped: dict[DomainIdentity, dict[str, object]] = {}
    for path, module_root, source_root, identity, signal in normalized_identified:
        candidate = grouped.setdefault(
            identity, {"members": set(), "source_roots": set(), "signal": False}
        )
        candidate["members"].add(path)
        candidate["source_roots"].add(source_root)
        candidate["signal"] = bool(candidate["signal"] or signal)

    # ponytail: package and top-level type heuristics cannot split multiple workflows
    # hidden behind one type; revisit when a complete candidate still spans verified domains.
    active_groups = [
        (identity, grouped_candidate)
        for identity, grouped_candidate in sorted(grouped.items())
        if grouped_candidate["signal"]
    ]

    candidates = []
    for identity, grouped_candidate in active_groups:
        module_root = identity.module_root
        category = identity.category
        key = identity.key
        members = tuple(sorted(grouped_candidate["members"]))
        fingerprint = hashlib.sha256(
            "\0".join(members).encode("utf-8", errors="surrogateescape")
        ).hexdigest()
        candidate_id = f"spring-domain:{category}:{key}"
        if module_root:
            readable_module = _normalize_segment(module_root.replace("/", "-")) or "root"
            module_hash = hashlib.sha256(
                module_root.encode("utf-8", errors="surrogateescape")
            ).hexdigest()[:6]
            candidate_id += f"@{readable_module}-{module_hash}"
        candidates.append(
            {
                "id": candidate_id,
                "fingerprint": fingerprint,
                "category": category,
                "key": key,
                "module_root": module_root or ".",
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
    (
        detected_profile,
        scoped_paths,
        module_roots,
        entrypoints,
        module_capabilities,
    ) = detect_project_profile_scope(root, commit)
    project_profile = profile if profile is not None else detected_profile
    if not project_profile or project_profile.get("id") != "spring":
        return []
    source_paths = [
        path
        for path in sorted(scoped_paths)
        if is_context_relevant_path(path) and _source_coordinates(path) is not None
    ]
    declarations = {
        path: _top_level_type_declarations(text, PurePosixPath(path).suffix)
        for path, text in git_show_many(root, commit, source_paths).items()
    }
    return build_spring_domain_candidates(
        scoped_paths,
        entrypoints,
        declared_types={path: tuple(types) for path, types in declarations.items()},
        declared_annotations=declarations,
        module_roots=module_roots,
        module_capabilities=module_capabilities,
    )


def public_domain_candidates(candidates: list[dict]) -> list[dict]:
    return [
        {
            "id": candidate["id"],
            "fingerprint": candidate["fingerprint"],
            "category": candidate["category"],
            "key": candidate["key"],
            "module_root": candidate["module_root"],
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
