from __future__ import annotations

import hashlib
import re
import subprocess
from pathlib import PurePosixPath


DEFAULT_DOC = "docs/project-context.md"
DEFAULT_DOC_DIR = "docs/project-context"
MAX_COVERAGE_CANDIDATES = 64
MAX_SPLIT_DEPTH = 5
INITIAL_SPLIT_THRESHOLD = 120
SAMPLE_PATHS = 3

ATOMIC_ROOTS = (
    ".github",
    ".gitlab",
    ".circleci",
    "config",
    "db",
    "database",
    "docs",
    "e2e",
    "evals",
    "migrations",
    "ops",
    "schema",
    "schemas",
    "scripts",
    "test",
    "tests",
)
ATOMIC_NESTED_ROOTS = (
    "src/test",
    "src/tests",
    "src/integrationTest",
    "src/e2e",
)
FORCED_SPLIT_ROOTS = {
    "app",
    "apps",
    "backend",
    "client",
    "cmd",
    "frontend",
    "internal",
    "lib",
    "modules",
    "packages",
    "pkg",
    "server",
    "services",
    "src",
}
UNAMBIGUOUS_ARTIFACT_SEGMENTS = {
    ".dart_tool",
    ".build",
    ".gradle",
    ".git",
    ".idea",
    ".mypy_cache",
    ".next",
    ".pytest_cache",
    ".ruff_cache",
    ".terraform",
    ".tox",
    ".venv",
    ".vscode",
    "__pycache__",
    "generated",
    "generated-sources",
    "node_modules",
    "venv",
}
AMBIGUOUS_ARTIFACT_SEGMENTS = {"coverage", "dist", "out", "target"}
STRUCTURAL_ARTIFACT_SEGMENTS = {"build", "deriveddata", "pods"}
DOTNET_ARTIFACT_SEGMENTS = {"bin", "obj"}
ARTIFACT_DESCENDANT_SEGMENTS = {
    "classes",
    "debug",
    "lcov-report",
    "release",
    "reports",
    "test-results",
    "tmp",
}
MODULE_CONTAINER_ROOTS = {"apps", "cmd", "modules", "packages", "services"}
SOURCE_TREE_SEGMENTS = {
    "app",
    "apps",
    "docs",
    "internal",
    "lib",
    "src",
    "source",
    "test",
    "tests",
}
TRUSTED_SOURCE_ROOTS = FORCED_SPLIT_ROOTS | {
    "docs",
    "e2e",
    "evals",
    "ops",
    "scripts",
    "test",
    "tests",
}
BINARY_SUFFIXES = {
    ".7z",
    ".a",
    ".avi",
    ".class",
    ".bin",
    ".db",
    ".dylib",
    ".dll",
    ".eot",
    ".exe",
    ".flac",
    ".gif",
    ".gz",
    ".ico",
    ".jar",
    ".jpeg",
    ".jpg",
    ".m4a",
    ".mov",
    ".mp3",
    ".mp4",
    ".o",
    ".otf",
    ".pdf",
    ".pyc",
    ".pyo",
    ".png",
    ".so",
    ".sqlite",
    ".sqlite3",
    ".tar",
    ".tgz",
    ".ttf",
    ".wav",
    ".webm",
    ".webp",
    ".woff",
    ".woff2",
    ".zip",
}
SECRET_BASENAMES = {
    ".dockercfg",
    ".env",
    ".envrc",
    ".htpasswd",
    ".dockerconfigjson",
    "credentials",
    "credentials.json",
    "kubeconfig",
    "id_dsa",
    "id_ecdsa",
    "id_ed25519",
    "id_rsa",
    "secrets.json",
}
SENSITIVE_DOT_BASENAMES = {
    ".authinfo",
    ".git-credentials",
    ".netrc",
    ".npmrc",
    ".pypirc",
}
HIDDEN_SECRET_DIRECTORIES = {
    ".aws",
    ".credentials",
    ".gnupg",
    ".kube",
    ".secrets",
    ".ssh",
}
SECRET_CONFIG_TOKENS = {
    "cookie",
    "cookies",
    "credential",
    "credentials",
    "passwd",
    "password",
    "passwords",
    "secret",
    "secrets",
    "token",
    "tokens",
}
SECRET_CONFIG_PHRASES = {
    "api-key",
    "apikey",
    "access-key",
    "client-secret",
    "private-key",
    "secret-key",
    "signing-key",
    "service-account",
}
SECRET_COLLAPSED_PHRASES = {
    "accesskey",
    "apikey",
    "clientsecret",
    "privatekey",
    "secretkey",
    "serviceaccount",
    "signingkey",
}
CODE_SUFFIXES = {
    ".astro",
    ".c",
    ".cc",
    ".clj",
    ".cljs",
    ".cljc",
    ".cpp",
    ".cxx",
    ".cs",
    ".dart",
    ".ex",
    ".exs",
    ".erl",
    ".fs",
    ".fsx",
    ".go",
    ".gradle",
    ".groovy",
    ".h",
    ".hpp",
    ".hxx",
    ".hcl",
    ".hs",
    ".java",
    ".js",
    ".jsx",
    ".kt",
    ".kts",
    ".lua",
    ".m",
    ".mm",
    ".php",
    ".pl",
    ".pm",
    ".proto",
    ".py",
    ".pyi",
    ".r",
    ".rb",
    ".rs",
    ".scala",
    ".sh",
    ".sol",
    ".sql",
    ".swift",
    ".svelte",
    ".tf",
    ".ts",
    ".tsx",
    ".vue",
    ".zig",
}
DOCUMENT_SUFFIXES = {
    ".adoc",
    ".asciidoc",
    ".html",
    ".md",
    ".mdx",
    ".org",
    ".rst",
    ".txt",
}
SOURCE_DOCUMENT_SUFFIXES = CODE_SUFFIXES | DOCUMENT_SUFFIXES | {".css"}
SECRET_DATA_SUFFIXES = {
    "",
    ".bak",
    ".backup",
    ".conf",
    ".dat",
    ".env",
    ".ini",
    ".json",
    ".local",
    ".old",
    ".properties",
    ".toml",
    ".txt",
    ".xml",
    ".yaml",
    ".yml",
}
KNOWN_COVERAGE_ARTIFACT_SEGMENTS = {
    ".nyc_output",
    "htmlcov",
    "lcov-report",
    "reports",
}
SECRET_SUFFIXES = {
    ".der",
    ".asc",
    ".gpg",
    ".jks",
    ".key",
    ".keystore",
    ".p12",
    ".p7b",
    ".pem",
    ".pfx",
    ".ppk",
}
MANAGED_CONTEXT_ENTRYPOINTS = {"AGENTS.md", "CLAUDE.md"}
VENDORED_TOP_LEVEL_ROOTS = {
    "third-party",
    "third_party",
    "thirdparty",
    "vendor",
    "vendored",
}
UNAMBIGUOUS_VENDORED_SEGMENTS = {
    "third-party",
    "third_party",
    "thirdparty",
    "vendored",
}


