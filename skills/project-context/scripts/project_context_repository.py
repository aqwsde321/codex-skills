from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
from pathlib import Path, PurePosixPath

from project_context_coverage import is_context_relevant_path
from project_context_safety import (
    canonical_commit_oid,
    context_tree_symlinks,
    require_expected_path,
    run_git_bytes,
    symlink_parent,
)


DEFAULT_DOC = "docs/project-context.md"
DEFAULT_DOC_DIR = "docs/project-context"
DEFAULT_METADATA = "docs/project-context/.metadata.json"
DEFAULT_TEMP_PLAN = "docs/project-context/_plan.json"
LEGACY_TEMP_PLAN = "docs/project-context/_plan.md"
LEGACY_HISTORY = "docs/project-context/HISTORY.md"
GIT_OBJECT_CHUNK_SIZE = 256
SNAPSHOT_EXCLUDED_PATHS = {
    DEFAULT_METADATA,
    DEFAULT_TEMP_PLAN,
    LEGACY_TEMP_PLAN,
    LEGACY_HISTORY,
}


def safe_json_dumps(value: object, *, indent: int = 2) -> str:
    rendered = json.dumps(value, indent=indent, ensure_ascii=False)
    try:
        rendered.encode("utf-8")
    except UnicodeEncodeError:
        return json.dumps(value, indent=indent, ensure_ascii=True)
    return rendered


def code_identifier_present(term: str, texts: dict[str, str]) -> bool:
    pattern = re.compile(rf"(?<![\w$]){re.escape(term)}(?![\w$])")
    return any(pattern.search(text) for text in texts.values())


def git_show(root: Path, ref: str, path: str) -> str:
    try:
        output = run_git_bytes(root, ["show", f"{ref}:{path}"])
    except ValueError:
        return ""
    return output.decode("utf-8", errors="replace")


