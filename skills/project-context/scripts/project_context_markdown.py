"""Narrow Markdown helpers for canonical project-context source sections."""

from __future__ import annotations

import re
import string
from html import unescape as html_unescape
from html.parser import HTMLParser
from pathlib import PurePosixPath
from urllib.parse import unquote


LIST_FENCE_RE = re.compile(
    r"^ {0,3}(?:[-+*]|\d{1,9}[.)])[ \t]+(`{3,}|~{3,})(.*)$"
)
SECTION_BOUNDARY_RE = re.compile(r"^ {0,3}(#{1,6})[ \t]+(.+?)[ \t]*$")
RAW_SECTION_BOUNDARY_RE = re.compile(
    r"^ {0,3}<h([1-6])(?:\s[^>]*)?>.*?</h\1>[ \t]*$", re.IGNORECASE
)
SETEXT_BOUNDARY_RE = re.compile(r"^ {0,3}(=+|-+)[ \t]*$")
THEMATIC_BREAK_RE = re.compile(
    r"^ {0,3}(?:(?:\*[ \t]*){3,}|(?:-[ \t]*){3,}|(?:_[ \t]*){3,})$"
)
LIST_MARKER_RE = re.compile(r"^ {0,3}(?:[-+*]|\d{1,9}[.)])[ \t]+")
CM_LIST_MARKER_RE = re.compile(r"(?:[-+*]|\d{1,9}[.)])(?=[ \t])")
ATX_HEADING_RE = re.compile(r" {0,3}#{1,6}(?:[ \t]+|$)")
FENCE_LINE_RE = re.compile(r" {0,3}(?:`{3,}|~{3,})")
SETEXT_UNDERLINE_RE = re.compile(r" {0,3}(?:=+|-+)[ \t]*$")
ESCAPABLE = frozenset(string.punctuation)
ASCII_WHITESPACE = " \t\r\n"
HTML_LITERAL_OPEN_RE = re.compile(
    r"^ {0,3}<(pre|script|style|textarea|xmp|template)(?:\s|>|$)",
    re.IGNORECASE,
)
HTML_BLOCK_OPEN_RE = re.compile(
    r"^ {0,3}</?(?:address|article|aside|base|basefont|blockquote|body|caption|"
    r"center|col|colgroup|dd|details|dialog|dir|div|dl|dt|fieldset|figcaption|"
    r"figure|footer|form|frame|frameset|h1|h2|h3|h4|h5|h6|head|header|hgroup|"
    r"hr|html|iframe|legend|li|link|"
    r"main|menu|menuitem|nav|noframes|ol|optgroup|option|p|param|section|"
    r"search|summary|table|tbody|td|tfoot|th|thead|title|tr|track|ul)(?:\s|/?>|$)",
    re.IGNORECASE,
)
HTML_SPECIAL_BLOCK_OPENERS = (
    (re.compile(r"^ {0,3}<!--"), "-->"),
    (re.compile(r"^ {0,3}<\?"), "?>"),
    (re.compile(r"^ {0,3}<!\[CDATA\["), "]]>"),
    (re.compile(r"^ {0,3}<![A-Z]"), ">"),
)
HTML_COMPLETE_TAG_RE = re.compile(
    r"""^[ ]{0,3}(?:
    </[A-Za-z][A-Za-z0-9-]*[ \t]*>
    |
    <[A-Za-z][A-Za-z0-9-]*
    (?:[ \t]+[A-Za-z_:][A-Za-z0-9_.:-]*
       (?:[ \t]*=[ \t]*(?:[^ \t\r\n\"'=<>`]+|'[^']*'|\"[^\"]*\"))?
    )*[ \t]*/?>
    )[ \t]*$""",
    re.VERBOSE,
)
URI_SCHEME_RE = re.compile(r"^([A-Za-z][A-Za-z0-9+.-]*):")
ALLOWED_EXTERNAL_SCHEMES = {"http", "https", "mailto", "tel"}
CANONICAL_LINK_RE = re.compile(
    r"^- \[(?P<label>(?:\\.|[^\]])+)\]\((?P<target>.+)\)[ \t]*$"
)
AUTOLINK_RE = re.compile(r"<([A-Za-z][A-Za-z0-9+.-]*:[^<>\s]+)>")
REFERENCE_DEFINITION_RE = re.compile(
    r"(?m)^ {0,3}\[(?:\\.|[^\]\\])+\]:[ \t]*(?:\n[ ]{0,3})?"
    r"(<[^<>\r\n]+>|[^\s]+)"
)


class _HTMLTargetParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.targets: list[str] = []

    def _collect(self, attrs: list[tuple[str, str | None]]) -> None:
        url_attributes = {
            "action",
            "background",
            "cite",
            "data",
            "formaction",
            "href",
            "longdesc",
            "manifest",
            "poster",
            "profile",
            "src",
            "usemap",
        }
        for name, value in attrs:
            if not value:
                continue
            lowered = name.casefold()
            if lowered in url_attributes or lowered.endswith(":href"):
                self.targets.append(value)
            elif lowered == "srcset":
                self.targets.extend(
                    candidate.strip().split(None, 1)[0]
                    for candidate in value.split(",")
                    if candidate.strip()
                )
            elif lowered == "ping":
                self.targets.extend(value.split())

    def handle_starttag(
        self, tag: str, attrs: list[tuple[str, str | None]]
    ) -> None:
        self._collect(attrs)

    def handle_startendtag(
        self, tag: str, attrs: list[tuple[str, str | None]]
    ) -> None:
        self._collect(attrs)


def clean_link_target(target: str) -> str:
    value = unquote(html_unescape(target.strip()))
    if value.startswith("<") and value.endswith(">"):
        value = value[1:-1]
    return value.split("#", 1)[0].split("?", 1)[0].strip()


def _scheme_probe(target: str) -> str:
    value = unquote(html_unescape(target.strip())).lstrip("<")
    value = re.sub(r"[\t\r\n\f]", "", value)
    return re.sub(r"^[\x00-\x20]+", "", value)


def unsafe_link_scheme(target: str) -> str | None:
    value = _scheme_probe(target)
    match = URI_SCHEME_RE.match(value)
    if not match:
        return None
    scheme = match.group(1).casefold()
    return None if scheme in ALLOWED_EXTERNAL_SCHEMES else scheme