def committed_tree_entries(
    root, commit: str
) -> dict[str, tuple[str, str, str]]:
    completed = subprocess.run(
        ["git", "--no-pager", "ls-tree", "-r", "-z", "--full-tree", commit],
        cwd=root,
        check=False,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    if completed.returncode != 0:
        message = completed.stderr.decode("utf-8", errors="backslashreplace").strip()
        raise ValueError(f"cannot inventory committed tree {commit}: {message}")
    entries: dict[str, tuple[str, str, str]] = {}
    for record in completed.stdout.split(b"\0"):
        meta, separator, path = record.partition(b"\t")
        fields = meta.decode("ascii", errors="replace").split()
        if separator and len(fields) == 3 and fields[0] != "120000" and fields[1] == "blob":
            mode, _, oid = fields
            decoded = path.decode("utf-8", errors="surrogateescape")
            entries[decoded] = (decoded, mode, oid)
    return dict(sorted(entries.items()))


def committed_tree_paths(root, commit: str) -> list[str]:
    return list(committed_tree_entries(root, commit))


def _normalized_sensitive_name(value: str) -> str:
    camel_split = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "-", value)
    return camel_split.lower().replace("_", "-").replace(".", "-")


def _has_sensitive_name(value: str) -> bool:
    normalized = _normalized_sensitive_name(value)
    tokens = {token for token in normalized.split("-") if token}
    collapsed = "".join(tokens)
    return bool(
        tokens & SECRET_CONFIG_TOKENS
        or any(phrase in normalized for phrase in SECRET_CONFIG_PHRASES)
        or any(phrase in collapsed for phrase in SECRET_COLLAPSED_PHRASES)
    )


