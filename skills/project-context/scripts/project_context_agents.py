#!/usr/bin/env python3
from __future__ import annotations

import os
import sys

if __name__ == "__main__" and not sys.flags.dont_write_bytecode:
    os.execv(sys.executable, [sys.executable, "-B", *sys.argv])

import argparse
import re
import stat
from pathlib import Path
from urllib.parse import quote, unquote


SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from project_context_safety import (  # noqa: E402
    atomic_write_text,
    require_git_repository,
    require_regular_file_or_missing,
    run_git_bytes,
    symlink_parent,
)
from project_context_markdown import (  # noqa: E402
    visible_line_spans,
    visible_marker_spans,
)


START_MARKER = "<!-- project-context:start -->"
END_MARKER = "<!-- project-context:end -->"
SHARED_MARKER = "<!-- project-context:shared -->"
SHARED_LINK_RE = re.compile(
    r"^- \[공유 프로젝트 컨텍스트\]\(([^)\r\n]+)\)$",
    re.MULTILINE,
)
RUNTIME_GUIDANCE = """질문에 저장소 상대 경로나 basename이 명시돼도 pinned HEAD tree에서 유일하게 확인되는 실제 경로일 때만 프로젝트 컨텍스트 홈을 우회해 해당 source를 직접 조사한다. 존재하지 않는 경로, 여러 경로와 일치하는 basename, `주문 취소 경로` 같은 자연어는 일반 라우팅을 따른다. 영향 범위가 필요할 때만 source map에서 관련 guide 하나를 추가로 확인한다.
`routing` 결과는 primary route 하나만 연다. `guide_body_trusted`가 true인 guide는 그 route로 답하고 필요한 세부가 없을 때만 `source_paths`의 현재 source를 확인한다. search 또는 신뢰하지 못한 guide는 route의 안내와 `source_paths`로 현재 source를 조사한다. 후보 동률이면 JSON의 `read_when`으로 하나를 고르며 모든 route를 열지 않는다. lookup 실패 시 반환된 fallback 하나만 열고 현재 source를 확인한다."""
SECTION = f"""{START_MARKER}
## 프로젝트 컨텍스트

이 저장소의 Codex용 프로젝트 컨텍스트 문서는 `docs/project-context.md`에 있다.

다음 문서에서 시작한다.

- [프로젝트 컨텍스트](docs/project-context.md)

프로젝트 컨텍스트는 질문을 영역, route, 현재 source에 연결한다.
일반적인 프로젝트 질문에서는 project-context helper의 read-only `lookup --query`로 route를 고른다. lookup을 사용할 수 없거나 metadata가 invalid하면 반환된 fallback에서 시작한다. 모든 route를 미리 읽지 않는다. 사용자가 생성이나 갱신을 명시적으로 요청했거나 더 좁은 읽기 전용 요청 없이 `$project-context`를 직접 호출했을 때만 문서를 갱신한다. 문서 부재나 stale만으로 write하지 않는다.

{RUNTIME_GUIDANCE}
{END_MARKER}
"""


def shared_section(context_path: str) -> str:
    link = quote(context_path, safe="/._-")
    return f"""{START_MARKER}
{SHARED_MARKER}
## 프로젝트 컨텍스트

이 worktree는 다른 등록 worktree의 프로젝트 컨텍스트를 공유한다.

- [공유 프로젝트 컨텍스트]({link})

일반적인 프로젝트 질문에서는 project-context helper의 read-only `lookup --query`로 route를 고른다. lookup을 사용할 수 없거나 metadata가 invalid하면 반환된 fallback에서 시작한다. 모든 route를 미리 읽지 않는다.

{RUNTIME_GUIDANCE}

공유 문서의 source와 dependency 경로는 저장소 상대 경로로 해석해 현재 consumer root에 re-root한다. canonical worktree의 source 파일을 열지 않는다. 프로젝트 컨텍스트 생성·갱신은 이 worktree에서 실행하지 않고 canonical worktree에서만 실행한다.
{END_MARKER}
"""