def is_external_link_target(target: str) -> bool:
    value = _scheme_probe(target)
    return bool(value.startswith("#") or URI_SCHEME_RE.match(value))


def relative_link_target(target: str) -> str | None:
    decoded = unquote(html_unescape(target.strip()))
    cleaned = clean_link_target(target)
    if (
        not cleaned
        or is_external_link_target(target)
        or cleaned.startswith("/")
        or "\\" in cleaned
        or any(ord(character) < 32 or ord(character) == 127 for character in decoded)
    ):
        return None
    return cleaned


def repo_relative_link_path(doc_rel: str, target: str) -> str | None:
    cleaned = relative_link_target(target)
    if cleaned is None:
        return None
    parts: list[str] = []
    for part in (*PurePosixPath(doc_rel).parent.parts, *PurePosixPath(cleaned).parts):
        if part in {"", "."}:
            continue
        if part == "..":
            if not parts:
                return None
            parts.pop()
            continue
        parts.append(part)
    return PurePosixPath(*parts).as_posix() if parts else "."


def _is_escaped(text: str, index: int) -> bool:
    backslashes = 0
    index -= 1
    while index >= 0 and text[index] == "\\":
        backslashes += 1
        index -= 1
    return backslashes % 2 == 1


def _unescape_markdown_punctuation(value: str) -> str:
    rendered: list[str] = []
    index = 0
    while index < len(value):
        if (
            value[index] == "\\"
            and index + 1 < len(value)
            and value[index + 1] in ESCAPABLE
        ):
            index += 1
        rendered.append(value[index])
        index += 1
    return "".join(rendered)


def _html_special_block(content: str) -> tuple[str, bool] | None:
    for opener, closer in HTML_SPECIAL_BLOCK_OPENERS:
        match = opener.match(content)
        if match is not None:
            return closer, closer in content[match.end() :]
    return None


def _closing_bracket(text: str, start: int) -> int | None:
    depth = 1
    index = start + 1
    while index < len(text):
        char = text[index]
        if char == "\\":
            index += 2
            continue
        if char == "`":
            run = 1
            while index + run < len(text) and text[index + run] == "`":
                run += 1
            closing = _backtick_close(text, index, run)
            index = index + run if closing is None else closing
            continue
        if char == "[":
            depth += 1
        elif char == "]":
            depth -= 1
            if depth == 0:
                return index
        index += 1
    return None


def _destination(text: str, open_paren: int) -> tuple[str, int, int, int] | None:
    index = open_paren + 1
    while index < len(text) and text[index] in ASCII_WHITESPACE:
        index += 1
    if index >= len(text):
        return None
    if text[index] == "<":
        start = index + 1
        index = start
        while index < len(text):
            if text[index] == ">" and not _is_escaped(text, index):
                return _destination_tail(text, index + 1, text[start:index], start, index)
            if text[index] in {"\n", "<"}:
                return None
            index += 1
        return None
    start = index
    target: list[str] = []
    nested = 0
    while index < len(text):
        char = text[index]
        if char == "\\" and index + 1 < len(text):
            if text[index + 1] in ESCAPABLE:
                target.append(text[index + 1])
            else:
                target.extend((char, text[index + 1]))
            index += 2
            continue
        if char == "(":
            nested += 1
            target.append(char)
        elif char == ")":
            if nested == 0:
                return "".join(target), index + 1, start, index
            nested -= 1
            target.append(char)
        elif char in ASCII_WHITESPACE and nested == 0:
            return _destination_tail(text, index, "".join(target), start, index)
        else:
            target.append(char)
        index += 1
    return None


def _destination_tail(
    text: str,
    index: int,
    target: str,
    target_start: int,
    target_end: int,
) -> tuple[str, int, int, int] | None:
    had_whitespace = False
    while index < len(text) and text[index] in ASCII_WHITESPACE:
        had_whitespace = True
        index += 1
    if index >= len(text):
        return None
    if text[index] == ")":
        return target, index + 1, target_start, target_end
    if not had_whitespace or text[index] not in {'"', "'", "("}:
        return None
    closing = ")" if text[index] == "(" else text[index]
    index += 1
    while index < len(text):
        char = text[index]
        if char == "\\" and index + 1 < len(text) and text[index + 1] in ESCAPABLE:
            index += 2
            continue
        if char == closing:
            index += 1
            break
        if closing == ")" and char == "(":
            return None
        index += 1
    else:
        return None
    while index < len(text) and text[index] in ASCII_WHITESPACE:
        index += 1
    if index < len(text) and text[index] == ")":
        return target, index + 1, target_start, target_end
    return None


def _line_end(text: str, index: int) -> int:
    end = text.find("\n", index)
    return len(text) if end == -1 else end


def _indent_columns(text: str, start: int, end: int) -> tuple[int, int]:
    columns = 0
    cursor = start
    while cursor < end:
        if text[cursor] == " ":
            columns += 1
        elif text[cursor] == "\t":
            columns += 4 - columns % 4
        else:
            break
        cursor += 1
    return columns, cursor


def _remove_indent_columns(line: str, target: int) -> str:
    columns = 0
    cursor = 0
    while cursor < len(line) and columns < target and line[cursor] in " \t":
        next_columns = (
            columns + 1
            if line[cursor] == " "
            else columns + 4 - columns % 4
        )
        cursor += 1
        columns = next_columns
    return " " * max(0, columns - target) + line[cursor:]


def _list_content_indent(text: str, start: int, end: int) -> int | None:
    indent, marker_start = _indent_columns(text, start, end)
    match = CM_LIST_MARKER_RE.match(text, marker_start, end)
    if match is None:
        return None
    content_start = match.end()
    whitespace_columns = 0
    while content_start < end and text[content_start] in " \t":
        if text[content_start] == " ":
            whitespace_columns += 1
        else:
            whitespace_columns += 4 - (
                indent + len(match.group(0)) + whitespace_columns
            ) % 4
        content_start += 1
    if whitespace_columns == 0:
        return None
    if whitespace_columns > 4:
        whitespace_columns = 1
    return indent + len(match.group(0)) + whitespace_columns


