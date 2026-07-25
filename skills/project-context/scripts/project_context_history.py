from __future__ import annotations

import re
from pathlib import Path


DEFAULT_HISTORY = "docs/project-context/HISTORY.md"
HISTORY_MARKER = "<!-- project-context:history:v1 -->"
HISTORY_PREAMBLE = f"""# 프로젝트 컨텍스트 변경 이력

{HISTORY_MARKER}

문서가 실제 변경된 실행만 최신순으로 기록한다. `no-op` 검토는 기록하지 않는다.
"""
HISTORY_ENTRY_RE = re.compile(
    r"(?m)^## \d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z · (?:init|update)$"
)
MAX_RECORDED_PATHS = 12


def _inline_code(value: str) -> str:
    safe = (
        value.replace("%", "%25")
        .replace("`", "%60")
        .replace("\r", "%0D")
        .replace("\n", "%0A")
        .replace("<", "%3C")
        .replace(">", "%3E")
    )
    return f"`{safe}`"


def _short_commit(value: object) -> str:
    return str(value)[:9] if isinstance(value, str) and value else "없음"


def _format_paths(paths: list[str]) -> str:
    unique = sorted(set(paths))
    shown = unique[:MAX_RECORDED_PATHS]
    rendered = ", ".join(_inline_code(path) for path in shown) or "없음"
    remaining = len(unique) - len(shown)
    return f"{rendered}, 외 {remaining}개" if remaining else rendered


def validate_history_markdown(markdown: str) -> list[str]:
    errors: list[str] = []
    if not markdown.startswith(HISTORY_PREAMBLE):
        errors.append("history marker or generated preamble is missing")
        return errors
    if markdown.count(HISTORY_MARKER) != 1:
        errors.append("history marker must appear exactly once")
    if not HISTORY_ENTRY_RE.search(markdown):
        errors.append("history must contain at least one generated entry")
    return errors


def validate_history(root: Path) -> list[str]:
    path = root / DEFAULT_HISTORY
    if path.is_symlink():
        return [f"history must not be a symlink: {DEFAULT_HISTORY}"]
    if not path.exists():
        return []
    if not path.is_file():
        return [f"history must be a regular file: {DEFAULT_HISTORY}"]
    try:
        markdown = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        return [f"history is not readable UTF-8: {DEFAULT_HISTORY}: {error}"]
    return [
        f"{DEFAULT_HISTORY}: {error}"
        for error in validate_history_markdown(markdown)
    ]


def render_history_update(
    previous_markdown: str | None,
    *,
    updated_at: str,
    run_mode: str,
    previous_reviewed_commit: object,
    reviewed_commit: object,
    changed_docs: list[str],
    source_change_paths: list[str],
) -> str:
    if previous_markdown is not None:
        errors = validate_history_markdown(previous_markdown)
        if errors:
            raise ValueError(f"{DEFAULT_HISTORY}: " + "; ".join(errors))
        previous_entries = previous_markdown[len(HISTORY_PREAMBLE) :].lstrip("\n")
    else:
        previous_entries = ""
    entry = "\n".join(
        (
            f"## {updated_at} · {run_mode}",
            "",
            "- 검토 기준: "
            f"{_inline_code(_short_commit(previous_reviewed_commit))} → "
            f"{_inline_code(_short_commit(reviewed_commit))}",
            f"- 변경 문서 ({len(set(changed_docs))}): {_format_paths(changed_docs)}",
            f"- 변경 소스 ({len(set(source_change_paths))}): "
            f"{_format_paths(source_change_paths)}",
        )
    )
    return HISTORY_PREAMBLE + "\n" + entry + (
        "\n\n" + previous_entries.rstrip() if previous_entries else ""
    ) + "\n"