def is_semantically_current_section(section: str, expected: str = SECTION) -> bool:
    return section.strip() == expected.strip()


def is_shared_section(section: str | None) -> bool:
    return bool(
        section
        and any(
            line == SHARED_MARKER
            for _, line, _, _ in visible_line_spans(section, {SHARED_MARKER})
        )
    )


def _shared_link_targets(section: str) -> list[str]:
    return [
        match.group(1)
        for _, line, _, _ in visible_line_spans(section)
        if (match := SHARED_LINK_RE.fullmatch(line))
    ]


def shared_agent_files(root: Path) -> list[str]:
    shared = []
    for name in ("AGENTS.md", "CLAUDE.md"):
        path = root / name
        if path.is_symlink():
            raise ValueError(f"{name} must not be a symlink")
        if path.is_file():
            sections = marked_sections(
                path.read_bytes().decode("utf-8")
            )
            if len(sections) > 1:
                raise ValueError(
                    f"{name} must contain at most one project-context section"
                )
            if sections and is_shared_section(sections[0]):
                shared.append(name)
    return shared


def marked_section(text: str) -> str | None:
    sections = marked_sections(text)
    return sections[0] if sections else None


def marked_sections(text: str) -> list[str]:
    spans, errors = visible_marker_spans(text, START_MARKER, END_MARKER)
    if errors:
        raise ValueError("invalid project-context markers: " + ", ".join(errors))
    return [text[start:end] for start, end in spans]


def shared_context_root(root: Path) -> Path | None:
    root = root.resolve()
    require_git_repository(root)
    targets: set[Path] = set()
    agent_modes: list[str] = []
    for name in ("AGENTS.md", "CLAUDE.md"):
        agent_path = root / name
        if agent_path.is_symlink():
            raise ValueError(f"{name} must not be a symlink")
        if not agent_path.is_file():
            continue
        sections = marked_sections(
            agent_path.read_bytes().decode("utf-8")
        )
        if len(sections) > 1:
            raise ValueError(
                f"{name} must contain at most one project-context section"
            )
        section = sections[0] if sections else None
        if not is_shared_section(section):
            agent_modes.append("local-or-missing")
            continue
        agent_modes.append("shared")
        matches = _shared_link_targets(section or "")
        if len(matches) != 1:
            raise ValueError(
                "shared project context section must contain exactly one canonical link"
            )
        decoded_target = unquote(matches[0])
        if not is_semantically_current_section(
            section or "", shared_section(decoded_target)
        ):
            raise ValueError("shared project context section is stale")
        target = Path(decoded_target)
        if target.is_absolute():
            raise ValueError("shared project context link must be relative")
        context = root / target
        parent_symlink = symlink_parent(root, target.as_posix())
        if parent_symlink:
            raise ValueError(
                f"shared project context link must not traverse a symlink: {parent_symlink}"
            )
        if context.is_symlink() or not context.is_file():
            raise ValueError(
                "shared project context home must be a regular non-symlink file"
            )
        resolved_context = context.resolve()
        canonical = resolved_context.parent.parent
        if resolved_context != canonical / "docs" / "project-context.md":
            raise ValueError(
                "shared project context link must target docs/project-context.md"
            )
        require_git_repository(canonical)
        if git_common_dir(canonical) != git_common_dir(root):
            raise ValueError(
                "shared project context must use the same Git common directory"
            )
        registered = {path.resolve() for path in registered_worktrees(root)}
        if root not in registered or canonical not in registered:
            raise ValueError(
                "shared project context must connect registered Git worktrees"
            )
        targets.add(canonical)
    if len(targets) > 1:
        raise ValueError("shared agent files must reference one canonical worktree")
    if targets and any(mode != "shared" for mode in agent_modes):
        raise ValueError("shared agent files must all use the same shared mode")
    return next(iter(targets), None)


def replace_sections(
    text: str,
    sections: list[tuple[int, int]],
    replacement: str = SECTION,
) -> tuple[str, bool]:
    parts = []
    cursor = 0
    inserted = False
    for start, end in sorted(sections):
        parts.append(text[cursor:start])
        if not inserted:
            parts.append(replacement.rstrip() + "\n")
            inserted = True
        cursor = end
    parts.append(text[cursor:])
    next_text = "".join(parts)
    return next_text, next_text != text