def _starts_nonparagraph_block(line: str) -> bool:
    return bool(
        ATX_HEADING_RE.match(line)
        or FENCE_LINE_RE.match(line)
        or THEMATIC_BREAK_RE.match(line)
        or SETEXT_UNDERLINE_RE.match(line)
        or re.match(
            r" {0,3}(?:>|</?(?:pre|script|style)(?:[ \t>]|$)|<!--)",
            line,
            re.IGNORECASE,
        )
    )


def _list_marker_is_valid(text: str, start: int, indent: int) -> bool:
    current_start = start
    current_indent = indent
    while current_indent >= 4:
        cursor = current_start
        intervening_indents: list[int] = []
        found_outer = False
        while cursor > 0:
            previous_end = cursor - 1
            previous_start = text.rfind("\n", 0, previous_end) + 1
            if not text[previous_start:previous_end].strip():
                cursor = previous_start
                continue
            previous_indent, _ = _indent_columns(text, previous_start, previous_end)
            content_indent = _list_content_indent(text, previous_start, previous_end)
            if content_indent is not None and previous_indent < current_indent:
                if (
                    any(value < content_indent for value in intervening_indents)
                    or not content_indent <= current_indent < content_indent + 4
                ):
                    return False
                current_start = previous_start
                current_indent = previous_indent
                found_outer = True
                break
            intervening_indents.append(previous_indent)
            cursor = previous_start
        if not found_outer:
            return False
    return True


def _active_list_ancestor(
    text: str,
    index: int,
    columns: int,
) -> tuple[int, bool, int] | None:
    cursor = index
    crossed_blank = False
    intervening_indents: list[int] = []
    while cursor > 0:
        previous_end = cursor - 1
        previous_start = text.rfind("\n", 0, previous_end) + 1
        if not text[previous_start:previous_end].strip():
            crossed_blank = True
            cursor = previous_start
            continue
        previous_indent, _ = _indent_columns(text, previous_start, previous_end)
        content_indent = _list_content_indent(text, previous_start, previous_end)
        if content_indent is not None and previous_indent < columns:
            if (
                not _list_marker_is_valid(text, previous_start, previous_indent)
                or any(indent < content_indent for indent in intervening_indents)
                or columns < content_indent
            ):
                return None
            return content_indent, crossed_blank, previous_start
        intervening_indents.append(previous_indent)
        cursor = previous_start
    return None


def _indented_code_line(
    text: str,
    index: int,
    cache: dict[int, bool] | None = None,
) -> bool:
    if cache is not None and index in cache:
        return cache[index]

    def remember(value: bool) -> bool:
        if cache is not None:
            cache[index] = value
        return value

    line_end = _line_end(text, index)
    columns, _ = _indent_columns(text, index, line_end)
    if columns < 4:
        return remember(False)
    if index > 0 and cache is not None:
        previous_end = index - 1
        previous_start = text.rfind("\n", 0, previous_end) + 1
        if cache.get(previous_start) is True:
            return remember(True)
    list_context = _active_list_ancestor(text, index, columns)
    if list_context is not None:
        content_indent, crossed_blank, _ = list_context
        return remember(crossed_blank and columns >= content_indent + 4)
    cursor = index
    crossed_blank = False
    indents: list[int] = []
    while cursor > 0:
        previous_end = cursor - 1
        previous_start = text.rfind("\n", 0, previous_end) + 1
        previous_line = text[previous_start:previous_end]
        if not previous_line.strip():
            crossed_blank = True
            cursor = previous_start
            continue
        previous_indent, _ = _indent_columns(text, previous_start, previous_end)
        if not indents and _starts_nonparagraph_block(previous_line):
            return remember(True)
        indents.append(previous_indent)
        if previous_indent < 4:
            return remember(crossed_blank)
        cursor = previous_start
    return remember(
        crossed_blank or not indents or all(indent >= 4 for indent in indents)
    )


def _backtick_close(text: str, index: int, run: int) -> int | None:
    cursor = index + run
    while cursor < len(text):
        cursor = text.find("`", cursor)
        if cursor == -1:
            return None
        closing_run = 1
        while cursor + closing_run < len(text) and text[cursor + closing_run] == "`":
            closing_run += 1
        if closing_run == run:
            return cursor + closing_run
        cursor += closing_run
    return None


def _label_has_nested_link(text: str, start: int, close: int) -> bool:
    index = start + 1
    while index < close:
        if text[index] == "\\":
            index += 2
            continue
        if text[index] == "`":
            run = 1
            while index + run < close and text[index + run] == "`":
                run += 1
            closing = _backtick_close(text, index, run)
            index = index + run if closing is None or closing > close else closing
            continue
        if text[index] == "[" and not _is_escaped(text, index):
            image = (
                index > start
                and text[index - 1] == "!"
                and not _is_escaped(text, index - 1)
            )
            nested_close = _closing_bracket(text, index)
            if (
                not image
                and nested_close is not None
                and nested_close < close
                and nested_close + 1 < close
                and text[nested_close + 1] == "("
            ):
                parsed = _destination(text, nested_close + 1)
                if parsed is not None and parsed[1] <= close:
                    return True
        index += 1
    return False


def _quote_prefix(text: str, index: int, line_end: int) -> tuple[int, int]:
    indent, cursor = _indent_columns(text, index, line_end)
    if indent > 3 or cursor >= line_end or text[cursor] != ">":
        return 0, cursor
    quote_depth = 0
    while cursor < line_end and text[cursor] == ">":
        quote_depth += 1
        cursor += 1
        if cursor < line_end and text[cursor] in " \t":
            cursor += 1
        quote_indent, next_cursor = _indent_columns(text, cursor, line_end)
        if quote_indent <= 3 and next_cursor < line_end and text[next_cursor] == ">":
            cursor = next_cursor
            continue
        if quote_indent > 3:
            return quote_depth, cursor
        cursor = next_cursor
        break
    return quote_depth, cursor


def _raw_container(
    text: str,
    start: int,
    line_end: int,
) -> tuple[int, int | None]:
    quote_depth, quote_cursor = _quote_prefix(text, start, line_end)
    content_start = quote_cursor if quote_depth else start
    content_indent = _list_content_indent(text, content_start, line_end)
    if content_indent is None and quote_depth == 0:
        indent, _ = _indent_columns(text, start, line_end)
        ancestor = _active_list_ancestor(text, start, indent)
        if ancestor is not None:
            content_indent = ancestor[0]
    return quote_depth, content_indent


