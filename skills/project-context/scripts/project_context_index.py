from __future__ import annotations

import json
import os
import re
import unicodedata
from pathlib import Path, PurePosixPath
from urllib.parse import quote

from project_context_contract import ROUTE_TYPES
from project_context_markdown import visible_heading_positions, visible_marker_spans


INDEX_START_MARKER = "<!-- project-context:index:start -->"
INDEX_END_MARKER = "<!-- project-context:index:end -->"
DOC_DIR = "docs/project-context"
AREA_INDEX_GENERATOR = "project-context-index"
FRONTMATTER_RE = re.compile(r"\A---\r?\n.*?\r?\n---\r?\n", re.DOTALL)
INDEX_FIELD_LIMITS = {
    "title": 80,
    "description": 160,
    "read_when": 160,
}
ROUTE_FIELD_LIMITS = {
    "id": 120,
    "type": 10,
    **INDEX_FIELD_LIMITS,
}
ROUTE_TERM_FIELDS = ("user_terms", "canonical_terms", "code_terms")
ROUTE_ONLY_FIELDS = frozenset(
    {"id", "type", "context_path", *ROUTE_TERM_FIELDS}
)
AREA_TITLES = {
    "architecture": "아키텍처",
    "domain": "도메인",
    "domains": "도메인",
    "integration": "연동",
    "integrations": "연동",
    "operation": "운영",
    "operations": "운영",
    "test": "테스트",
    "testing": "테스트",
    "workflow": "워크플로",
    "workflows": "워크플로",
}
PLAIN_TEXT_CONTROL_RE = re.compile(r"[*_~`\[\]<>]")
ROUTE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
DISPLAY_TEXT_FIELDS = frozenset({"title", "description", "read_when"})
CODE_TERM_LIMIT = 120
TEXT_TERM_LIMIT = 160
MAX_TERMS_PER_FIELD = 32
MAX_ROUTE_TERMS = 64


def parse_frontmatter(markdown: str) -> dict[str, object]:
    match = FRONTMATTER_RE.match(markdown)
    if not match:
        return {}
    fields: dict[str, object] = {}
    for line in match.group(0).splitlines()[1:-1]:
        key, separator, value = line.partition(":")
        if not separator:
            continue
        key = key.strip()
        value = value.strip()
        if key in ROUTE_TERM_FIELDS:
            try:
                parsed = json.loads(value)
            except json.JSONDecodeError as error:
                raise ValueError(
                    f"frontmatter {key} must be a JSON-compatible array"
                ) from error
            if not isinstance(parsed, list):
                raise ValueError(
                    f"frontmatter {key} must be a JSON-compatible array"
                )
            fields[key] = parsed
        else:
            fields[key] = value.strip("'\"")
    return fields


def set_frontmatter_field(markdown: str, key: str, value: str) -> str:
    match = FRONTMATTER_RE.match(markdown)
    if not match:
        raise ValueError("document must have YAML frontmatter")
    frontmatter = match.group(0)
    field_re = re.compile(rf"(?m)^{re.escape(key)}[ \t]*:[^\r\n]*(\r?)$")
    replacement = f"{key}: {value}"
    if field_re.search(frontmatter):
        next_frontmatter = field_re.sub(
            lambda match: replacement + match.group(1), frontmatter, count=1
        )
    else:
        newline = "\r\n" if frontmatter.startswith("---\r\n") else "\n"
        closing = frontmatter.rfind(f"---{newline}")
        next_frontmatter = (
            frontmatter[:closing]
            + replacement
            + newline
            + frontmatter[closing:]
        )
    return next_frontmatter + markdown[match.end() :]


def escape_markdown_label(value: str) -> str:
    return value.replace("\\", "\\\\").replace("[", "\\[").replace("]", "\\]")


def area_index_for_route(doc: str) -> str | None:
    path = PurePosixPath(doc)
    if path.is_absolute() or ".." in path.parts or path.as_posix() != doc:
        return None
    doc_dir = PurePosixPath(DOC_DIR)
    try:
        relative = path.relative_to(doc_dir)
    except ValueError:
        return None
    if len(relative.parts) != 2 or relative.name in {"index.md", "_plan.md"}:
        return None
    return (doc_dir / relative.parts[0] / "index.md").as_posix()