def replace_marked_section(text: str, replacement: str = SECTION) -> tuple[str, bool]:
    spans, errors = visible_marker_spans(text, START_MARKER, END_MARKER)
    if errors:
        raise ValueError("invalid project-context markers: " + ", ".join(errors))
    if spans:
        if (
            len(spans) == 1
            and is_semantically_current_section(
                text[spans[0][0] : spans[0][1]], replacement
            )
        ):
            return text, False
        return replace_sections(text, spans, replacement)
    separator = "" if not text else ("\n" if text.endswith("\n") else "\n\n")
    next_text = text + separator + replacement.rstrip() + "\n"
    return next_text, True


def remove_marked_section(text: str) -> tuple[str, bool]:
    spans, errors = visible_marker_spans(text, START_MARKER, END_MARKER)
    if errors:
        raise ValueError("invalid project-context markers: " + ", ".join(errors))
    if len(spans) > 1:
        raise ValueError("agent file must contain at most one project-context section")
    if not spans:
        return text, False
    start, end = spans[0]
    return text[:start] + text[end:], True


def _prepare_file(
    path: Path,
    create_if_missing: bool,
    section: str | None = None,
) -> tuple[str, bool, str | None]:
    replacement = section or SECTION
    if path.is_symlink():
        raise ValueError(f"{path.name} must not be a symlink")
    if not path.exists():
        if not create_if_missing:
            return "skipped-missing", False, None
        return "created", True, replacement
    if not path.is_file():
        raise ValueError(f"{path.name} must be a regular file")
    text = path.read_bytes().decode("utf-8")
    sections = marked_sections(text)
    if len(sections) > 1:
        raise ValueError(
            f"{path.name} must contain at most one project-context section"
        )
    current = sections[0] if sections else None
    if section is None and is_shared_section(current):
        return "current-shared", False, None
    next_text, changed = replace_marked_section(text, replacement)
    return ("updated", True, next_text) if changed else ("current", False, None)


def ensure_file(
    path: Path,
    create_if_missing: bool,
    section: str | None = None,
) -> tuple[str, bool]:
    status, changed, content = _prepare_file(path, create_if_missing, section)
    if changed and content is not None:
        atomic_write_text(path, content)
    return status, changed


def ensure_agent_files(root: Path, section: str | None = None) -> list[dict]:
    require_git_repository(root)
    agents_path = root / "AGENTS.md"
    claude_path = root / "CLAUDE.md"
    require_regular_file_or_missing(root, "AGENTS.md", "AGENTS.md")
    require_regular_file_or_missing(root, "CLAUDE.md", "CLAUDE.md")
    create_agents = not agents_path.exists() and not claude_path.exists()
    prepared = [
        (
            agents_path,
            *_prepare_file(
                agents_path, create_if_missing=create_agents, section=section
            ),
        ),
        (
            claude_path,
            *_prepare_file(claude_path, create_if_missing=False, section=section),
        ),
    ]
    results = []
    for path, status, changed, content in prepared:
        if changed and content is not None:
            atomic_write_text(path, content)
        results.append({"path": path.name, "status": status, "changed": changed})
    return results


def _shared_context_target(root: Path, section: str) -> Path | None:
    if not is_shared_section(section):
        return None
    matches = _shared_link_targets(section)
    if len(matches) != 1:
        raise ValueError(
            "shared project context section must contain exactly one canonical link"
        )
    target = Path(unquote(matches[0]))
    if target.is_absolute():
        raise ValueError("shared project context link must be relative")
    parent_symlink = symlink_parent(root, target.as_posix())
    if parent_symlink:
        raise ValueError(
            f"shared project context link must not traverse a symlink: {parent_symlink}"
        )
    return (root / target).resolve()