def _same_raw_container(
    text: str,
    start: int,
    line_end: int,
    container: tuple[int, int | None],
) -> bool:
    quote_depth, quote_cursor = _quote_prefix(text, start, line_end)
    expected_quote_depth, content_indent = container
    if quote_depth != expected_quote_depth:
        return False
    if content_indent is None:
        return True
    content_start = quote_cursor if quote_depth else start
    if not text[content_start:line_end].strip():
        return True
    indent, _ = _indent_columns(text, content_start, line_end)
    return indent >= content_indent


def _inline_container(
    text: str,
    start: int,
    line_end: int,
    current: tuple[str, int, int] | None,
    boundary: bool,
) -> tuple[str, int, int]:
    indent, _ = _indent_columns(text, start, line_end)
    quote_depth, quote_cursor = _quote_prefix(text, start, line_end)
    container_text = text[quote_cursor if quote_depth else start : line_end]
    explicit_list = LIST_MARKER_RE.match(container_text)
    list_context = (
        None
        if quote_depth or explicit_list
        else _active_list_ancestor(text, start, indent)
    )
    if explicit_list:
        return "list", quote_depth, start
    if (
        quote_depth
        and current is not None
        and current[:2] == ("list", quote_depth)
    ):
        return current
    if quote_depth:
        return "quote", quote_depth, 0
    if list_context is not None:
        return "list", 0, list_context[2]
    if (
        current is not None
        and current[0] in {"list", "quote"}
        and not boundary
        and not _starts_nonparagraph_block(text[start:line_end])
    ):
        return current
    return "plain", 0, 0


def _fence_line_parts(
    text: str,
    index: int,
    line_end: int,
) -> tuple[str, int, str, tuple[str, int, int]] | None:
    indent, cursor = _indent_columns(text, index, line_end)
    container = ("top", 0, 0)
    quote_depth, quote_cursor = _quote_prefix(text, index, line_end)
    if quote_depth:
        cursor = quote_cursor
        container = ("quote", quote_depth, 0)
    else:
        same_line_list = LIST_FENCE_RE.match(text[index:line_end])
        if same_line_list is not None:
            run, suffix = same_line_list.groups()
            if run[0] == "~" or "`" not in suffix:
                content_indent = same_line_list.start(1)
                return run[0], len(run), suffix, ("list", index, content_indent)
        list_context = _active_list_ancestor(text, index, indent)
        if list_context is not None and indent < list_context[0] + 4:
            container = ("list", list_context[2], list_context[0])
        elif indent >= 4:
            return None
    if cursor >= line_end or text[cursor] not in {"`", "~"}:
        return None
    marker = text[cursor]
    run = 1
    while cursor + run < line_end and text[cursor + run] == marker:
        run += 1
    if run < 3:
        return None
    return marker, run, text[cursor + run : line_end], container


def _line_in_fence_container(
    text: str,
    index: int,
    line_end: int,
    container: tuple[str, int, int],
) -> bool:
    kind, identity, content_indent = container
    if kind == "top":
        return True
    if kind == "quote":
        quote_depth, _ = _quote_prefix(text, index, line_end)
        return quote_depth >= identity
    if not text[index:line_end].strip():
        return True
    indent, _ = _indent_columns(text, index, line_end)
    return indent >= content_indent


def iter_inline_links_with_spans(
    markdown: str,
    *,
    include_images: bool = False,
    _block_aware: bool = True,
):
    """Yield CommonMark destinations plus source spans outside code/comments."""
    index = 0
    fence: tuple[str, int, tuple[str, int, int]] | None = None
    indented_code_cache: dict[int, bool] = {}
    line_start = True
    while index < len(markdown):
        if line_start and _block_aware:
            line_end = _line_end(markdown, index)
            line_indent, _ = _indent_columns(markdown, index, line_end)
            fence_line = _fence_line_parts(markdown, index, line_end)
            if fence is not None and _line_in_fence_container(
                markdown, index, line_end, fence[2]
            ):
                if (
                    fence_line is not None
                    and fence[0] == fence_line[0]
                    and fence_line[1] >= fence[1]
                    and (fence[2][0] == "list" or fence[2] == fence_line[3])
                    and (fence[2][0] != "list" or line_indent < fence[2][2] + 4)
                    and not fence_line[2].strip(" \t\r")
                ):
                    fence = None
                index = len(markdown) if line_end == len(markdown) else line_end + 1
                line_start = True
                continue
            if fence is not None:
                fence = None
            if fence_line is not None and not (
                fence_line[0] == "`" and "`" in fence_line[2]
            ):
                fence = fence_line[0], fence_line[1], fence_line[3]
                index = len(markdown) if line_end == len(markdown) else line_end + 1
                line_start = True
                continue
            if _indented_code_line(markdown, index, indented_code_cache):
                index = len(markdown) if line_end == len(markdown) else line_end + 1
                line_start = True
                continue
        if markdown.startswith("<!--", index) and not _is_escaped(markdown, index):
            end = markdown.find("-->", index + 4)
            index = len(markdown) if end == -1 else end + 3
            line_start = index > 0 and markdown[index - 1] == "\n"
            continue
        if markdown[index] == "`" and not _is_escaped(markdown, index):
            run = 1
            while index + run < len(markdown) and markdown[index + run] == "`":
                run += 1
            closing = _backtick_close(markdown, index, run)
            index = index + run if closing is None else closing
            line_start = index > 0 and markdown[index - 1] == "\n"
            continue
        if markdown[index] == "[" and not _is_escaped(markdown, index):
            link_start = index
            image = (
                index > 0
                and markdown[index - 1] == "!"
                and not _is_escaped(markdown, index - 1)
            )
            close = _closing_bracket(markdown, index)
            if (
                close is not None
                and close - index - 1 <= 999
                and close + 1 < len(markdown)
                and markdown[close + 1] == "("
            ):
                if not image and _label_has_nested_link(markdown, index, close):
                    index += 1
                    continue
                parsed = _destination(markdown, close + 1)
                if parsed is not None:
                    target, parsed_end, target_start, target_end = parsed
                    if include_images:
                        label_offset = link_start + 1
                        for nested in iter_inline_links_with_spans(
                            markdown[label_offset:close],
                            include_images=True,
                            _block_aware=False,
                        ):
                            yield (
                                nested[0],
                                nested[1] + label_offset,
                                nested[2] + label_offset,
                                nested[3] + label_offset,
                                nested[4] + label_offset,
                            )
                    if target and (include_images or not image):
                        yield target, target_start, target_end, link_start, parsed_end
                    index = parsed_end
                    line_start = index > 0 and markdown[index - 1] == "\n"
                    continue
        line_start = markdown[index] == "\n"
        index += 1