def git_show_many(root: Path, ref: str, paths: list[str]) -> dict[str, str]:
    texts: dict[str, str] = {}
    for offset in range(0, len(paths), GIT_OBJECT_CHUNK_SIZE):
        chunk = paths[offset : offset + GIT_OBJECT_CHUNK_SIZE]
        tree = run_git_bytes(
            root,
            ["--literal-pathspecs", "ls-tree", "-r", "-z", "--full-tree", ref, "--", *chunk],
        )
        entries: list[tuple[str, str]] = []
        for record in tree.split(b"\0"):
            if not record:
                continue
            meta, separator, raw_path = record.partition(b"\t")
            fields = meta.decode("ascii", errors="replace").split()
            if not separator or len(fields) != 3:
                continue
            mode, object_type, oid = fields
            if mode != "120000" and object_type == "blob":
                entries.append((raw_path.decode("utf-8", errors="surrogateescape"), oid))
        if not entries:
            continue
        result = subprocess.run(
            ["git", "--no-pager", "cat-file", "--batch"],
            cwd=root,
            check=False,
            input="".join(f"{oid}\n" for _, oid in entries).encode("ascii"),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        if result.returncode != 0:
            message = result.stderr.decode(errors="replace").strip() or "unknown git error"
            raise ValueError(f"git cat-file failed: {message}")
        output = memoryview(result.stdout)
        cursor = 0
        for path, expected_oid in entries:
            line_end = result.stdout.find(b"\n", cursor)
            if line_end < 0:
                raise ValueError("git cat-file returned a truncated header")
            header = bytes(output[cursor:line_end]).decode("ascii", errors="replace")
            fields = header.split()
            if len(fields) != 3 or fields[0] != expected_oid or fields[1] != "blob":
                raise ValueError(f"git cat-file returned an invalid header: {header}")
            size = int(fields[2])
            start = line_end + 1
            end = start + size
            if end >= len(output) or output[end] != 0x0A:
                raise ValueError("git cat-file returned truncated content")
            texts[path] = bytes(output[start:end]).decode("utf-8", errors="replace")
            cursor = end + 1
    return texts


def git_head(root: Path) -> tuple[str | None, str | None]:
    try:
        full = os.fsdecode(run_git_bytes(root, ["rev-parse", "HEAD"]).strip())
        short = os.fsdecode(
            run_git_bytes(root, ["rev-parse", "--short", "HEAD"]).strip()
        )
    except ValueError:
        return None, None
    return full or None, short or None


def git_commit_is_ancestor(root: Path, ancestor: str, descendant: str) -> bool:
    try:
        result = subprocess.run(
            ["git", "--no-pager", "merge-base", "--is-ancestor", ancestor, descendant],
            cwd=root,
            check=False,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )
    except OSError:
        return False
    return result.returncode == 0


def discover_docs(root: Path, primary_doc: str) -> list[str]:
    require_expected_path("primary context document", primary_doc, DEFAULT_DOC)
    parent = symlink_parent(root, primary_doc)
    if parent:
        raise ValueError(f"managed path parent must not be a symlink: {parent}")
    primary_path = root / primary_doc
    if primary_path.is_symlink():
        raise ValueError(f"primary context document must not be a symlink: {primary_doc}")
    if primary_path.exists() and not primary_path.is_file():
        raise ValueError(f"primary context document must be a regular file: {primary_doc}")
    symlinks = context_tree_symlinks(root, DEFAULT_DOC_DIR)
    if symlinks:
        raise ValueError(
            "context document tree must not contain symlinks: " + ", ".join(symlinks)
        )
    docs = [primary_doc]
    directory = root / DEFAULT_DOC_DIR
    if directory.exists() and directory.is_dir():
        for path in sorted(directory.rglob("*.md")):
            if not path.is_file():
                continue
            rel = path.relative_to(root).as_posix()
            if rel not in {LEGACY_TEMP_PLAN, LEGACY_HISTORY} and rel not in docs:
                docs.append(rel)
    return docs


def read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return ""


def read_json(path: Path) -> dict | None:
    if path.is_symlink() or not path.is_file():
        return None
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return None
    return value if isinstance(value, dict) else None


def is_generated_doc_path(path: str) -> bool:
    return path == DEFAULT_DOC or path.startswith(f"{DEFAULT_DOC_DIR}/")


def git_worktree_change_paths(root: Path) -> list[str]:
    staged = run_git_bytes(
        root, ["diff", "--cached", "--name-only", "-z", "HEAD"]
    )
    unstaged = run_git_bytes(root, ["diff", "--name-only", "-z"])
    untracked = run_git_bytes(
        root, ["ls-files", "--others", "--exclude-standard", "-z"]
    )
    ignored = run_git_bytes(
        root,
        ["ls-files", "--others", "--ignored", "--exclude-standard", "-z"],
    )
    return sorted(
        {
            os.fsdecode(path)
            for path in (
                *staged.split(b"\0"),
                *unstaged.split(b"\0"),
                *untracked.split(b"\0"),
                *ignored.split(b"\0"),
            )
            if path
        }
    )


def _snapshot_file_bytes(path: Path) -> bytes | None:
    try:
        if path.is_symlink() or not path.is_file():
            return None
        return path.read_bytes()
    except OSError:
        return None


def docs_content_hash(root: Path, docs: list[str]) -> str:
    digest = hashlib.sha256()
    for rel in sorted(set(docs) - SNAPSHOT_EXCLUDED_PATHS):
        content = _snapshot_file_bytes(root / rel)
        if content is None:
            continue
        digest.update(f"file:{rel}".encode())
        digest.update(b"\0")
        digest.update(content)
        digest.update(b"\0")
    return digest.hexdigest()


def page_content_hashes(root: Path, paths: list[str]) -> dict[str, str]:
    return {
        rel: hashlib.sha256((root / rel).read_bytes()).hexdigest()
        for rel in sorted(paths)
        if not (root / rel).is_symlink() and (root / rel).is_file()
    }


def _validated_scope_paths(paths: list[str]) -> list[str]:
    normalized: list[str] = []
    for value in paths:
        path = PurePosixPath(value)
        if (
            not value
            or path.is_absolute()
            or ".." in path.parts
            or value != path.as_posix()
            or "\0" in value
        ):
            raise ValueError(f"route dependency must be repo-relative: {value}")
        normalized.append(value)
    return sorted(set(normalized))


def _git_paths(root: Path, args: list[str], scope_paths: list[str]) -> list[str]:
    output = run_git_bytes(root, ["--literal-pathspecs", *args, "--", *scope_paths])
    return sorted({os.fsdecode(path) for path in output.split(b"\0") if path})


def _relevant_paths(paths: list[str]) -> list[str]:
    return sorted(path for path in paths if is_context_relevant_path(path))


def _index_flagged_paths(root: Path, scope_paths: list[str]) -> list[str]:
    output = run_git_bytes(
        root,
        ["--literal-pathspecs", "ls-files", "-v", "-z", "--", *scope_paths],
    )
    flagged = []
    for record in output.split(b"\0"):
        if len(record) < 3 or record[1:2] != b" ":
            continue
        flag = chr(record[0])
        path = os.fsdecode(record[2:])
        if (flag == "S" or flag.islower()) and is_context_relevant_path(path):
            flagged.append(path)
    return sorted(set(flagged))


def route_scope_status(
    root: Path,
    source_commit: str,
    dependency_paths: list[str],
) -> dict[str, object]:
    scope_paths = _validated_scope_paths(dependency_paths)
    canonical_source = canonical_commit_oid(root, source_commit)
    ancestor = bool(
        canonical_source and git_commit_is_ancestor(root, canonical_source, "HEAD")
    )
    if not scope_paths or not ancestor:
        return {
            "trusted": False,
            "ancestor": ancestor,
            "committed_changes": [],
            "staged_changes": [],
            "unstaged_changes": [],
            "tracked_changes": [],
            "untracked_changes": [],
            "index_flagged_paths": [],
        }
    committed = _relevant_paths(
        _git_paths(
            root,
            ["diff", "--name-only", "-z", f"{canonical_source}..HEAD"],
            scope_paths,
        )
    )
    staged = _relevant_paths(
        _git_paths(
            root,
            ["diff", "--cached", "--name-only", "-z", "HEAD"],
            scope_paths,
        )
    )
    unstaged = _relevant_paths(
        _git_paths(root, ["diff", "--name-only", "-z"], scope_paths)
    )
    index_flagged = _index_flagged_paths(root, scope_paths)
    untracked = sorted(
        {
            path
            for path in [
                *_git_paths(
                    root,
                    ["ls-files", "--others", "--exclude-standard", "-z"],
                    scope_paths,
                ),
                *_git_paths(
                    root,
                    [
                        "ls-files",
                        "--others",
                        "--ignored",
                        "--exclude-standard",
                        "-z",
                    ],
                    scope_paths,
                ),
            ]
            if is_context_relevant_path(path)
        }
    )
    return {
        "trusted": not (
            committed or staged or unstaged or untracked or index_flagged
        ),
        "ancestor": True,
        "committed_changes": committed,
        "staged_changes": staged,
        "unstaged_changes": unstaged,
        "tracked_changes": sorted(set(staged) | set(unstaged)),
        "untracked_changes": untracked,
        "index_flagged_paths": index_flagged,
    }
