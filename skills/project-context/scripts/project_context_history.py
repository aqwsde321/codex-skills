from __future__ import annotations

import hashlib
import re
from pathlib import Path


DEFAULT_HISTORY = "docs/project-context/HISTORY.md"
HISTORY_MARKER = "<!-- project-context:history:v1 -->"
HISTORY_PREAMBLE = f"""# 프로젝트 컨텍스트 변경 이력

{HISTORY_MARKER}

문서가 실제 변경된 실행만 최신순으로 기록한다. `no-op` 검토는 기록하지 않는다.
"""
HISTORY_ENTRY_RE = re.compile(
    r"\A## (?P<timestamp>\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z) · "
    r"(?P<mode>init|update)\n\n"
    r"- 검토 기준: `(?:없음|[0-9a-f]{9})` → `(?:없음|[0-9a-f]{9})`\n"
    r"- 변경 문서 \((?P<doc_count>\d+)\): (?P<docs>[^\n]+)\n"
    r"- 변경 소스 \((?P<source_count>\d+)\): (?P<sources>[^\n]+)\Z"
)
PATH_SUMMARY_RE = re.compile(
    r"(?P<paths>`[^`\r\n]+`(?:, `[^`\r\n]+`){0,11})"
    r"(?:, 외 (?P<remaining>[1-9]\d*)개)?\Z"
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


def history_markdown_hash(markdown: str) -> str:
    return hashlib.sha256(markdown.encode("utf-8")).hexdigest()


def history_content_hash(root: Path) -> str | None:
    path = root / DEFAULT_HISTORY
    if path.is_symlink() or not path.is_file():
        return None
    try:
        return history_markdown_hash(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError):
        return None


def _validate_path_summary(summary: str, count: int, label: str) -> list[str]:
    if count == 0:
        return [] if summary == "없음" else [f"{label} count is zero but summary is not 없음"]
    match = PATH_SUMMARY_RE.fullmatch(summary)
    if match is None:
        return [f"{label} path summary has invalid syntax"]
    shown = match.group("paths").count("`") // 2
    remaining = int(match.group("remaining") or "0")
    if shown != min(count, MAX_RECORDED_PATHS) or shown + remaining != count:
        return [f"{label} count does not match path summary"]
    return []


def validate_history_markdown(markdown: str) -> list[str]:
    errors: list[str] = []
    if not markdown.startswith(HISTORY_PREAMBLE):
        errors.append("history marker or generated preamble is missing")
        return errors
    if markdown.count(HISTORY_MARKER) != 1:
        errors.append("history marker must appear exactly once")
    entries = markdown[len(HISTORY_PREAMBLE) :].strip().split("\n\n## ")
    if entries == [""]:
        errors.append("history must contain at least one generated entry")
        return errors
    timestamps: list[str] = []
    for index, entry in enumerate(entries):
        normalized = entry if index == 0 else "## " + entry
        match = HISTORY_ENTRY_RE.fullmatch(normalized)
        if match is None:
            errors.append(f"history entry {index + 1} has invalid generated structure")
            continue
        timestamps.append(match.group("timestamp"))
        errors.extend(
            _validate_path_summary(
                match.group("docs"), int(match.group("doc_count")), "changed docs"
            )
        )
        errors.extend(
            _validate_path_summary(
                match.group("sources"),
                int(match.group("source_count")),
                "changed sources",
            )
        )
    if len(timestamps) != len(set(timestamps)):
        errors.append("history entry timestamps must be unique")
    if timestamps != sorted(timestamps, reverse=True):
        errors.append("history entries must be newest first")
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