def _visible_heading_positions(markdown: str) -> list[tuple[int, str, int, int]]:
    positions: list[tuple[int, str, int, int]] = []
    frontmatter = re.match(r"\A---\r?\n.*?\r?\n---(?:\r?\n|$)", markdown, re.DOTALL)
    frontmatter_end = frontmatter.end() if frontmatter else 0
    previous: tuple[str, int, int] | None = None
    for _, line, start, end in visible_line_spans(
        markdown, preserve_raw_headings=True
    ):
        if start < frontmatter_end:
            previous = None
            continue
        heading = SECTION_BOUNDARY_RE.fullmatch(line)
        if heading:
            positions.append((len(heading.group(1)), heading.group(2), start, end))
            previous = None
            continue
        raw_heading = RAW_SECTION_BOUNDARY_RE.fullmatch(line)
        if raw_heading:
            positions.append((int(raw_heading.group(1)), line, start, end))
            previous = None
            continue
        setext = SETEXT_BOUNDARY_RE.fullmatch(line)
        if setext and previous and previous[0].strip():
            title, heading_start, _ = previous
            positions.append(
                (1 if setext.group(1).startswith("=") else 2, title.strip(), heading_start, end)
            )
            previous = None
            continue
        previous = (line, start, end) if line.strip() else None
    return positions


def visible_heading_starts(markdown: str) -> list[int]:
    return [start for _, _, start, _ in _visible_heading_positions(markdown)]


def visible_heading_positions(markdown: str) -> list[tuple[int, str, int, int]]:
    return _visible_heading_positions(markdown)


def _visible_section_positions(markdown: str) -> list[tuple[int, str, int, int]]:
    return [
        position
        for position in _visible_heading_positions(markdown)
        if position[0] <= 2
    ]


def h2_sections(markdown: str, heading: str) -> list[str]:
    positions = _visible_section_positions(markdown)
    sections: list[str] = []
    for index, (level, title, _, content_start) in enumerate(positions):
        if level != 2 or title != heading:
            continue
        end = positions[index + 1][2] if index + 1 < len(positions) else len(markdown)
        sections.append(markdown[content_start:end])
    return sections


def _active_block_line_spans(markdown: str):
    frontmatter = re.match(
        r"\A---\r?\n.*?\r?\n---(?:\r?\n|$)", markdown, re.DOTALL
    )
    frontmatter_end = frontmatter.end() if frontmatter else 0
    fence: tuple[str, int, tuple[str, int, int]] | None = None
    indented_code_cache: dict[int, bool] = {}
    offset = 0
    for line_number, raw_line in enumerate(markdown.splitlines(keepends=True), 1):
        line = raw_line.rstrip("\r\n")
        start = offset
        offset += len(raw_line)
        if start < frontmatter_end:
            continue
        line_end = start + len(line)
        line_indent, _ = _indent_columns(markdown, start, line_end)
        fence_line = _fence_line_parts(markdown, start, line_end)
        if fence is not None and _line_in_fence_container(
            markdown, start, line_end, fence[2]
        ):
            if (
                fence_line is not None
                and fence[0] == fence_line[0]
                and fence_line[1] >= fence[1]
                and (fence[2][0] == "list" or fence[2] == fence_line[3])
                and (fence[2][0] != "list" or line_indent < fence[2][2] + 4)
                and not fence_line[2].strip(" \t\r")
            ):
                fence = None
            continue
        if fence is not None:
            fence = None
        if fence_line is not None and not (
            fence_line[0] == "`" and "`" in fence_line[2]
        ):
            fence = fence_line[0], fence_line[1], fence_line[3]
            continue
        if _indented_code_line(markdown, start, indented_code_cache):
            continue
        yield line_number, line, start, offset


def _html_tag_ranges(markdown: str, active: list[tuple[int, str, int, int]]):
    enabled = bytearray(len(markdown))
    for _, _, start, end in active:
        enabled[start:end] = b"\1" * (end - start)
    ranges: list[tuple[int, int]] = []
    raw_text_tag: tuple[str, int] | None = None
    index = 0
    while index < len(markdown):
        if not enabled[index] or markdown[index] != "<" or _is_escaped(markdown, index):
            index += 1
            continue
        special = None
        for special_open, special_close in (
            ("<!--", "-->"),
            ("<![CDATA[", "]]>"),
            ("<?", "?>"),
        ):
            if markdown.startswith(special_open, index):
                special = special_close
                break
        if special is None and re.match(r"<![A-Z]", markdown[index:]):
            special = ">"
        if special is not None:
            closing = markdown.find(special, index + 2)
            end = len(markdown) if closing < 0 else closing + len(special)
            ranges.append((index, end))
            index = end
            continue
        opener = re.match(
            r"</?([A-Za-z][A-Za-z0-9-]*)(?=[\s/>])|<![A-Z]|<\?",
            markdown[index:],
        )
        if opener is None:
            index += 1
            continue
        quote: str | None = None
        cursor = index + 1
        while cursor < len(markdown) and enabled[cursor]:
            character = markdown[cursor]
            if quote is not None:
                if character == quote:
                    quote = None
            elif character in {'"', "'"}:
                quote = character
            elif character == ">":
                cursor += 1
                ranges.append((index, cursor))
                tag_match = re.match(r"</?([A-Za-z][A-Za-z0-9-]*)", markdown[index:])
                if tag_match:
                    tag = tag_match.group(1).casefold()
                    closing = markdown.startswith("</", index)
                    if tag in {"script", "style", "textarea", "xmp"}:
                        if closing and raw_text_tag and raw_text_tag[0] == tag:
                            ranges.append((raw_text_tag[1], cursor))
                            raw_text_tag = None
                        elif not closing and not markdown[index:cursor].rstrip().endswith("/>"):
                            raw_text_tag = (tag, cursor)
                index = cursor
                break
            cursor += 1
        else:
            index += 1
            continue
    return ranges