def prepare_agent_removals(
    root: Path,
    *,
    shared_context: Path | None = None,
    require_git: bool = True,
) -> list[dict]:
    root = root.resolve()
    if require_git:
        require_git_repository(root)
    for name in ("AGENTS.md", "CLAUDE.md"):
        require_regular_file_or_missing(root, name, name)

    actions = []
    expected_shared = shared_context.resolve() if shared_context else None
    for name in ("AGENTS.md", "CLAUDE.md"):
        path = root / name
        if not path.is_file():
            continue
        before = path.read_bytes()
        text = before.decode("utf-8")
        sections = marked_sections(text)
        if len(sections) > 1:
            raise ValueError(
                f"{name} must contain at most one project-context section"
            )
        if not sections:
            continue
        if expected_shared is not None:
            target = _shared_context_target(root, sections[0])
            if target != expected_shared:
                continue
        updated, changed = remove_marked_section(text)
        if changed:
            after = None if not updated.strip() else updated.encode("utf-8")
            actions.append(
                {
                    "worktree": root,
                    "path": path,
                    "before": before,
                    "after": after,
                }
            )
    return actions


def prepare_worktree_agent_removals(
    canonical: Path,
) -> tuple[list[dict], list[dict]]:
    canonical = canonical.resolve()
    require_git_repository(canonical)
    registered = registered_worktree_records(canonical)
    if canonical not in {record["path"].resolve() for record in registered}:
        raise ValueError("canonical must be a registered Git worktree")
    common_dir = git_common_dir(canonical)
    canonical_context = canonical / "docs" / "project-context.md"
    actions = []
    reports = []
    for record in registered:
        worktree = record["path"]
        prunable = record["prunable"]
        try:
            path_stat = worktree.lstat()
        except (FileNotFoundError, NotADirectoryError):
            if not prunable:
                raise ValueError(
                    f"registered non-prunable worktree is missing: {worktree}"
                )
            reports.append(
                {
                    "worktree": str(worktree),
                    "status": "skipped-invalid-git",
                    "reason": "registered worktree is not accessible",
                    "topology_state": "missing",
                    "prunable": prunable,
                }
            )
            continue
        except OSError as error:
            raise ValueError(
                f"registered worktree cannot be inspected: {worktree}: {error}"
            ) from error
        if not stat.S_ISDIR(path_stat.st_mode):
            raise ValueError(
                f"registered worktree path must be a real directory: {worktree}"
            )
        resolved = worktree.resolve()
        if prunable:
            if not resolved.is_dir():
                raise ValueError(
                    f"prunable worktree is not a directory: {worktree}"
                )
            planned = prepare_agent_removals(
                resolved,
                shared_context=canonical_context,
                require_git=False,
            )
            actions.extend(planned)
            reports.append(
                {
                    "worktree": str(worktree),
                    "status": "planned-prunable" if planned else "skipped-prunable",
                    "reason": "Git marks this registration as prunable",
                    "agent_files": [action["path"].name for action in planned],
                    "topology_state": "prunable-accessible",
                    "prunable": True,
                }
            )
            continue
        try:
            if not resolved.is_dir():
                raise ValueError("registered worktree is not a directory")
            require_git_repository(resolved)
            if git_common_dir(resolved) != common_dir:
                raise ValueError("Git common directory does not match canonical")
        except (OSError, ValueError) as error:
            raise ValueError(
                f"registered worktree validation failed: {worktree}: {error}"
            ) from error
        planned = prepare_agent_removals(
            resolved,
            shared_context=None if resolved == canonical else canonical_context,
        )
        actions.extend(planned)
        reports.append(
            {
                "worktree": str(worktree),
                "status": "planned" if planned else "unchanged",
                "agent_files": [action["path"].name for action in planned],
                "topology_state": "active",
                "prunable": False,
            }
        )
    return actions, reports


def git_common_dir(root: Path) -> Path:
    value = Path(
        os.fsdecode(run_git_bytes(root, ["rev-parse", "--git-common-dir"]).strip())
    )
    return (value if value.is_absolute() else root / value).resolve()


