from __future__ import annotations

import re
from pathlib import Path

from project_context_markdown import (
    iter_relative_link_targets,
    repo_relative_link_path,
)
from project_context_repository import is_generated_doc_path, read_text


def h2_section(markdown: str, heading_pattern: str) -> str:
    heading = re.search(rf"(?m)^##\s+{heading_pattern}\s*$", markdown)
    if not heading:
        return ""
    next_heading = re.search(r"(?m)^##\s+", markdown[heading.end() :])
    end = heading.end() + next_heading.start() if next_heading else len(markdown)
    return markdown[heading.end() : end]


def collect_evidence_sources_by_page(
    root: Path, pages: list[str]
) -> dict[str, set[str]]:
    sources_by_page: dict[str, set[str]] = {}
    for page in pages:
        path = root / page
        if path.is_symlink() or not path.is_file():
            continue
        sources: set[str] = set()
        for link in iter_relative_link_targets(h2_section(read_text(path), "근거")):
            rel = repo_relative_link_path(page, link)
            if rel is not None and not is_generated_doc_path(rel):
                sources.add(rel)
        sources_by_page[page] = sources
    return sources_by_page


def collect_evidence_sources(root: Path, pages: list[str]) -> set[str]:
    return set().union(*collect_evidence_sources_by_page(root, pages).values())