def _position_in_ranges(position: int, ranges: list[tuple[int, int]]) -> bool:
    return any(start <= position < end for start, end in ranges)


def _position_inside_ranges(position: int, ranges: list[tuple[int, int]]) -> bool:
    return any(start < position < end for start, end in ranges)


def _inline_code_ranges(
    markdown: str,
    active: list[tuple[int, str, int, int]],
    html_ranges: list[tuple[int, int]],
    preserve_comments: set[str],
) -> list[tuple[int, int]]:
    ranges: list[tuple[int, int]] = []
    block: list[tuple[str, int]] = []
    current_container: tuple[str, int, int] | None = None

    def scan() -> None:
        if not block:
            return
        text = "\n".join(line for line, _ in block)
        starts: list[int] = []
        cursor = 0
        for line, original_start in block:
            starts.extend(original_start + offset for offset in range(len(line)))
            cursor += len(line)
            if cursor < len(text):
                starts.append(original_start + len(line))
                cursor += 1
        index = 0
        while index < len(text):
            if (
                text[index] != "`"
                or _is_escaped(markdown, starts[index])
                or _position_in_ranges(starts[index], html_ranges)
            ):
                index += 1
                continue
            run = 1
            while index + run < len(text) and text[index + run] == "`":
                run += 1
            search = index + run
            while search < len(text):
                search = text.find("`", search)
                if search < 0:
                    break
                closing_run = 1
                while search + closing_run < len(text) and text[search + closing_run] == "`":
                    closing_run += 1
                if closing_run == run and not _position_in_ranges(
                    starts[search], html_ranges
                ):
                    ranges.append((starts[index], starts[search + closing_run - 1] + 1))
                    index = search + closing_run
                    break
                search += closing_run
            else:
                index += run
                continue
            if search < 0:
                index += run
        block.clear()

    previous_line = 0
    html_block = False
    html_literal: str | None = None
    html_special: str | None = None
    html_container: tuple[int, int | None] | None = None
    for line_number, line, start, _ in active:
        line_end = start + len(line)
        content = _strip_container_prefix(line)
        if html_container is not None and not _same_raw_container(
            markdown, start, line_end, html_container
        ):
            html_block = False
            html_literal = None
            html_special = None
            html_container = None
        if html_special is not None:
            if html_special in content:
                html_special = None
                html_container = None
            scan()
            current_container = None
            previous_line = line_number
            continue
        if html_literal is not None:
            if re.search(
                rf"</{re.escape(html_literal)}[ \t]*>", content, re.IGNORECASE
            ):
                html_literal = None
                html_container = None
            scan()
            current_container = None
            previous_line = line_number
            continue
        if html_block:
            if not content.strip():
                html_block = False
                html_container = None
            scan()
            current_container = None
            previous_line = line_number
            continue
        html_open = HTML_LITERAL_OPEN_RE.match(content)
        if html_open:
            tag = html_open.group(1)
            if re.search(rf"</{re.escape(tag)}[ \t]*>", content, re.IGNORECASE) is None:
                html_literal = tag
                html_container = _raw_container(markdown, start, line_end)
            scan()
            current_container = None
            previous_line = line_number
            continue
        if HTML_BLOCK_OPEN_RE.match(content):
            html_block = True
            html_container = _raw_container(markdown, start, line_end)
            scan()
            current_container = None
            previous_line = line_number
            continue
        special_block = _html_special_block(content)
        special_start = (
            start + len(line) - len(content) + content.index("<")
            if special_block is not None
            else -1
        )
        if (
            special_block is not None
            and content.strip() not in preserve_comments
            and not _position_inside_ranges(special_start, html_ranges)
        ):
            closer, closed = special_block
            if not closed:
                html_special = closer
                html_container = _raw_container(markdown, start, line_end)
            scan()
            current_container = None
            previous_line = line_number
            continue
        if HTML_COMPLETE_TAG_RE.fullmatch(content) and not block:
            html_block = True
            html_container = _raw_container(markdown, start, line_end)
            scan()
            current_container = None
            previous_line = line_number
            continue
        boundary = bool(
            not content.strip()
            or SECTION_BOUNDARY_RE.fullmatch(content)
            or RAW_SECTION_BOUNDARY_RE.fullmatch(content)
            or THEMATIC_BREAK_RE.fullmatch(content)
            or SETEXT_BOUNDARY_RE.fullmatch(content)
        )
        if previous_line and line_number != previous_line + 1:
            scan()
            current_container = None
        container = _inline_container(
            markdown, start, line_end, current_container, boundary
        )
        if current_container is not None and container != current_container:
            scan()
            current_container = None
        if boundary:
            scan()
            current_container = None
            if SECTION_BOUNDARY_RE.fullmatch(content):
                block.append((line, start))
                scan()
        else:
            block.append((line, start))
            current_container = container
        previous_line = line_number
    scan()
    return ranges


