#!/usr/bin/env python3
from __future__ import annotations

import os
import sys

if __name__ == "__main__" and not sys.flags.dont_write_bytecode:
    os.execv(sys.executable, [sys.executable, "-B", *sys.argv])

import argparse
import re
from pathlib import Path
from urllib.parse import quote


SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from project_context_safety import (  # noqa: E402
    atomic_write_text,
    require_git_repository,
    require_regular_file_or_missing,
    run_git_bytes,
)


START_MARKER = "<!-- project-context:start -->"
END_MARKER = "<!-- project-context:end -->"
SHARED_MARKER = "<!-- project-context:shared -->"
MARKED_SECTION_RE = re.compile(
    rf"{re.escape(START_MARKER)}.*?{re.escape(END_MARKER)}",
    re.DOTALL,
)
SECTION = f"""{START_MARKER}
## 프로젝트 컨텍스트

이 저장소의 Codex용 프로젝트 컨텍스트 문서는 `docs/project-context.md`에 있다.

다음 문서에서 시작한다.

- [프로젝트 컨텍스트](docs/project-context.md)

프로젝트 컨텍스트는 저장소 개요, 아키텍처, 주요 흐름, 도메인 개념, 운영, 연동, 검증 방법과 소스 근거를 담는다.
일반적인 프로젝트 질문에서는 프로젝트 컨텍스트를 먼저 읽고 필요한 링크만 따른다. 홈에서 시작해 영역 인덱스를 거치며 모든 개념 문서를 미리 읽지 않는다. 작업과 `read_when`이 맞는 문서만 연다. 컨텍스트가 없거나 오래됐거나 모호하거나 정확한 구현 확인이 필요하면 관련 소스를 확인한다. 현재 소스가 항상 우선하며 저장소의 코드 탐색 지침을 따른다. 사용자가 생성이나 갱신을 명시적으로 요청했거나 더 좁은 읽기 전용 요청 없이 `$project-context`를 직접 호출했을 때만 문서를 갱신한다. 문서가 없거나 오래됐다는 이유만으로 쓰기 권한이 생기지 않는다.
{END_MARKER}
"""


def shared_section(context_path: str) -> str:
    link = quote(context_path, safe="/._-")
    return f"""{START_MARKER}
{SHARED_MARKER}
## 프로젝트 컨텍스트

이 worktree는 다른 등록 worktree의 프로젝트 컨텍스트를 공유한다.

- [공유 프로젝트 컨텍스트]({link})

공유 문서는 기준선으로만 사용한다. 같은 canonical 문서 디렉터리의 `.metadata.json`에서 `source_commit`을 읽고 `git merge-base --is-ancestor <source_commit> HEAD`가 성공할 때만 현재 worktree의 기준선으로 사용한다. 실패하면 현재 소스를 우선하고 공유 문서를 오래된 것으로 취급한다. 프로젝트 컨텍스트 생성·갱신은 이 worktree에서 실행하지 않고 canonical worktree에서만 실행한다.
{END_MARKER}
"""


def is_semantically_current_section(section: str, expected: str = SECTION) -> bool:
    return section.strip() == expected.strip()


def is_shared_section(section: str | None) -> bool:
    return bool(section and SHARED_MARKER in section)


def shared_agent_files(root: Path) -> list[str]:
    shared = []
    for name in ("AGENTS.md", "CLAUDE.md"):
        path = root / name
        if path.is_file() and not path.is_symlink():
            section = marked_section(path.read_text(encoding="utf-8", errors="replace"))
            if is_shared_section(section):
                shared.append(name)
    return shared


def marked_section(text: str) -> str | None:
    match = MARKED_SECTION_RE.search(text)
    return match.group(0) if match else None


def replace_sections(
    text: str,
    sections: list[re.Match],
    replacement: str = SECTION,
) -> tuple[str, bool]:
    parts = []
    cursor = 0
    inserted = False
    for section in sorted(sections, key=lambda match: match.start()):
        prefix = text[cursor : section.start()].rstrip()
        if prefix:
            parts.append(prefix)
        if not inserted:
            parts.append(replacement.rstrip())
            inserted = True
        cursor = section.end()
    suffix = text[cursor:].lstrip()
    if suffix:
        parts.append(suffix)
    next_text = "\n\n".join(parts).rstrip() + "\n"
    return next_text, next_text != text


def replace_marked_section(text: str, replacement: str = SECTION) -> tuple[str, bool]:
    marked_sections = list(MARKED_SECTION_RE.finditer(text))
    if marked_sections:
        if (
            len(marked_sections) == 1
            and is_semantically_current_section(
                marked_sections[0].group(0), replacement
            )
        ):
            return text, False
        return replace_sections(text, marked_sections, replacement)
    next_text = text.rstrip()
    if next_text:
        next_text += "\n\n"
    next_text += replacement.rstrip() + "\n"
    return next_text, True


def ensure_file(
    path: Path,
    create_if_missing: bool,
    section: str | None = None,
) -> tuple[str, bool]:
    replacement = section or SECTION
    if path.is_symlink():
        raise ValueError(f"{path.name} must not be a symlink")
    if not path.exists():
        if not create_if_missing:
            return "skipped-missing", False
        atomic_write_text(path, replacement)
        return "created", True
    if not path.is_file():
        raise ValueError(f"{path.name} must be a regular file")
    text = path.read_text(encoding="utf-8", errors="replace")
    current = marked_section(text)
    if section is None and is_shared_section(current):
        return "current-shared", False
    next_text, changed = replace_marked_section(text, replacement)
    if changed:
        atomic_write_text(path, next_text)
        return "updated", True
    return "current", False


def ensure_agent_files(root: Path, section: str | None = None) -> list[dict]:
    require_git_repository(root)
    agents_path = root / "AGENTS.md"
    claude_path = root / "CLAUDE.md"
    require_regular_file_or_missing(root, "AGENTS.md", "AGENTS.md")
    require_regular_file_or_missing(root, "CLAUDE.md", "CLAUDE.md")
    create_agents = not agents_path.exists() and not claude_path.exists()
    results = []
    status, changed = ensure_file(
        agents_path, create_if_missing=create_agents, section=section
    )
    results.append({"path": "AGENTS.md", "status": status, "changed": changed})
    status, changed = ensure_file(
        claude_path, create_if_missing=False, section=section
    )
    results.append({"path": "CLAUDE.md", "status": status, "changed": changed})
    return results


def git_common_dir(root: Path) -> Path:
    value = Path(
        os.fsdecode(run_git_bytes(root, ["rev-parse", "--git-common-dir"]).strip())
    )
    return (value if value.is_absolute() else root / value).resolve()


def registered_worktrees(root: Path) -> list[Path]:
    output = run_git_bytes(root, ["worktree", "list", "--porcelain", "-z"])
    paths = []
    for record in output.split(b"\0\0"):
        first = record.split(b"\0", 1)[0]
        if first.startswith(b"worktree "):
            paths.append(Path(os.fsdecode(first.removeprefix(b"worktree "))))
    return paths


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
    context = canonical / "docs" / "project-context.md"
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
        except ValueError as error:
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
