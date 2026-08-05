from __future__ import annotations

from pathlib import Path

from project_context_index import parse_frontmatter
from project_context_markdown import (
    canonical_section_links,
    repo_relative_link_path,
)
from project_context_repository import is_generated_doc_path, read_text


def route_source_links(
    page: str,
    markdown: str,
) -> tuple[set[str], list[str]]:
    try:
        fields = parse_frontmatter(markdown)
    except ValueError as error:
        return set(), [f"{page}: {error}"]
    route_type = fields.get("type")
    heading = {"guide": "근거", "search": "시작 위치"}.get(
        route_type if isinstance(route_type, str) else ""
    )
    if heading is None:
        return set(), [f"{page}: route type must be guide or search"]
    links, link_errors = canonical_section_links(markdown, heading)
    errors = [f"{page}: {error}" for error in link_errors]
    sources: set[str] = set()
    for link in links:
        rel = repo_relative_link_path(page, link)
        if rel is None:
            errors.append(f"{page}: route source link escapes the repository: {link}")
        elif is_generated_doc_path(rel):
            errors.append(
                f"{page}: route source scope must not point to project-context: {link}"
            )
        else:
            sources.add(rel)
    return sources, errors


def collect_route_sources_by_page(
    root: Path,
    pages: list[str],
) -> dict[str, set[str]]:
    sources_by_page: dict[str, set[str]] = {}
    errors: list[str] = []
    for page in pages:
        path = root / page
        if path.is_symlink() or not path.is_file():
            errors.append(f"{page}: context route source must be a regular file")
            continue
        sources, route_errors = route_source_links(page, read_text(path))
        sources_by_page[page] = sources
        errors.extend(route_errors)
    if errors:
        raise ValueError("\n".join(errors))
    return sources_by_page