def visible_line_spans(
    markdown: str,
    preserve_comments: set[str] | None = None,
    *,
    include_raw_html: bool = False,
    preserve_raw_headings: bool = False,
):
    preserved = preserve_comments or set()
    active = list(_active_block_line_spans(markdown))
    html_ranges = _html_tag_ranges(markdown, active)
    code_ranges = _inline_code_ranges(markdown, active, html_ranges, preserved)
    html_literal: str | None = None
    html_block = False
    html_special: str | None = None
    in_comment = False
    paragraph_open = False
    previous_line = 0
    current_container: tuple[str, int, int] | None = None
    html_container: tuple[int, int | None] | None = None
    for line_number, raw_line, start, end in active:
        line = raw_line
        line_end = start + len(line)
        if previous_line and line_number != previous_line + 1:
            paragraph_open = False
            current_container = None
        previous_line = line_number
        raw_semantic_line = _strip_container_prefix(line)
        boundary = bool(
            not raw_semantic_line.strip()
            or SECTION_BOUNDARY_RE.fullmatch(raw_semantic_line)
            or RAW_SECTION_BOUNDARY_RE.fullmatch(raw_semantic_line)
            or THEMATIC_BREAK_RE.fullmatch(raw_semantic_line)
            or SETEXT_BOUNDARY_RE.fullmatch(raw_semantic_line)
        )
        container = _inline_container(
            markdown, start, line_end, current_container, boundary
        )
        if current_container is not None and container != current_container:
            paragraph_open = False
        current_container = None if boundary else container
        if (
            html_container is not None
            and not include_raw_html
            and not _same_raw_container(markdown, start, line_end, html_container)
        ):
            html_block = False
            html_literal = None
            html_special = None
            html_container = None
        if html_special is not None and not include_raw_html:
            if html_special in _strip_container_prefix(line):
                html_special = None
                html_container = None
            continue
        if html_block and not include_raw_html:
            if not _strip_container_prefix(line).strip():
                html_block = False
                html_container = None
            continue
        if html_literal is not None and not include_raw_html:
            if re.search(rf"</{re.escape(html_literal)}[ \t]*>", line, re.IGNORECASE):
                html_literal = None
                html_container = None
            continue
        visible = list(line)
        for range_start, range_end in code_ranges:
            overlap_start = max(start, range_start)
            overlap_end = min(start + len(line), range_end)
            if overlap_start < overlap_end:
                visible[overlap_start - start : overlap_end - start] = " " * (
                    overlap_end - overlap_start
                )
        line = "".join(visible)
        if not in_comment and line.strip() in preserved:
            yield line_number, line, start, end
            continue
        semantic_line = _strip_container_prefix(line)
        special_block = _html_special_block(semantic_line)
        special_start = (
            start + len(line) - len(semantic_line) + semantic_line.index("<")
            if special_block is not None
            else -1
        )
        if (
            special_block is not None
            and not include_raw_html
            and not _position_inside_ranges(special_start, html_ranges)
        ):
            closer, closed = special_block
            if not closed:
                html_special = closer
                html_container = _raw_container(markdown, start, line_end)
            paragraph_open = False
            continue
        visible = list(line)
        cursor = 0
        while cursor < len(line):
            if in_comment:
                comment_end = line.find("-->", cursor)
                if comment_end < 0:
                    visible[cursor:] = " " * (len(line) - cursor)
                    break
                visible[cursor : comment_end + 3] = " " * (comment_end + 3 - cursor)
                cursor = comment_end + 3
                in_comment = False
                continue
            comment_start = line.find("<!--", cursor)
            if comment_start < 0:
                break
            absolute = start + comment_start
            if (
                _is_escaped(markdown, absolute)
                or _position_in_ranges(absolute, html_ranges)
                or _position_in_ranges(absolute, code_ranges)
            ):
                cursor = comment_start + 4
                continue
            comment_end = line.find("-->", comment_start + 4)
            if comment_end < 0:
                visible[comment_start:] = " " * (len(line) - comment_start)
                in_comment = True
                break
            visible[comment_start : comment_end + 3] = " " * (
                comment_end + 3 - comment_start
            )
            cursor = comment_end + 3
        line = "".join(visible)
        semantic_line = _strip_container_prefix(line)
        html_open = HTML_LITERAL_OPEN_RE.match(semantic_line)
        if html_open and not include_raw_html:
            tag = html_open.group(1)
            if re.search(
                rf"</{re.escape(tag)}[ \t]*>", semantic_line, re.IGNORECASE
            ) is None:
                html_literal = tag
                html_container = _raw_container(markdown, start, line_end)
            paragraph_open = False
            continue
        visible_raw_heading = bool(
            preserve_raw_headings
            and RAW_SECTION_BOUNDARY_RE.fullmatch(semantic_line)
        )
        if (
            HTML_BLOCK_OPEN_RE.match(semantic_line)
            and not include_raw_html
            and not visible_raw_heading
        ):
            html_block = True
            html_container = _raw_container(markdown, start, line_end)
            paragraph_open = False
            continue
        if (
            HTML_COMPLETE_TAG_RE.fullmatch(semantic_line)
            and not paragraph_open
            and not include_raw_html
            and not visible_raw_heading
        ):
            html_block = True
            html_container = _raw_container(markdown, start, line_end)
            paragraph_open = False
            continue
        yield line_number, line, start, end
        paragraph_open = bool(
            semantic_line.strip()
            and not SECTION_BOUNDARY_RE.fullmatch(semantic_line)
            and not RAW_SECTION_BOUNDARY_RE.fullmatch(semantic_line)
            and not THEMATIC_BREAK_RE.fullmatch(semantic_line)
            and not SETEXT_BOUNDARY_RE.fullmatch(semantic_line)
        )


def visible_marker_spans(
    markdown: str, start_marker: str, end_marker: str
) -> tuple[list[tuple[int, int]], list[str]]:
    markers = []
    for _, line, start, _ in visible_line_spans(
        markdown, {start_marker, end_marker}
    ):
        stripped = line.strip()
        if stripped in {start_marker, end_marker}:
            marker_start = start + line.index(stripped)
            markers.append((stripped, marker_start, marker_start + len(stripped)))
    spans: list[tuple[int, int]] = []
    errors: list[str] = []
    opened: int | None = None
    for marker, start, end in markers:
        if marker == start_marker:
            if opened is not None:
                errors.append("nested start marker")
            opened = start
        elif opened is None:
            errors.append("end marker without start marker")
        else:
            spans.append((opened, end))
            opened = None
    if opened is not None:
        errors.append("start marker without end marker")
    return spans, errors


def _unfenced_lines(markdown: str, *, include_raw_html: bool = False):
    for line_number, line, _, _ in visible_line_spans(
        markdown, include_raw_html=include_raw_html
    ):
        yield line_number, line


