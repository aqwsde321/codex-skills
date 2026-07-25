from __future__ import annotations

import errno
import hashlib
import io
import json
import os
import re
import subprocess
import tarfile
from pathlib import Path

from project_context_agents import (
    END_MARKER as AGENT_END_MARKER,
    START_MARKER as AGENT_START_MARKER,
)
from project_context_contract import SCHEMA_VERSION
from project_context_index import parse_frontmatter
from project_context_history import DEFAULT_HISTORY
from project_context_markdown import (
    iter_relative_link_targets as iter_relative_links,
    repo_relative_link_path,
)
from project_context_safety import (
    canonical_commit_oid,
    context_tree_symlinks,
    is_utc_millisecond_timestamp,
    require_expected_path,
    run_git_bytes,
    symlink_parent,
)

DEFAULT_DOC = "docs/project-context.md"
DEFAULT_DOC_DIR = "docs/project-context"
DEFAULT_METADATA = "docs/project-context/.metadata.json"
DEFAULT_TEMP_PLAN = "docs/project-context/_plan.md"
GIT_ARCHIVE_CHUNK_SIZE = 256
SNAPSHOT_EXCLUDED_PATHS = {DEFAULT_METADATA, DEFAULT_TEMP_PLAN, DEFAULT_HISTORY}
PLAN_SENTINEL = "# 프로젝트 컨텍스트 임시 계획"
LEGACY_PLAN_SENTINELS = ("# Project Context Draft Plan",)
UNMAPPED_START_MARKER = "<!-- project-context:unmapped:start -->"
UNMAPPED_END_MARKER = "<!-- project-context:unmapped:end -->"
COVERAGE_START_MARKER = "<!-- project-context:coverage:start -->"
COVERAGE_END_MARKER = "<!-- project-context:coverage:end -->"
DOMAIN_START_MARKER = "<!-- project-context:domains:start -->"
DOMAIN_END_MARKER = "<!-- project-context:domains:end -->"
LOCAL_CONTEXT_START_MARKER = "<!-- project-context:local-context:start -->"
LOCAL_CONTEXT_END_MARKER = "<!-- project-context:local-context:end -->"
HIGH_SIGNAL_PATHS = {
    "AGENTS.md",
    "CLAUDE.md",
    "README.md",
    "package.json",
    "pnpm-lock.yaml",
    "package-lock.json",
    "yarn.lock",
    "build.gradle",
    "settings.gradle",
    "pom.xml",
    "Cargo.toml",
    "Cargo.lock",
    "go.mod",
    "go.sum",
    "pyproject.toml",
    "requirements.txt",
    "Makefile",
    "justfile",
    "Dockerfile",
    "playbook.md",
    "SKILL.md",
}
HIGH_SIGNAL_PREFIXES = (
    ".github/",
    ".gitlab/",
    ".circleci/",
    "docs/",
    "config/",
    "scripts/",
    "bin/",
    "ops/",
    "test/",
    "tests/",
    "e2e/",
    "evals/",
    "schema/",
    "schemas/",
    "db/",
    "database/",
    "migrations/",
)

def safe_json_dumps(value, *, indent: int = 2) -> str:
    rendered = json.dumps(value, indent=indent, ensure_ascii=False)
    try:
        rendered.encode("utf-8")
    except UnicodeEncodeError:
        return json.dumps(value, indent=indent, ensure_ascii=True)
    return rendered


def markdown_scalar(value: object) -> str:
    return (
        str(value)
        .replace("%", "%25")
        .replace("\r", "%0D")
        .replace("\n", "%0A")
        .replace("<", "%3C")
        .replace(">", "%3E")
    )