def is_context_relevant_path(path: str) -> bool:
    if not path or path == DEFAULT_DOC or path.startswith(f"{DEFAULT_DOC_DIR}/"):
        return False
    if path in MANAGED_CONTEXT_ENTRYPOINTS:
        return False
    parts = PurePosixPath(path).parts
    if not parts or any(
        part.lower() in UNAMBIGUOUS_ARTIFACT_SEGMENTS
        for part in parts[:-1]
    ):
        return False
    if len(parts) > 1 and tuple(part.casefold() for part in parts[:2]) in {
        ("bin", "main"),
        ("bin", "test"),
    }:
        return False
    if parts[0].casefold() in VENDORED_TOP_LEVEL_ROOTS:
        return False
    basename = parts[-1]
    lowered = basename.lower()
    suffix = PurePosixPath(lowered).suffix
    lowered_directories = [part.lower() for part in parts[:-1]]
    framework_route_file = lowered in {
        "default.js",
        "default.jsx",
        "default.ts",
        "default.tsx",
        "error.js",
        "error.jsx",
        "error.ts",
        "error.tsx",
        "layout.js",
        "layout.jsx",
        "layout.ts",
        "layout.tsx",
        "loading.js",
        "loading.jsx",
        "loading.ts",
        "loading.tsx",
        "not-found.js",
        "not-found.jsx",
        "not-found.ts",
        "not-found.tsx",
        "page.js",
        "page.jsx",
        "page.ts",
        "page.tsx",
        "route.js",
        "route.ts",
        "template.js",
        "template.jsx",
        "template.ts",
        "template.tsx",
    }
    framework_route = framework_route_file and (
        lowered_directories[:1] == ["app"]
        or lowered_directories[:2] == ["src", "app"]
    )
    if any(
        part in UNAMBIGUOUS_VENDORED_SEGMENTS
        for part in lowered_directories
    ):
        return False
    if any(
        part == "vendor"
        and not framework_route
        and (
            (
                bool(lowered_directories)
                and lowered_directories[0] in {"assets", "public", "static", "web"}
            )
            or (
                bool(lowered_directories)
                and lowered_directories[0] in {"resources", "webapp", "wwwroot"}
            )
            or any(
                lowered_directories[offset : offset + 3]
                in (["src", "main", "resources"], ["src", "main", "webapp"])
                for offset in range(max(0, index - 2))
            )
            or (
                bool(
                    set(lowered_directories[:index])
                    & {"assets", "public", "static", "wwwroot"}
                )
            )
            or (
                index + 1 < len(lowered_directories)
                and (
                    lowered_directories[index + 1] == "modules.txt"
                    or "." in lowered_directories[index + 1]
                    or lowered_directories[index + 1]
                    in {"node_modules", "packages", "pkg"}
                )
            )
            or (
                (index + 1 < len(lowered_directories) and suffix == ".go")
                or PurePosixPath(lowered).stem
                in {"bootstrap", "dependency", "jquery", "lib", "library", "react"}
                or ".min." in lowered
            )
            or (index == len(lowered_directories) - 1 and lowered == "modules.txt")
        )
        for index, part in enumerate(lowered_directories)
    ):
        return False
    for index, part in enumerate(lowered_directories):
        if (
            index == 2
            and lowered_directories[0] in MODULE_CONTAINER_ROOTS
            and part in {*AMBIGUOUS_ARTIFACT_SEGMENTS, "build"}
            and not (part == "build" and framework_route_file)
        ):
            return False
        descendants = lowered_directories[index + 1 :]
        artifact_shaped = bool(
            set(descendants) & ARTIFACT_DESCENDANT_SEGMENTS
            or lowered.startswith(("generated.", "assemblyinfo."))
            or suffix in BINARY_SUFFIXES
        )
        if part in DOTNET_ARTIFACT_SEGMENTS and artifact_shaped:
            return False
        if part in {*AMBIGUOUS_ARTIFACT_SEGMENTS, "build"} and artifact_shaped:
            return False
    for index, part in enumerate(lowered_directories):
        if part not in STRUCTURAL_ARTIFACT_SEGMENTS:
            continue
        preceding = lowered_directories[:index]
        if (
            part == "build"
            and index == 1
            and preceding[0] in {"backend", "client", "frontend", "server"}
        ):
            return False
        if (
            part == "build"
            and preceding
            and preceding[0] in SOURCE_TREE_SEGMENTS | FORCED_SPLIT_ROOTS
            and suffix in CODE_SUFFIXES
        ):
            continue
        if not any(
            source in {"src", "source", "lib", "test", "tests"}
            for source in preceding
        ):
            return False
    for index, part in enumerate(lowered_directories):
        if part not in AMBIGUOUS_ARTIFACT_SEGMENTS:
            continue
        preceding = lowered_directories[:index]
        if part == "dist":
            if not any(source in {"source", "src"} for source in preceding):
                return False
            continue
        if index == 0:
            if (
                part == "coverage"
                and suffix in CODE_SUFFIXES
                and not (
                    set(lowered_directories[1:])
                    & KNOWN_COVERAGE_ARTIFACT_SEGMENTS
                )
            ):
                continue
            return False
        if not (
            index >= 2
            or (preceding and preceding[0] in FORCED_SPLIT_ROOTS)
            or any(source in SOURCE_TREE_SEGMENTS for source in preceding)
        ):
            return False
    if (
        lowered == ".ds_store"
        or lowered in SECRET_BASENAMES
        or lowered.startswith(".env")
        or lowered.endswith((".tfstate", ".tfstate.backup", ".tfvars"))
    ):
        return False
    if any(
        lowered == dotfile or lowered.startswith(f"{dotfile}.")
        for dotfile in SENSITIVE_DOT_BASENAMES
    ):
        return False
    if (
        lowered_directories
        and lowered_directories[-1] == ".docker"
        and (
            lowered == "config.json"
            or lowered.startswith("config.json.")
        )
    ):
        return False
    if any(
        lowered == key_name or lowered.startswith(f"{key_name}.")
        for key_name in ("id_dsa", "id_ecdsa", "id_ed25519", "id_rsa")
    ):
        return False
    if suffix == ".env":
        return False
    stem = PurePosixPath(basename).stem
    source_document = suffix in SOURCE_DOCUMENT_SUFFIXES
    trusted_root = lowered_directories[0] if lowered_directories else None
    if suffix in CODE_SUFFIXES and any(
        part in SOURCE_TREE_SEGMENTS for part in lowered_directories
    ):
        trusted_named_source = True
    elif trusted_root is None:
        trusted_named_source = suffix in CODE_SUFFIXES
    elif trusted_root == "docs":
        trusted_named_source = source_document
    elif trusted_root in TRUSTED_SOURCE_ROOTS:
        trusted_named_source = suffix not in SECRET_DATA_SUFFIXES
    else:
        trusted_named_source = False
    if any(
        directory in HIDDEN_SECRET_DIRECTORIES
        for directory in lowered_directories
    ):
        return False
    if any(
        _has_sensitive_name(directory)
        for directory in lowered_directories
    ) and not trusted_named_source:
        return False
    if (
        suffix in SECRET_SUFFIXES
        or (_has_sensitive_name(stem) and not trusted_named_source)
    ):
        return False
    return suffix not in BINARY_SUFFIXES