def wiki_inventory(
    docs: list[str],
    primary_doc: str,
    *,
    require_indexes: bool = True,
) -> dict[str, object]:
    routes: list[str] = []
    indexes: list[str] = []
    flat_pages: list[str] = []
    errors: list[str] = []
    doc_dir = PurePosixPath(DOC_DIR)

    for doc in sorted(set(docs)):
        if doc == primary_doc:
            continue
        path = PurePosixPath(doc)
        try:
            relative = path.relative_to(doc_dir)
        except ValueError:
            errors.append(f"{doc}: context page must be under {DOC_DIR}/")
            continue
        if len(relative.parts) == 1:
            flat_pages.append(doc)
            continue
        if len(relative.parts) != 2:
            errors.append(
                f"{doc}: context navigation depth must be area/index or area/route"
            )
            continue
        if relative.name == "index.md":
            indexes.append(doc)
        else:
            routes.append(doc)

    expected_indexes = sorted(
        {
            area_index
            for route in routes
            if (area_index := area_index_for_route(route)) is not None
        }
    )
    if require_indexes:
        for index in sorted(set(expected_indexes) - set(indexes)):
            errors.append(f"{index}: missing area index")
        for index in sorted(set(indexes) - set(expected_indexes)):
            errors.append(f"{index}: empty area index is not allowed")
    for flat_page in flat_pages:
        errors.append(
            f"{flat_page}: flat route must move to {DOC_DIR}/<area>/<route>.md"
        )

    return {
        "pages": [primary_doc, *routes],
        "routes": routes,
        "indexes": indexes,
        "expected_indexes": expected_indexes,
        "flat_pages": flat_pages,
        "errors": errors,
    }


def validate_entry_fields(
    doc: str,
    fields: dict[str, object],
    limits: dict[str, int],
) -> tuple[dict[str, str], list[str]]:
    values: dict[str, str] = {}
    errors: list[str] = []
    for field, limit in limits.items():
        raw_value = fields.get(field, "")
        value = raw_value.strip() if isinstance(raw_value, str) else ""
        if not value:
            errors.append(f"{doc}: missing context metadata: {field}")
            continue
        if len(value) > limit:
            errors.append(f"{doc}: context metadata {field} exceeds {limit} characters")
            continue
        if field in DISPLAY_TEXT_FIELDS and (
            PLAIN_TEXT_CONTROL_RE.search(value)
            or any(
                unicodedata.category(character).startswith("C")
                for character in value
            )
        ):
            errors.append(f"{doc}: context metadata {field} must be plain text")
            continue
        values[field] = value
    return values, errors