def _without_raw_html_tags(text: str) -> str:
    rendered = list(text)
    index = 0
    while index < len(text):
        if (
            text[index] != "<"
            or _is_escaped(text, index)
            or re.match(
                r"</?[A-Za-z][A-Za-z0-9-]*(?=[\s/>])|<![A-Z]|<\?",
                text[index:],
            )
            is None
        ):
            index += 1
            continue
        quote: str | None = None
        cursor = index + 1
        while cursor < len(text):
            character = text[cursor]
            if quote is not None:
                if character == quote:
                    quote = None
            elif character in {'"', "'"}:
                quote = character
            elif character == ">":
                cursor += 1
                for position in range(index, cursor):
                    if rendered[position] not in "\r\n":
                        rendered[position] = " "
                index = cursor
                break
            cursor += 1
        else:
            index += 1
    return "".join(rendered)


def _strip_container_prefix(line: str) -> str:
    value = line
    while True:
        quote = re.match(r"^ {0,3}>[ \t]?", value)
        if quote is None:
            break
        value = value[quote.end() :]
    marker = LIST_MARKER_RE.match(value)
    return value[marker.end() :] if marker else value


def _reference_document_view(markdown: str) -> str:
    rendered: list[str] = []
    previous_line = 0
    list_indent: int | None = None
    for line_number, raw_line, _, _ in visible_line_spans(markdown):
        while previous_line and previous_line + 1 < line_number:
            rendered.append("")
            previous_line += 1
        line = raw_line
        while True:
            quote = re.match(r"^ {0,3}>[ \t]?", line)
            if quote is None:
                break
            line = line[quote.end() :]
        base_indent = 0
        if list_indent is not None and line.strip():
            columns, _ = _indent_columns(line, 0, len(line))
            if columns >= list_indent:
                line = _remove_indent_columns(line, list_indent)
                base_indent = list_indent
            else:
                list_indent = None
        marker = LIST_MARKER_RE.match(line)
        if marker:
            list_indent = base_indent + marker.end()
            line = line[marker.end() :]
        rendered.append(line)
        previous_line = line_number
    return "\n".join(rendered)


def _html_view(block: str) -> str:
    return "\n".join(_strip_container_prefix(line) for line in block.splitlines())


def _inline_blocks(markdown: str, *, include_raw_html: bool = False):
    current: list[str] = []
    current_container: tuple[str, int, int] | None = None
    previous_line = 0

    def flush():
        if current:
            block = "\n".join(current)
            current.clear()
            return block
        return None

    for line_number, line, start, _ in visible_line_spans(
        markdown, include_raw_html=include_raw_html
    ):
        if previous_line and line_number != previous_line + 1:
            if (block := flush()) is not None:
                yield block
            current_container = None
        previous_line = line_number
        content = _strip_container_prefix(line)
        raw_content = _strip_container_prefix(
            markdown[start : start + len(line)]
        )
        standalone = bool(
            SECTION_BOUNDARY_RE.fullmatch(content)
            or RAW_SECTION_BOUNDARY_RE.fullmatch(content)
            or THEMATIC_BREAK_RE.fullmatch(content)
        )
        boundary = bool(
            not raw_content.strip()
            or standalone
            or SETEXT_BOUNDARY_RE.fullmatch(content)
        )
        container = _inline_container(
            markdown,
            start,
            start + len(line),
            current_container,
            boundary,
        )
        if current_container is not None and container != current_container:
            if (block := flush()) is not None:
                yield block
            current_container = None
        if not raw_content.strip():
            if (block := flush()) is not None:
                yield block
            current_container = None
            continue
        if standalone and current:
            if (block := flush()) is not None:
                yield block
        current.append(line)
        current_container = container
        if standalone or SETEXT_BOUNDARY_RE.fullmatch(content):
            if (block := flush()) is not None:
                yield block
            current_container = None
    if (block := flush()) is not None:
        yield block


def markdown_link_targets(markdown: str):
    """Yield inline/image and reference-definition targets outside fences."""
    for block in _inline_blocks(markdown):
        markdown_view = _without_raw_html_tags(block).replace("`", " ")
        inline_spans: list[tuple[int, int]] = []
        for target, target_start, target_end, link_start, link_end in iter_inline_links_with_spans(
            markdown_view, include_images=True, _block_aware=False
        ):
            inline_spans.append((link_start, link_end))
            if (
                target_start > 0
                and target_end < len(markdown_view)
                and markdown_view[target_start - 1] == "<"
                and markdown_view[target_end] == ">"
            ):
                target = f"<{target}>"
            yield target
        yield from (
            match.group(1)
            for match in AUTOLINK_RE.finditer(markdown_view)
            if not _position_in_ranges(match.start(), inline_spans)
        )
    yield from (
        _unescape_markdown_punctuation(match.group(1))
        for match in REFERENCE_DEFINITION_RE.finditer(
            _reference_document_view(markdown)
        )
    )
    for block in _inline_blocks(markdown, include_raw_html=True):
        parser = _HTMLTargetParser()
        parser.feed(_html_view(block))
        parser.close()
        yield from parser.targets


def canonical_section_links(
    markdown: str,
    heading: str,
    *,
    required: bool = True,
) -> tuple[list[str], list[str]]:
    """Extract exact top-level ``- [label](repo/path)`` entries from one H2."""
    sections = h2_sections(markdown, heading)
    if not sections:
        return [], [f"missing section: ## {heading}"] if required else []
    errors = (
        [f"duplicate section: ## {heading}"] if len(sections) != 1 else []
    )
    links: list[str] = []
    for line_number, line in _unfenced_lines(sections[0]):
        candidate = line
        if " — " in line:
            candidate, description = line.split(" — ", 1)
            if not description.strip() or any(
                character in description for character in "[]\r\n"
            ):
                errors.append(
                    f"## {heading} line {line_number}: link description must be plain text"
                )
                continue
        match = CANONICAL_LINK_RE.fullmatch(candidate)
        if match:
            target = relative_link_target(match.group("target"))
            if target is not None and target not in links:
                links.append(target)
                continue
            if target in links:
                errors.append(
                    f"## {heading} line {line_number}: duplicate canonical link: {target}"
                )
            else:
                errors.append(
                    f"## {heading} line {line_number}: links must be top-level "
                    "repo-relative '- [label](path)' entries"
                )
            continue
        if "[" in line and "](" in line:
            errors.append(
                f"## {heading} line {line_number}: links must be top-level "
                "repo-relative '- [label](path)' entries"
            )
    if required and not links and not errors:
        errors.append(f"## {heading} requires a top-level repo-relative link")
    return links, errors