def _path_under(path: str, root: str) -> bool:
    return path == root or path.startswith(f"{root}/")


def _direct_members(paths: list[str], root: str) -> list[str]:
    depth = 0 if root == "." else len(PurePosixPath(root).parts)
    return [path for path in paths if len(PurePosixPath(path).parts) == depth + 1]


def _child_groups(paths: list[str], root: str) -> dict[str, list[str]]:
    depth = 0 if root == "." else len(PurePosixPath(root).parts)
    groups: dict[str, list[str]] = {}
    for path in paths:
        parts = PurePosixPath(path).parts
        if len(parts) <= depth:
            continue
        child = parts[depth]
        child_root = child if root == "." else f"{root}/{child}"
        groups.setdefault(child_root, []).append(path)
    return groups


def _candidate(root: str, scope: str, members: list[str]) -> dict:
    sorted_members = tuple(sorted(members))
    return {
        "id": f"{scope}:{_display_path(root)}",
        "fingerprint": _member_fingerprint(sorted_members),
        "kind": _candidate_kind(root, sorted_members),
        "root": root,
        "scope": scope,
        "file_count": len(sorted_members),
        "sample_paths": list(sorted_members[:SAMPLE_PATHS]),
        "member_paths": sorted_members,
    }


def _display_path(path: str) -> str:
    return (
        path.replace("%", "%25")
        .replace("\r", "%0D")
        .replace("\n", "%0A")
        .replace("<", "%3C")
        .replace(">", "%3E")
    )