def registered_worktree_records(root: Path) -> list[dict]:
    output = run_git_bytes(root, ["worktree", "list", "--porcelain", "-z"])
    records = []
    for record in output.split(b"\0\0"):
        lines = [line for line in record.split(b"\0") if line]
        first = lines[0] if lines else b""
        if first.startswith(b"worktree "):
            records.append(
                {
                    "path": Path(
                        os.fsdecode(first.removeprefix(b"worktree "))
                    ),
                    "prunable": any(
                        line == b"prunable" or line.startswith(b"prunable ")
                        for line in lines[1:]
                    ),
                }
            )
    return records


def registered_worktrees(root: Path) -> list[Path]:
    return [record["path"] for record in registered_worktree_records(root)]


def share_with_worktrees(canonical: Path) -> list[dict]:
    canonical = canonical.resolve()
    if not canonical.is_dir():
        raise ValueError(
            f"canonical worktree must be a valid Git repository: {canonical}"
        )
    try:
        require_git_repository(canonical)
    except ValueError as error:
        raise ValueError(
            f"canonical worktree must be a valid Git repository: {canonical}: {error}"
        ) from error
    if canonical not in {path.resolve() for path in registered_worktrees(canonical)}:
        raise ValueError("canonical must be a registered Git worktree")
    context = canonical / "docs" / "project-context.md"
    parent_symlink = symlink_parent(canonical, "docs/project-context.md")
    if parent_symlink:
        raise ValueError(
            f"canonical project context parent must not be a symlink: {parent_symlink}"
        )
    if context.is_symlink() or not context.is_file():
        raise ValueError(
            "canonical project context must be a regular file: "
            f"{context}"
        )

    common_dir = git_common_dir(canonical)
    canonical_agent_files = ensure_agent_files(canonical, section=SECTION)
    results = []
    for worktree in registered_worktrees(canonical):
        resolved = worktree.resolve()
        try:
            require_git_repository(resolved)
            if git_common_dir(resolved) != common_dir:
                raise ValueError("Git common directory does not match canonical")
        except (OSError, ValueError) as error:
            results.append(
                {
                    "worktree": str(worktree),
                    "status": "skipped-invalid-git",
                    "reason": str(error),
                }
            )
            continue

        is_canonical = resolved == canonical
        if is_canonical:
            results.append(
                {
                    "worktree": str(worktree),
                    "status": "canonical",
                    "agent_files": canonical_agent_files,
                }
            )
            continue
        relative = Path(os.path.relpath(context, resolved)).as_posix()
        section = shared_section(relative)
        try:
            agent_files = ensure_agent_files(resolved, section=section)
        except (OSError, ValueError) as error:
            results.append(
                {
                    "worktree": str(worktree),
                    "status": "skipped-unsafe-agent",
                    "reason": str(error),
                }
            )
            continue
        results.append(
            {
                "worktree": str(worktree),
                "status": "linked",
                "agent_files": agent_files,
            }
        )
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description="Ensure top-level agent instruction files reference project context docs.")
    parser.add_argument("repo_root", nargs="?", default=".", help="Repository root.")
    parser.add_argument(
        "--share-worktrees",
        action="store_true",
        help="Link registered worktrees to one canonical project context.",
    )
    parser.add_argument(
        "--canonical",
        help="Canonical registered worktree. Defaults to repo_root.",
    )
    args = parser.parse_args()
    if args.canonical and not args.share_worktrees:
        parser.error("--canonical requires --share-worktrees")

    root = Path(args.canonical or args.repo_root).resolve()
    if not root.exists() or not root.is_dir():
        print(f"repo root is not a directory: {root}", file=sys.stderr)
        return 2

    try:
        results = (
            share_with_worktrees(root)
            if args.share_worktrees
            else ensure_agent_files(root)
        )
    except ValueError as error:
        print(str(error), file=sys.stderr)
        return 2

    for result in results:
        if args.share_worktrees:
            message = f"{result['worktree']}: {result['status']}"
            if result.get("reason"):
                message += f": {result['reason']}"
            print(message)
        else:
            print(f"{result['path']}: {result['status']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