def run_git(root: Path, args: list[str]) -> str:
    try:
        result = subprocess.run(
            ["git", "--no-pager", *args],
            cwd=root,
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
    except OSError as error:
        return str(error)
    return "\n".join(
        part.decode("utf-8", errors="backslashreplace").strip()
        for part in (result.stdout, result.stderr)
        if part.strip()
    )


def git_output(root: Path, args: list[str]) -> str | None:
    output = run_git(root, args).strip()
    return output or None


def git_show(root: Path, ref: str, path: str) -> str:
    output = run_git(root, ["show", f"{ref}:{path}"])
    if output.startswith("fatal:"):
        return ""
    return output


def git_show_many(root: Path, ref: str, paths: list[str]) -> dict[str, str]:
    texts: dict[str, str] = {}
    for offset in range(0, len(paths), GIT_ARCHIVE_CHUNK_SIZE):
        chunk = paths[offset : offset + GIT_ARCHIVE_CHUNK_SIZE]
        result = subprocess.run(
            ["git", "--no-pager", "archive", "--format=tar", ref, "--", *chunk],
            cwd=root,
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env={**os.environ, "GIT_LITERAL_PATHSPECS": "1"},
        )
        if result.returncode != 0:
            message = (
                result.stderr.decode(errors="replace").strip()
                or "unknown git error"
            )
            raise ValueError(f"git archive failed: {message}")
        with tarfile.open(fileobj=io.BytesIO(result.stdout), mode="r:") as archive:
            for member in archive.getmembers():
                if not member.isfile():
                    continue
                source = archive.extractfile(member)
                if source is not None:
                    texts[member.name] = source.read().decode(
                        "utf-8", errors="replace"
                    )
    return texts


def git_head(root: Path) -> tuple[str | None, str | None]:
    full = git_output(root, ["rev-parse", "HEAD"])
    short = git_output(root, ["rev-parse", "--short", "HEAD"])
    return full, short


def require_pinned_head(root: Path, source_commit: str) -> str:
    canonical_source_commit = canonical_commit_oid(root, source_commit)
    if canonical_source_commit is None:
        raise ValueError("source commit must be a canonical full commit ID")
    current_head, _ = git_head(root)
    if current_head != canonical_source_commit:
        raise ValueError(
            "HEAD changed since the project-context snapshot; restart from snapshot and plan"
        )
    return canonical_source_commit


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
    primary_path = root / primary_doc
    if primary_path.is_symlink():
        raise ValueError(f"primary context document must not be a symlink: {primary_doc}")
    if primary_path.exists() and not primary_path.is_file():
        raise ValueError(f"primary context document must be a regular file: {primary_doc}")
    docs = [primary_doc]
    doc_dir = root / DEFAULT_DOC_DIR
    symlinks = context_tree_symlinks(root, DEFAULT_DOC_DIR)
    if symlinks:
        raise ValueError(
            "context document tree must not contain symlinks: " + ", ".join(symlinks)
        )
    if doc_dir.exists() and doc_dir.is_dir():
        for path in sorted(doc_dir.rglob("*.md")):
            if not path.is_file():
                continue
            rel = path.relative_to(root).as_posix()
            if rel == DEFAULT_HISTORY:
                continue
            if rel not in docs:
                docs.append(rel)
    return docs


def read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def read_json(path: Path) -> dict | None:
    if path.is_symlink():
        return None
    try:
        raw = path.read_text(encoding="utf-8")
        value = json.loads(raw)
    except (OSError, json.JSONDecodeError):
        return None
    return value if isinstance(value, dict) else None


def is_structured_update_metadata(metadata: dict) -> bool:
    updated_at = metadata.get("updated_at")
    return (
        isinstance(updated_at, str)
        and is_utc_millisecond_timestamp(updated_at)
        and metadata.get("run_mode") in {"init", "update"}
    )


def summarize_update_metadata(metadata: dict | None) -> dict | None:
    if not metadata or not is_structured_update_metadata(metadata):
        return None
    result = {
        "updated_at": metadata["updated_at"].strip(),
        "run_mode": metadata["run_mode"],
    }
    source_commit = metadata.get("source_commit")
    if isinstance(source_commit, str) and source_commit.strip():
        result["source_commit"] = source_commit.strip()
    reviewed_commit = metadata.get("reviewed_commit")
    if isinstance(reviewed_commit, str) and reviewed_commit.strip():
        result["reviewed_commit"] = reviewed_commit.strip()
    return result


def load_last_update_metadata(root: Path, metadata_rel: str) -> tuple[dict | None, str | None]:
    if symlink_parent(root, metadata_rel):
        return None, None
    metadata = summarize_update_metadata(read_json(root / metadata_rel))
    if metadata:
        return metadata, metadata_rel
    return None, None


def read_source_commit_from_doc(root: Path, doc_rel: str) -> str | None:
    doc_path = root / doc_rel
    if doc_path.is_symlink() or not doc_path.is_file():
        return None
    source_commit = parse_frontmatter(read_text(doc_path)).get("source_commit")
    return source_commit.strip() if source_commit else None


def context_lineage_conflict(
    root: Path,
    doc_rel: str,
    metadata_rel: str,
) -> dict[str, str] | None:
    full_head, _ = git_head(root)
    if not full_head:
        return None
    document_ref = read_source_commit_from_doc(root, doc_rel)
    metadata = read_json(root / metadata_rel) or {}
    metadata_ref = metadata.get("source_commit")
    for source_name, source_ref in (
        (doc_rel, document_ref),
        (
            f"{metadata_rel}#source_commit",
            metadata_ref if isinstance(metadata_ref, str) else None,
        ),
    ):
        if not source_ref or not source_ref.strip():
            continue
        source = canonical_commit_oid(root, source_ref)
        if source is None:
            return {
                "source_commit": source_ref.strip(),
                "current_head": full_head,
                "source": source_name,
                "message": (
                    "cannot resolve existing project context source commit; "
                    "reinitialize the managed context before updating"
                ),
            }
        if not git_commit_is_ancestor(root, source, full_head):
            return {
                "source_commit": source,
                "current_head": full_head,
                "source": source_name,
                "message": (
                    "existing project context belongs to another Git history; "
                    "reinitialize the managed context before updating"
                ),
            }
    return None


def load_previous_context(root: Path, doc_rel: str, metadata_rel: str) -> tuple[str | None, str | None, str]:
    metadata_updated_at = None
    if not symlink_parent(root, metadata_rel):
        metadata = read_json(root / metadata_rel)
        if metadata and is_structured_update_metadata(metadata):
            source_commit = metadata.get("source_commit")
            valid_source_commit = (
                canonical_commit_oid(root, source_commit)
                if isinstance(source_commit, str)
                else None
            )
            reviewed_commit = metadata.get("reviewed_commit")
            valid_reviewed_commit = (
                canonical_commit_oid(root, reviewed_commit)
                if isinstance(reviewed_commit, str)
                else None
            )
            if (
                valid_source_commit
                and valid_reviewed_commit
                and git_commit_is_ancestor(root, valid_source_commit, valid_reviewed_commit)
                and git_commit_is_ancestor(root, valid_reviewed_commit, "HEAD")
            ):
                return valid_reviewed_commit, None, f"{metadata_rel}#reviewed_commit"
            if valid_source_commit:
                return valid_source_commit, None, f"{metadata_rel}#source_commit"
            metadata_updated_at = metadata["updated_at"].strip()
    source_commit = read_source_commit_from_doc(root, doc_rel)
    valid_document_source_commit = (
        canonical_commit_oid(root, source_commit) if source_commit else None
    )
    if valid_document_source_commit:
        return valid_document_source_commit, None, doc_rel
    if metadata_updated_at:
        return None, metadata_updated_at, metadata_rel
    return None, None, "none"


def parse_name_status_z(output: bytes) -> list[dict]:
    fields = output.split(b"\0")
    rows: list[dict] = []
    index = 0
    while index < len(fields):
        status_raw = fields[index].lstrip(b"\n")
        index += 1
        if not status_raw:
            continue
        status = status_raw.decode("ascii", errors="replace")
        if index >= len(fields):
            break
        old_or_path = fields[index].decode("utf-8", errors="backslashreplace")
        index += 1
        if status.startswith(("R", "C")):
            if index >= len(fields):
                break
            path = fields[index].decode("utf-8", errors="backslashreplace")
            index += 1
            rows.append({"status": status, "path": path, "old_path": old_or_path})
        else:
            rows.append({"status": status, "path": old_or_path})
    return rows


def parse_status_z(output: bytes) -> list[dict]:
    fields = output.split(b"\0")
    rows: list[dict] = []
    index = 0
    while index < len(fields):
        entry = fields[index]
        index += 1
        if not entry:
            continue
        if len(entry) < 4 or entry[2:3] != b" ":
            continue
        status = entry[:2].decode("ascii", errors="replace")
        path = entry[3:].decode("utf-8", errors="backslashreplace")
        if "R" in status or "C" in status:
            if index >= len(fields):
                break
            old_path = fields[index].decode("utf-8", errors="backslashreplace")
            index += 1
            rows.append({"status": status.strip() or status, "path": path, "old_path": old_path})
        else:
            rows.append({"status": status.strip() or status, "path": path})
    return rows


def collect_git_changes(
    root: Path,
    previous_commit: str | None,
    previous_updated_at: str | None,
) -> tuple[str, str, str, list[dict], str, list[dict]]:
    if previous_commit:
        commit_label = f"git log {previous_commit}..HEAD --name-status --oneline"
        commit_output = run_git(root, ["log", f"{previous_commit}..HEAD", "--name-status", "--oneline"])
        since_changes = parse_name_status_z(
            run_git_bytes(root, ["diff", "--name-status", "-z", f"{previous_commit}..HEAD"])
        )
        since_label = f"git diff --name-status {previous_commit}..HEAD"
    elif previous_updated_at:
        commit_label = f"git log --since {previous_updated_at} --name-status --oneline"
        commit_output = run_git(root, ["log", "--since", previous_updated_at, "--name-status", "--oneline"])
        since_changes = parse_name_status_z(
            run_git_bytes(
                root,
                ["log", "--since", previous_updated_at, "--format=", "--name-status", "-z"],
            )
        )
        since_label = commit_label
    else:
        commit_label = "git log --max-count=20 --name-status --oneline"
        commit_output = run_git(root, ["log", "--max-count=20", "--name-status", "--oneline"])
        since_changes = parse_name_status_z(
            run_git_bytes(root, ["log", "--max-count=20", "--format=", "--name-status", "-z"])
        )
        since_label = commit_label
    dirty_changes = parse_name_status_z(
        run_git_bytes(root, ["diff", "--name-status", "-z", "HEAD"])
    )
    return (
        commit_label,
        commit_output,
        since_label,
        since_changes,
        "git diff --name-status HEAD",
        dirty_changes,
    )


def collect_doc_sources(root: Path, docs: list[str]) -> dict[str, list[str]]:
    source_map: dict[str, list[str]] = {}
    for doc in docs:
        doc_path = root / doc
        if doc_path.is_symlink() or not doc_path.is_file():
            source_map[doc] = []
            continue
        sources: list[str] = []
        markdown = read_text(doc_path)
        for link in iter_relative_links(markdown):
            rel = repo_relative_link_path(doc, link)
            if rel is None:
                continue
            if rel == DEFAULT_DOC or rel.startswith(f"{DEFAULT_DOC_DIR}/"):
                continue
            if rel not in sources:
                sources.append(rel)
        source_map[doc] = sources
    return source_map


def is_high_signal(path: str) -> bool:
    return path in HIGH_SIGNAL_PATHS or path.startswith(HIGH_SIGNAL_PREFIXES)


def path_affects_source(change_path: str, source_path: str) -> bool:
    return (
        change_path == source_path
        or change_path.startswith(f"{source_path}/")
        or source_path.startswith(f"{change_path}/")
    )


def is_generated_doc_path(path: str) -> bool:
    return path == DEFAULT_DOC or path.startswith(f"{DEFAULT_DOC_DIR}/")


def is_generated_metadata_path(path: str) -> bool:
    return path in {DEFAULT_METADATA, DEFAULT_TEMP_PLAN, DEFAULT_HISTORY}


def strip_agent_reference(text: str) -> str:
    start = text.find(AGENT_START_MARKER)
    end = text.find(AGENT_END_MARKER)
    if start == -1 or end == -1 or start > end:
        return text.strip()
    end += len(AGENT_END_MARKER)
    return (text[:start].rstrip() + "\n" + text[end:].lstrip()).strip()


def is_agent_reference_only_committed_change(
    root: Path,
    path: str,
    previous_commit: str | None,
    current_commit: str | None,
) -> bool:
    if path not in {"AGENTS.md", "CLAUDE.md"}:
        return False
    old_text = git_show(root, previous_commit, path) if previous_commit else ""
    new_text = git_show(root, current_commit, path) if current_commit else ""
    return strip_agent_reference(old_text) == strip_agent_reference(new_text)


def is_agent_reference_only_worktree_change(
    root: Path, path: str, previous_commit: str | None
) -> bool:
    if path not in {"AGENTS.md", "CLAUDE.md"}:
        return False
    old_text = git_show(root, previous_commit, path) if previous_commit else ""
    new_text = read_text(root / path)
    return strip_agent_reference(old_text) == strip_agent_reference(new_text)


def is_agent_reference_only_history(root: Path, path: str, previous_commit: str) -> bool:
    if path not in {"AGENTS.md", "CLAUDE.md"}:
        return False
    commits = run_git(
        root, ["rev-list", "--reverse", f"{previous_commit}..HEAD", "--", path]
    ).splitlines()
    if not commits:
        return False
    for commit in commits:
        parent = git_output(root, ["rev-parse", f"{commit}^"])
        old_text = git_show(root, parent, path) if parent else ""
        new_text = git_show(root, commit, path)
        if strip_agent_reference(old_text) != strip_agent_reference(new_text):
            return False
    return True


def committed_source_change_paths(root: Path, previous_commit: str) -> list[str]:
    rows = parse_name_status_z(
        run_git_bytes(
            root,
            ["log", "--format=", "--name-status", "-z", f"{previous_commit}..HEAD"],
        )
    )
    changed_paths: list[str] = []
    for row in rows:
        for key in ("old_path", "path"):
            path = row.get(key)
            if not isinstance(path, str) or path in changed_paths:
                continue
            if is_generated_doc_path(path):
                continue
            if is_agent_reference_only_history(root, path, previous_commit):
                continue
            changed_paths.append(path)
    return changed_paths


def map_affected_docs(
    docs: list[str],
    source_map: dict[str, list[str]],
    changed_paths: list[str],
    primary_doc: str,
) -> tuple[dict[str, list[str]], list[str]]:
    affected: dict[str, list[str]] = {}
    unmapped: list[str] = []
    for changed_path in changed_paths:
        if is_generated_doc_path(changed_path):
            continue
        matched_docs = []
        for doc in docs:
            for source in source_map.get(doc, []):
                if path_affects_source(changed_path, source):
                    matched_docs.append(doc)
                    break
        if is_high_signal(changed_path) and primary_doc not in matched_docs:
            matched_docs.append(primary_doc)
        if not matched_docs:
            unmapped.append(changed_path)
            continue
        for doc in matched_docs:
            affected.setdefault(doc, []).append(changed_path)
    return affected, unmapped


def ignored_worktree_source_paths(
    root: Path,
    change_rows: list[dict] | None = None,
) -> list[str]:
    rows = change_rows
    if rows is None:
        rows = [
            *parse_name_status_z(
                run_git_bytes(root, ["diff", "--name-status", "-z", "HEAD"])
            ),
            *parse_status_z(
                run_git_bytes(
                    root,
                    ["status", "--porcelain=v1", "-z", "--untracked-files=all"],
                )
            ),
        ]
    paths: list[str] = []
    for row in rows:
        for key in ("old_path", "path"):
            path = row.get(key)
            if isinstance(path, str) and path not in paths:
                paths.append(path)
    return [
        path
        for path in paths
        if not is_generated_doc_path(path)
        and not is_agent_reference_only_worktree_change(root, path, "HEAD")
    ]


def dirty_generated_context_change_paths(root: Path) -> list[str]:
    rows = parse_status_z(
        run_git_bytes(
            root,
            ["status", "--porcelain=v1", "-z", "--untracked-files=all"],
        )
    )
    paths: list[str] = []
    for row in rows:
        for key in ("old_path", "path"):
            path = row.get(key)
            if (
                isinstance(path, str)
                and is_generated_doc_path(path)
                and not is_generated_metadata_path(path)
                and path not in paths
            ):
                paths.append(path)
    return paths


def docs_unchanged_for_recording(
    root: Path,
    previous_metadata: dict,
    if_changed: bool,
    before_hash: str | None,
    content_hash: str,
) -> bool:
    if not if_changed:
        return False
    previous_content_hash = previous_metadata.get("content_hash")
    if isinstance(previous_content_hash, str) and previous_content_hash:
        return previous_content_hash == content_hash
    return (
        bool(before_hash)
        and before_hash == content_hash
        and not dirty_generated_context_change_paths(root)
    )


def soft_diff_budget_warnings(
    source_change_paths: list[str],
    affected_docs: dict[str, list[str]],
    primary_doc: str,
) -> list[str]:
    warnings = []
    if 0 < len(source_change_paths) < 5 and len(affected_docs) > 2:
        warnings.append("fewer than 5 source files changed; update at most 1-2 docs unless current source proves broader impact")
    if len(affected_docs) > 3:
        warnings.append("more than 3 docs are affected; think deeply before broad edits and keep only source-tied changes")
    primary_changes = affected_docs.get(primary_doc, [])
    if primary_changes and all(not is_high_signal(path) for path in primary_changes):
        warnings.append("primary doc is affected only by non-high-signal changes; avoid editing the index unless top-level behavior, setup, or navigation changed")
    return warnings


def format_git_summary_section(command: str, output: str | None) -> str:
    text = output.strip() if isinstance(output, str) else ""
    return f"$ {command}\n{text if text else '(no output)'}"


def build_git_summary(plan: dict) -> str:
    sections = [
        format_git_summary_section(plan["git_status_label"], plan.get("git_status")),
        format_git_summary_section(plan["git_head_label"], plan.get("current_head") or "(unknown)"),
    ]
    if plan.get("missing_last_update_warning"):
        sections.append("No prior project-context update timestamp was found.")
    sections.append(format_git_summary_section(plan["commit_evidence_label"], plan.get("commit_evidence")))
    sections.append(format_git_summary_section(plan["dirty_changes_label"], run_git_block_from_changes(plan.get("dirty_changes", []))))
    return "\n\n".join(sections)


def run_git_block_from_changes(rows: list[dict]) -> str:
    if not rows:
        return ""
    lines = []
    for row in rows:
        status = row.get("status", "?")
        path = row.get("path", "")
        old_path = row.get("old_path")
        if old_path:
            lines.append(
                f"{status}\t{markdown_scalar(old_path)}\t{markdown_scalar(path)}"
            )
        else:
            lines.append(f"{status}\t{markdown_scalar(path)}")
    return "\n".join(lines)


def is_expected_snapshot_race_error(error: OSError) -> bool:
    return isinstance(error, (FileNotFoundError, IsADirectoryError, NotADirectoryError)) or error.errno in {
        errno.EISDIR,
        errno.ENOENT,
        errno.ENOTDIR,
    }


def snapshot_file_bytes(path: Path) -> bytes | None:
    try:
        if path.is_symlink() or not path.is_file():
            return None
        return path.read_bytes()
    except OSError:
        return None


def docs_content_hash(root: Path, docs: list[str]) -> str:
    digest = hashlib.sha256()
    seen_files: set[str] = set()

    def add_file(rel: str, path: Path) -> None:
        if rel in seen_files or rel in SNAPSHOT_EXCLUDED_PATHS:
            return
        content = snapshot_file_bytes(path)
        if content is None:
            return
        seen_files.add(rel)
        digest.update(f"file:{rel}".encode("utf-8"))
        digest.update(b"\0")
        digest.update(content)
        digest.update(b"\0")

    def add_directory(directory: Path) -> None:
        try:
            entries = sorted(directory.iterdir(), key=lambda path: path.name)
        except OSError as error:
            if is_expected_snapshot_race_error(error):
                digest.update("missing".encode("utf-8"))
                return
            raise
        for path in entries:
            try:
                rel = path.relative_to(root).as_posix()
            except ValueError:
                continue
            if rel in SNAPSHOT_EXCLUDED_PATHS or path.is_symlink():
                continue
            try:
                if path.is_dir():
                    digest.update(f"dir:{rel}".encode("utf-8"))
                    digest.update(b"\0")
                    add_directory(path)
                elif path.is_file():
                    add_file(rel, path)
            except OSError as error:
                if is_expected_snapshot_race_error(error):
                    continue
                raise

    primary_doc = docs[0] if docs else DEFAULT_DOC
    primary_path = root / primary_doc
    if primary_path.is_file():
        add_file(primary_doc, primary_path)

    doc_dir = root / DEFAULT_DOC_DIR
    if doc_dir.exists() and not doc_dir.is_symlink() and doc_dir.is_dir():
        add_directory(doc_dir)
    return digest.hexdigest()

def git_untracked_paths(root: Path, paths: list[str]) -> list[str]:
    unique_paths = sorted(set(paths))
    if not unique_paths:
        return []
    tracked = {
        os.fsdecode(path)
        for path in run_git_bytes(
            root,
            [
                "--literal-pathspecs",
                "ls-files",
                "-z",
                "--cached",
                "--",
                *unique_paths,
            ],
        ).split(b"\0")
        if path
    }
    return [path for path in unique_paths if path not in tracked]


def local_context_drift_paths(
    root: Path,
    docs: list[str],
    pages: list[str],
    indexes: list[str],
    doc_hashes: dict[str, str],
    index_hashes: dict[str, str],
    persisted_metadata: dict | None,
    doc_rel: str,
) -> list[str]:
    if not isinstance(persisted_metadata, dict) or not persisted_metadata:
        return git_untracked_paths(
            root,
            sorted(
                doc
                for doc in docs
                if doc != DEFAULT_TEMP_PLAN and (root / doc).is_file()
            ),
        )
    recorded_docs: set[str] = set()
    for field in ("pages", "indexes"):
        value = persisted_metadata.get(field)
        if isinstance(value, list):
            recorded_docs.update(path for path in value if isinstance(path, str))
    legacy_docs = persisted_metadata.get("docs")
    if (
        persisted_metadata.get("generator") == "project-context"
        and is_structured_update_metadata(persisted_metadata)
        and persisted_metadata.get("schema_version") != SCHEMA_VERSION
        and isinstance(legacy_docs, list)
    ):
        recorded_docs.update(
            path for path in legacy_docs if isinstance(path, str)
        )
    unrecorded = {
        doc
        for doc in docs
        if doc != DEFAULT_TEMP_PLAN
        and (root / doc).is_file()
        and doc not in recorded_docs
    }
    previous_doc_hashes = persisted_metadata.get("doc_hashes")
    previous_index_hashes = persisted_metadata.get("index_hashes")

    def changed_recorded_paths(
        paths: list[str],
        current_hashes: dict[str, str],
        previous_hashes: object,
    ) -> set[str]:
        previous = previous_hashes if isinstance(previous_hashes, dict) else {}
        return {
            path
            for path in paths
            if path in recorded_docs
            and (
                not isinstance(previous.get(path), str)
                or not re.fullmatch(r"[0-9a-f]{64}", previous[path])
                or previous[path] != current_hashes.get(path)
            )
        }

    changed_recorded = changed_recorded_paths(
        pages, doc_hashes, previous_doc_hashes
    ) | changed_recorded_paths(indexes, index_hashes, previous_index_hashes)
    return git_untracked_paths(root, sorted(unrecorded | changed_recorded))