def _member_fingerprint(members: tuple[str, ...]) -> str:
    return hashlib.sha256(
        "\0".join(members).encode("utf-8", errors="surrogateescape")
    ).hexdigest()


def _candidate_kind(root: str, members: tuple[str, ...]) -> str:
    probe = root if root != "." else (members[0] if members else root)
    if any(_path_under(probe, prefix) for prefix in ("test", "tests", "e2e", "evals", "src/test", "src/tests", "src/integrationTest", "src/e2e")):
        return "test"
    if any(_path_under(probe, prefix) for prefix in ("db", "database", "migrations", "schema", "schemas")):
        return "schema"
    if any(_path_under(probe, prefix) for prefix in (".github", ".gitlab", ".circleci", "ops", "scripts")):
        return "operations"
    if _path_under(probe, "docs"):
        return "docs"
    if _path_under(probe, "config"):
        return "config"
    return "source"


def _partition_tree(
    root: str,
    members: list[str],
    *,
    threshold: int,
    depth: int,
    force_split: bool = False,
) -> list[dict]:
    direct = _direct_members(members, root)
    children = _child_groups([path for path in members if path not in direct], root)

    while not direct and len(children) == 1:
        root, members = next(iter(sorted(children.items())))
        direct = _direct_members(members, root)
        children = _child_groups([path for path in members if path not in direct], root)

    can_split = (
        bool(children)
        and depth < MAX_SPLIT_DEPTH
        and (force_split or len(members) > threshold)
    )
    if not can_split:
        return [_candidate(root, "tree", members)]

    candidates: list[dict] = []
    if direct:
        candidates.append(_candidate(root, "files", direct))
    for child_root, child_members in sorted(children.items()):
        child_name = PurePosixPath(child_root).parts[0]
        child_force = (
            root == "." and child_name in FORCED_SPLIT_ROOTS and depth == 0
        )
        candidates.extend(
            _partition_tree(
                child_root,
                child_members,
                threshold=threshold,
                depth=depth + 1,
                force_split=child_force,
            )
        )
    return candidates


def _atomic_root(path: str) -> str | None:
    for root in ATOMIC_NESTED_ROOTS:
        if _path_under(path, root):
            return root
    first = PurePosixPath(path).parts[0]
    return first if first in ATOMIC_ROOTS else None


def _build_partition(paths: list[str], threshold: int) -> list[dict]:
    remaining = set(paths)
    candidates: list[dict] = []
    atomic_groups: dict[str, list[str]] = {}
    for path in paths:
        root = _atomic_root(path)
        if root is not None:
            atomic_groups.setdefault(root, []).append(path)
            remaining.discard(path)
    for root, members in sorted(atomic_groups.items()):
        candidates.append(_candidate(root, "tree", members))

    root_files = _direct_members(sorted(remaining), ".")
    if root_files:
        candidates.append(_candidate(".", "files", root_files))
        remaining.difference_update(root_files)
    if remaining:
        candidates.extend(
            _partition_tree(
                ".",
                sorted(remaining),
                threshold=threshold,
                depth=0,
                force_split=True,
            )
        )
    return sorted(candidates, key=lambda candidate: candidate["id"])