def _normalize_term(value: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def _valid_code_term(value: str) -> bool:
    if len(value) > CODE_TERM_LIMIT or any(
        unicodedata.category(character).startswith("C") for character in value
    ):
        return False
    whitespace = [character for character in value if character.isspace()]
    return not whitespace or bool(
        len(value) > 2
        and value.startswith("`")
        and value.endswith("`")
        and all(character == " " for character in whitespace)
    )


def validate_route_fields(
    doc: str,
    fields: dict[str, object],
) -> tuple[dict[str, object], list[str]]:
    scalar_values, errors = validate_entry_fields(doc, fields, ROUTE_FIELD_LIMITS)
    route_type = scalar_values.get("type")
    if route_type and route_type not in ROUTE_TYPES:
        errors.append(f"{doc}: route type must be guide or search")
    route_id = scalar_values.get("id")
    if route_id and ROUTE_ID_RE.fullmatch(route_id) is None:
        errors.append(f"{doc}: route id must be a stable short identifier")

    values: dict[str, object] = dict(scalar_values)
    for field in ROUTE_TERM_FIELDS:
        raw_terms = fields.get(field)
        if raw_terms is None and field != "user_terms":
            values[field] = []
            continue
        if not isinstance(raw_terms, list) or not all(
            isinstance(term, str) and term.strip() for term in raw_terms
        ):
            qualifier = "non-empty " if field == "user_terms" else ""
            errors.append(
                f"{doc}: {field} must be a {qualifier}JSON-compatible string array"
            )
            continue
        terms = [term.strip() for term in raw_terms]
        if len(terms) > MAX_TERMS_PER_FIELD:
            errors.append(
                f"{doc}: {field} exceeds {MAX_TERMS_PER_FIELD} terms"
            )
            continue
        if field == "user_terms" and not terms:
            errors.append(
                f"{doc}: user_terms must be a non-empty JSON-compatible string array"
            )
            continue
        normalized = [_normalize_term(term) for term in terms]
        if len(normalized) != len(set(normalized)):
            errors.append(f"{doc}: {field} contains duplicate terms")
            continue
        if field == "code_terms" and any(
            not _valid_code_term(term) for term in terms
        ):
            errors.append(
                f"{doc}: code_terms must contain bounded single-line code identifiers"
            )
            continue
        if field != "code_terms" and any(
            len(term) > TEXT_TERM_LIMIT
            or any(
                unicodedata.category(character).startswith("C")
                for character in term
            )
            for term in terms
        ):
            errors.append(
                f"{doc}: {field} must contain bounded plain-text terms"
            )
            continue
        values[field] = terms

    route_terms = [
        term
        for field in ROUTE_TERM_FIELDS
        for term in values.get(field, [])
        if isinstance(term, str)
    ]
    if len(route_terms) > MAX_ROUTE_TERMS:
        errors.append(f"{doc}: route terms exceed {MAX_ROUTE_TERMS} total terms")

    raw_context_path = fields.get("context_path")
    context_path = (
        raw_context_path.strip() if isinstance(raw_context_path, str) else ""
    )
    canonical_terms = values.get("canonical_terms")
    has_canonical_terms = bool(
        isinstance(canonical_terms, list) and canonical_terms
    )
    if has_canonical_terms and not context_path:
        errors.append(f"{doc}: canonical_terms requires context_path")
    elif context_path and not has_canonical_terms:
        errors.append(f"{doc}: context_path requires canonical_terms")
    elif context_path:
        context = PurePosixPath(context_path)
        if (
            any(
                unicodedata.category(character).startswith("C")
                for character in context_path
            )
            or len(context_path) > 240
            or
            context.is_absolute()
            or ".." in context.parts
            or context.as_posix() != context_path
        ):
            errors.append(f"{doc}: context_path must be repo-relative")
        else:
            values["context_path"] = context.as_posix()
    if not context_path:
        values["context_path"] = None

    return values, errors


def collect_index_entries(
    root: Path,
    owner_doc: str,
    target_docs: list[str],
    *,
    routes: bool = False,
    markdown_overrides: dict[str, str] | None = None,
) -> tuple[list[dict[str, object]], list[str]]:
    entries: list[dict[str, object]] = []
    errors: list[str] = []
    owner_dir = (root / owner_doc).parent
    seen_titles: dict[str, str] = {}

    for doc in sorted(target_docs):
        path = root / doc
        override = (markdown_overrides or {}).get(doc)
        if override is None and (path.is_symlink() or not path.is_file()):
            errors.append(f"{doc}: context index source must be a regular file")
            continue
        markdown = (
            override
            if override is not None
            else path.read_bytes().decode("utf-8")
        )
        try:
            fields = parse_frontmatter(markdown)
        except ValueError as error:
            errors.append(f"{doc}: {error}")
            continue
        values, field_errors = (
            validate_route_fields(doc, fields)
            if routes
            else validate_entry_fields(doc, fields, INDEX_FIELD_LIMITS)
        )
        errors.extend(field_errors)
        if field_errors:
            continue
        if not routes and fields.get("generated_by") != AREA_INDEX_GENERATOR:
            errors.append(
                f"{doc}: area index must declare generated_by: {AREA_INDEX_GENERATOR}"
            )
            continue

        if not routes:
            normalized_title = values["title"].casefold()
            if normalized_title in seen_titles:
                errors.append(
                    f"{doc}: duplicate index title with {seen_titles[normalized_title]}: "
                    f"{values['title']}"
                )
                continue
            seen_titles[normalized_title] = doc
        relative_path = Path(os.path.relpath(path, start=owner_dir)).as_posix()
        entries.append(
            {
                "path": doc,
                "href": quote(relative_path, safe="/"),
                **values,
            }
        )
    entries.sort(key=lambda entry: (entry["title"].casefold(), entry["path"]))
    return entries, errors


def _render_index(
    entries: list[dict[str, object]],
    *,
    heading: str,
    intro: str,
) -> str:
    lines = [INDEX_START_MARKER, f"## {heading}", "", intro, ""]
    for entry in entries:
        lines.append(
            f"- [{escape_markdown_label(str(entry['title']))}]({entry['href']}) — "
            f"{entry['description']}; 읽을 때: {entry['read_when']}"
        )
    lines.append(INDEX_END_MARKER)
    return "\n".join(lines)


def render_context_indexes(
    root: Path,
    primary_doc: str,
    docs: list[str],
    *,
    markdown_overrides: dict[str, str] | None = None,
) -> tuple[dict[str, str] | None, list[str]]:
    inventory = wiki_inventory(docs, primary_doc)
    errors = list(inventory["errors"])
    routes = list(inventory["routes"])
    indexes = list(inventory["indexes"])
    if errors:
        return None, errors
    if not routes:
        return {}, []

    home_entries, home_errors = collect_index_entries(
        root,
        primary_doc,
        indexes,
        markdown_overrides=markdown_overrides,
    )
    errors.extend(home_errors)
    rendered: dict[str, str] = {
        primary_doc: _render_index(
            home_entries,
            heading="컨텍스트 인덱스",
            intro="작업과 `읽을 때`가 맞는 영역만 연다.",
        )
    }
    for index_doc in indexes:
        area_routes = [
            route
            for route in routes
            if area_index_for_route(route) == index_doc
        ]
        entries, entry_errors = collect_index_entries(
            root,
            index_doc,
            area_routes,
            routes=True,
            markdown_overrides=markdown_overrides,
        )
        errors.extend(entry_errors)
        rendered[index_doc] = _render_index(
            entries,
            heading="Route 문서",
            intro="작업 목적과 `읽을 때`가 맞는 route 문서만 연다.",
        )
    return (None, errors) if errors else (rendered, [])


def build_route_index(
    root: Path,
    primary_doc: str,
    pages: list[str],
    *,
    markdown_overrides: dict[str, str] | None = None,
) -> tuple[list[dict[str, object]], list[str]]:
    inventory = wiki_inventory(pages, primary_doc, require_indexes=False)
    errors = list(inventory["errors"])
    route_docs = list(inventory["routes"])
    primary_path = root / primary_doc
    primary_override = (markdown_overrides or {}).get(primary_doc)
    primary_markdown = primary_override
    if primary_markdown is None:
        if primary_path.is_symlink() or not primary_path.is_file():
            errors.append(f"{primary_doc}: context route source must be a regular file")
        else:
            primary_markdown = primary_path.read_text(encoding="utf-8")

    if primary_markdown is not None:
        try:
            primary_fields = parse_frontmatter(primary_markdown)
        except ValueError as error:
            errors.append(f"{primary_doc}: {error}")
            primary_fields = {}
        mode = primary_fields.get("mode")
        if mode == "single-page":
            if route_docs:
                errors.append(
                    f"{primary_doc}: single-page mode must not have separate route pages"
                )
            route_docs.insert(0, primary_doc)
        elif mode == "multi-page":
            if not route_docs:
                errors.append(
                    f"{primary_doc}: multi-page mode requires at least one route page"
                )
            _, home_errors = validate_entry_fields(
                primary_doc, primary_fields, INDEX_FIELD_LIMITS
            )
            errors.extend(home_errors)
            unexpected = sorted(ROUTE_ONLY_FIELDS & set(primary_fields))
            if unexpected:
                errors.append(
                    f"{primary_doc}: multi-page home must not declare route fields: "
                    + ", ".join(unexpected)
                )
        else:
            errors.append(
                f"{primary_doc}: mode must be single-page or multi-page"
            )

    route_index: list[dict[str, object]] = []
    seen_ids: dict[str, str] = {}
    for doc in route_docs:
        path = root / doc
        markdown = (markdown_overrides or {}).get(doc)
        if markdown is None:
            if path.is_symlink() or not path.is_file():
                errors.append(f"{doc}: context route source must be a regular file")
                continue
            markdown = path.read_text(encoding="utf-8")
        try:
            fields = parse_frontmatter(markdown)
        except ValueError as error:
            errors.append(f"{doc}: {error}")
            continue
        values, route_errors = validate_route_fields(doc, fields)
        errors.extend(route_errors)
        if route_errors:
            continue
        route_id = str(values["id"])
        if doc == primary_doc and (
            route_id != "home" or values["type"] != "guide"
        ):
            errors.append(
                f"{primary_doc}: single-page home must declare id: home and type: guide"
            )
            continue
        if doc != primary_doc and route_id == "home":
            errors.append(f"{doc}: route id home is reserved for single-page home")
            continue
        if route_id in seen_ids:
            errors.append(
                f"{doc}: duplicate route id with {seen_ids[route_id]}: {route_id}"
            )
            continue
        seen_ids[route_id] = doc
        route_index.append(
            {
                "route_id": route_id,
                "route_path": doc,
                "area_path": area_index_for_route(doc),
                "type": values["type"],
                "title": values["title"],
                "description": values["description"],
                "read_when": values["read_when"],
                "user_terms": values["user_terms"],
                "canonical_terms": values["canonical_terms"],
                "context_path": values["context_path"],
                "code_terms": values["code_terms"],
            }
        )
    route_index.sort(key=lambda entry: str(entry["route_id"]))
    errors.extend(validate_primary_route_terms(route_index))
    return route_index, errors


def _query_contains_term(query: str, term: str, field: str) -> bool:
    if field != "code_terms":
        return term in query
    return bool(
        re.search(
            rf"(?<![\w$]){re.escape(term)}(?![\w$])",
            query,
            re.UNICODE,
        )
    )


def _route_match(
    route: dict[str, object],
    normalized_query: str,
) -> tuple[tuple[int, int, int, int], dict[str, object]] | None:
    field_weights = {
        "user_terms": 3,
        "canonical_terms": 2,
        "code_terms": 1,
    }
    matches: list[tuple[tuple[int, int, int], str, str, str]] = []
    distinct_terms: set[str] = set()
    for field, weight in field_weights.items():
        terms = route.get(field)
        if not isinstance(terms, list):
            continue
        for raw_term in terms:
            if not isinstance(raw_term, str):
                continue
            term = _normalize_term(raw_term)
            if not term or not _query_contains_term(normalized_query, term, field):
                continue
            distinct_terms.add(term)
            match_score = (
                int(normalized_query == term),
                len(term),
                weight,
            )
            matches.append((match_score, field, raw_term, term))
    if not matches:
        return None
    best_score, best_field, best_raw_term, _ = max(
        matches,
        key=lambda item: (item[0], item[1], item[2]),
    )
    score = (*best_score, len(distinct_terms))
    reason = {
        "field": best_field,
        "term": best_raw_term,
        "whole_query": bool(best_score[0]),
        "matched_term_count": len(distinct_terms),
    }
    return score, reason


def _lookup_candidate(
    route: dict[str, object], reason: dict[str, object]
) -> dict[str, object]:
    return {
        field: route.get(field)
        for field in (
            "route_id",
            "route_path",
            "area_path",
            "type",
            "title",
            "description",
            "read_when",
        )
    } | {"match_reason": reason}


def _route_in_area(route: dict[str, object], area: str | None) -> bool:
    if not area:
        return True
    area_path = route.get("area_path")
    if not isinstance(area_path, str):
        return False
    normalized = area.strip().strip("/")
    return normalized in {
        area_path,
        PurePosixPath(area_path).parent.name,
    }


def lookup_routes(
    route_index: list[dict[str, object]],
    query: str,
    area: str | None = None,
) -> dict[str, object]:
    normalized_query = _normalize_term(query)
    matches: list[
        tuple[tuple[int, int, int, int], str, dict[str, object], dict[str, object]]
    ] = []
    if normalized_query:
        for route in route_index:
            if not _route_in_area(route, area):
                continue
            matched = _route_match(route, normalized_query)
            route_id = route.get("route_id")
            if matched is None or not isinstance(route_id, str):
                continue
            score, reason = matched
            matches.append((score, route_id, route, reason))

    if not matches:
        return {
            "matched": False,
            "ambiguous": False,
            "tie_count": 0,
            "overflow": False,
            "preview_only": False,
            "candidates": [],
            "preview": [],
            "selected_routes": {"primary": None, "supplemental": []},
            "fallback": {"kind": "home-area-summary"},
        }

    top_score = max(match[0] for match in matches)
    tied = sorted(
        (match for match in matches if match[0] == top_score),
        key=lambda match: match[1],
    )
    all_candidates = [
        _lookup_candidate(route, reason)
        for _, _, route, reason in tied
    ]
    ambiguous = len(tied) > 1
    overflow = len(tied) > 3
    area_paths = sorted(
        {
            str(candidate["area_path"])
            for candidate in all_candidates
            if candidate.get("area_path")
        }
    )
    fallback = None
    if overflow:
        fallback = (
            {"kind": "area-index", "area_path": area_paths[0]}
            if len(area_paths) == 1
            else {"kind": "home-area-summary"}
        )
    result = {
        "matched": True,
        "ambiguous": ambiguous,
        "tie_count": len(tied),
        "overflow": overflow,
        "preview_only": overflow,
        "candidates": [] if overflow else all_candidates,
        "preview": all_candidates[:3] if overflow else [],
        "selected_routes": {
            "primary": None if ambiguous else all_candidates[0],
            "supplemental": [],
        },
    }
    if fallback is not None:
        result["fallback"] = fallback
    return result


def validate_primary_route_terms(route_index: list[dict[str, object]]) -> list[str]:
    errors: list[str] = []
    for route in route_index:
        terms = route.get("user_terms")
        route_id = route.get("route_id")
        route_path = route.get("route_path")
        if not isinstance(terms, list) or not terms or not isinstance(route_id, str):
            continue
        result = lookup_routes(route_index, str(terms[0]))
        selected = result.get("selected_routes")
        primary = selected.get("primary") if isinstance(selected, dict) else None
        if not isinstance(primary, dict) or primary.get("route_id") != route_id:
            errors.append(
                f"{route_path}: first user_term must uniquely route to {route_id}: {terms[0]}"
            )
    return errors


def extract_context_index(markdown: str) -> tuple[str | None, list[str]]:
    spans, marker_errors = visible_marker_spans(
        markdown, INDEX_START_MARKER, INDEX_END_MARKER
    )
    if marker_errors or len(spans) != 1:
        return None, ["context index must have exactly one start and end marker"]
    start, end = spans[0]
    return markdown[start:end], []


def replace_context_index(markdown: str, rendered_index: str) -> tuple[str, bool]:
    spans, errors = visible_marker_spans(
        markdown, INDEX_START_MARKER, INDEX_END_MARKER
    )
    if errors or len(spans) != 1:
        errors = ["context index must have exactly one start and end marker"]
        raise ValueError("; ".join(errors))
    start, end = spans[0]
    next_markdown = markdown[:start] + rendered_index + markdown[end:]
    return next_markdown, next_markdown != markdown


def replace_or_insert_home_context_index(
    markdown: str,
    rendered_index: str,
) -> tuple[str, bool]:
    spans, errors = visible_marker_spans(
        markdown, INDEX_START_MARKER, INDEX_END_MARKER
    )
    if errors or len(spans) > 1:
        raise ValueError("context index must have at most one visible marker pair")
    if spans:
        start, end = spans[0]
        prefix = markdown[:start]
        headings = visible_heading_positions(prefix)
        if headings:
            level, title, heading_start, heading_end = headings[-1]
            if (
                level == 2
                and title == "컨텍스트 인덱스"
                and not prefix[heading_end:].strip()
            ):
                prefix = prefix[:heading_start].rstrip() + "\n\n"
                next_markdown = prefix + rendered_index + markdown[end:]
                return next_markdown, next_markdown != markdown
        return replace_context_index(markdown, rendered_index)

    evidence_start = next(
        (
            start
            for level, title, start, _ in visible_heading_positions(markdown)
            if level == 2 and title == "근거"
        ),
        None,
    )
    if evidence_start is not None:
        prefix = markdown[:evidence_start].rstrip()
        suffix = markdown[evidence_start:].lstrip()
        next_markdown = f"{prefix}\n\n{rendered_index}\n\n{suffix}".rstrip() + "\n"
    else:
        next_markdown = f"{markdown.rstrip()}\n\n{rendered_index}\n"
    return next_markdown, next_markdown != markdown


def remove_context_index(markdown: str) -> tuple[str, bool]:
    spans, errors = visible_marker_spans(
        markdown, INDEX_START_MARKER, INDEX_END_MARKER
    )
    if errors or len(spans) > 1:
        errors = ["context index must have exactly one start and end marker"]
        raise ValueError("; ".join(errors))
    if not spans:
        return markdown, False
    start, end = spans[0]
    parts = [
        part
        for part in (markdown[:start].rstrip(), markdown[end:].lstrip())
        if part
    ]
    next_markdown = "\n\n".join(parts).rstrip() + "\n"
    return next_markdown, next_markdown != markdown


def area_title(area: str) -> str:
    display = area.replace("-", " ").replace("_", " ").strip()
    if not display:
        return "프로젝트 영역"
    known_title = AREA_TITLES.get(display.casefold())
    if known_title:
        return known_title
    if re.search(r"[가-힣]", display):
        return display
    return f"{display} 영역"


def new_area_index_markdown(area: str) -> str:
    title = area_title(area)
    area_label = title if title.endswith("영역") else f"{title} 영역"
    return f"""---
title: {title}
description: {area_label}의 프로젝트 컨텍스트
read_when: {title} 관련 코드를 조사하거나 변경할 때
generated_by: {AREA_INDEX_GENERATOR}
---

# {title}

이 영역의 route 문서를 작업 목적에 따라 선택한다.

{INDEX_START_MARKER}
{INDEX_END_MARKER}
"""