def _common_root(candidates: list[dict]) -> str:
    roots = [
        PurePosixPath(path).parts[:-1]
        for candidate in candidates
        for path in candidate["member_paths"]
    ]
    if not roots:
        return "."
    common: list[str] = []
    for parts in zip(*roots):
        if len(set(parts)) != 1:
            break
        common.append(parts[0])
    return "/".join(common) or "."


def _merge_candidate_pair(left: dict, right: dict) -> dict:
    members = sorted({*left["member_paths"], *right["member_paths"]})
    digest = _member_fingerprint(tuple(members))[:12]
    return _candidate(
        _common_root([left, right]),
        f"group-{digest}",
        members,
    )


def _root_ancestors(root: str) -> list[str]:
    if root == ".":
        return ["."]
    parts = PurePosixPath(root).parts
    return [".", *("/".join(parts[:depth]) for depth in range(1, len(parts) + 1))]


def _coalesce_to_cap(candidates: list[dict]) -> list[dict]:
    bounded = list(candidates)
    while len(bounded) > MAX_COVERAGE_CANDIDATES:
        buckets_by_depth: dict[int, dict[str, list[int]]] = {}
        for candidate_index, candidate in enumerate(bounded):
            for ancestor in _root_ancestors(candidate["root"]):
                depth = 0 if ancestor == "." else len(PurePosixPath(ancestor).parts)
                buckets_by_depth.setdefault(depth, {}).setdefault(
                    ancestor, []
                ).append(candidate_index)

        deepest = max(
            depth
            for depth, buckets in buckets_by_depth.items()
            if any(len(indices) >= 2 for indices in buckets.values())
        )
        reductions_needed = len(bounded) - MAX_COVERAGE_CANDIDATES
        paired: set[int] = set()
        merged: list[dict] = []
        for ancestor in sorted(buckets_by_depth[deepest]):
            ordered = sorted(
                buckets_by_depth[deepest][ancestor],
                key=lambda index: (
                    bounded[index]["file_count"],
                    bounded[index]["id"],
                ),
            )
            for offset in range(0, len(ordered) - 1, 2):
                if len(merged) >= reductions_needed:
                    break
                left_index = ordered[offset]
                right_index = ordered[offset + 1]
                paired.update((left_index, right_index))
                merged.append(
                    _merge_candidate_pair(
                        bounded[left_index], bounded[right_index]
                    )
                )
            if len(merged) >= reductions_needed:
                break
        if not merged:
            raise ValueError("repository coverage candidates cannot be bounded")
        bounded = [
            candidate
            for index, candidate in enumerate(bounded)
            if index not in paired
        ] + merged
    return sorted(bounded, key=lambda candidate: candidate["id"])


def build_coverage_candidates(paths: list[str]) -> list[dict]:
    relevant = sorted({path for path in paths if is_context_relevant_path(path)})
    candidates = _build_partition(relevant, INITIAL_SPLIT_THRESHOLD)
    if len(candidates) > MAX_COVERAGE_CANDIDATES:
        candidates = _coalesce_to_cap(candidates)

    seen: set[str] = set()
    for candidate in candidates:
        members = set(candidate["member_paths"])
        if seen & members:
            raise ValueError("repository coverage candidates overlap")
        seen.update(members)
    if seen != set(relevant):
        raise ValueError("repository coverage candidates do not cover the committed inventory")
    # ponytail: directory buckets reduce omissions but do not prove semantic-domain coverage;
    # revisit when a language-neutral symbol/domain classifier is available.
    return candidates


def coverage_candidates_at_commit(root, commit: str) -> list[dict]:
    return build_coverage_candidates(committed_tree_paths(root, commit))


def public_coverage_candidates(candidates: list[dict]) -> list[dict]:
    return [
        {
            "id": candidate["id"],
            "fingerprint": candidate["fingerprint"],
            "kind": candidate["kind"],
            "root": _display_path(candidate["root"]),
            "scope": candidate["scope"],
            "file_count": candidate["file_count"],
            "sample_paths": [
                _display_path(path) for path in candidate["sample_paths"]
            ],
        }
        for candidate in candidates
    ]


def coverage_candidate_map(candidates: list[dict]) -> dict[str, set[str]]:
    return {
        candidate["id"]: set(candidate["member_paths"])
        for candidate in candidates
    }
