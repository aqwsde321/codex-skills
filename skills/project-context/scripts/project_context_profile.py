from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import PurePosixPath

from project_context_coverage import committed_tree_paths, is_context_relevant_path
from project_context_repository import git_show_many
from project_context_safety import run_git_bytes


PROFILE_VERSION = 3
MAX_REPORTED_PATHS = 32
GIT_GREP_CHUNK_SIZE = 256
NON_PRODUCTION_SOURCE_SEGMENTS = {
    "build",
    "docs",
    "documentation",
    "e2e",
    "evals",
    "examples",
    "generated",
    "generated-sources",
    "out",
    "samples",
    "target",
    "test",
    "tests",
}
GENERATED_RESOURCE_SEGMENTS = {"build", "out", "target"}
NON_RUNTIME_RESOURCE_SEGMENTS = {
    "docs",
    "documentation",
    "e2e",
    "evals",
    "examples",
    "samples",
}

SPRING_MANIFEST_NAMES = {
    "build.gradle",
    "build.gradle.kts",
    "pom.xml",
}
MANIFEST_COMMENT_RE = re.compile(
    r"<!--[\s\S]*?-->|/[*][\s\S]*?[*]/|//[^\r\n]*",
)
SPRING_APPLICATION_RE = re.compile(
    r"(?m)^[ \t]*@[A-Za-z0-9_$.]*SpringBootApplication\b"
)
GRADLE_BOOT_PLUGIN_RE = re.compile(
    r"(?:\bid\s*(?:\(\s*)?['\"]org[.]springframework[.]boot['\"]"
    r"|\bapply\s+plugin\s*:\s*['\"]org[.]springframework[.]boot['\"])",
    re.IGNORECASE,
)
GRADLE_BOOT_STARTER_RE = re.compile(
    r"['\"]org[.]springframework[.]boot:spring-boot-starter(?:-[^'\"]+)?[^'\"]*['\"]",
    re.IGNORECASE,
)
GRADLE_PLUGIN_ALIAS_RE = re.compile(
    r"(?<![A-Za-z0-9_.])alias\s*[(]\s*libs[.]plugins[.]([A-Za-z0-9_.]+)\s*[)]"
)
GRADLE_LIBRARY_ALIAS_RE = re.compile(
    r"(?<![A-Za-z0-9_.])libs[.]"
    r"(?!plugins(?:[.]|\b)|bundles(?:[.]|\b)|versions(?:[.]|\b))"
    r"([A-Za-z0-9_.]+?)(?:[.]get\s*[(]\s*[)])?(?![A-Za-z0-9_.(])"
)
GRADLE_PROJECT_DEPENDENCY_RE = re.compile(
    r"(?<![A-Za-z0-9_.])project\s*[(]\s*(?:path\s*[:=]\s*)?"
    r"['\"](?P<path>:[A-Za-z0-9_.:-]+)['\"]"
)
GRADLE_PROJECTS_ACCESSOR_RE = re.compile(
    r"(?<![A-Za-z0-9_.])projects"
    r"(?P<path>(?:[.][A-Za-z_][A-Za-z0-9_]*)+)"
)
VERSION_CATALOG_SUFFIX = "gradle/libs.versions.toml"
MAVEN_SPRING_RE = re.compile(
    r"<groupId>\s*org[.]springframework[.]boot\s*</groupId>\s*"
    r"<artifactId>\s*spring-boot-(?:starter(?:-[^<\s]+)?|dependencies|maven-plugin)\s*</artifactId>",
    re.IGNORECASE,
)
MAVEN_DEPENDENCY_MANAGEMENT_RE = re.compile(
    r"<dependencyManagement\b[^>]*>[\s\S]*?</dependencyManagement>",
    re.IGNORECASE,
)
MAVEN_PLUGIN_MANAGEMENT_RE = re.compile(
    r"<pluginManagement\b[^>]*>[\s\S]*?</pluginManagement>",
    re.IGNORECASE,
)
MAVEN_TEST_DEPENDENCY_RE = re.compile(
    r"<dependency\b[^>]*>"
    r"(?=(?:(?!</dependency>)[\s\S])*?<scope>\s*test\s*</scope>)"
    r"(?:(?!</dependency>)[\s\S])*</dependency>",
    re.IGNORECASE,
)
MAVEN_PARENT_BLOCK_RE = re.compile(
    r"<parent\b[^>]*>[\s\S]*?</parent>", re.IGNORECASE
)
MAVEN_DEPENDENCY_BLOCK_RE = re.compile(
    r"<dependency\b[^>]*>[\s\S]*?</dependency>", re.IGNORECASE
)
MAVEN_PLUGIN_BLOCK_RE = re.compile(
    r"<plugin\b[^>]*>[\s\S]*?</plugin>", re.IGNORECASE
)
SPRING_CONFIG_RE = re.compile(
    r"^(?:application|bootstrap)(?:-[^.]+)?[.](?:yml|yaml|properties)$",
    re.IGNORECASE,
)
SENSITIVE_PATH_RE = re.compile(
    r"(?:^|[/\-_.])(credential|credentials|private|secret|secrets|token|tokens)(?:[/\-_.]|$)",
    re.IGNORECASE,
)

CAPABILITY_MARKERS = {
    "actuator": ("spring-boot-starter-actuator",),
    "batch": ("spring-boot-starter-batch",),
    "data-jpa": ("spring-boot-starter-data-jpa", "jakarta.persistence"),
    "flyway": ("flyway-core", "org.flywaydb"),
    "liquibase": ("liquibase-core", "org.liquibase"),
    "messaging": (
        "spring-kafka",
        "spring-boot-starter-amqp",
        "spring-boot-starter-artemis",
    ),
    "mybatis": ("mybatis-spring", "mybatis-spring-boot",),
    "reactive-web": ("spring-boot-starter-webflux",),
    "security": ("spring-boot-starter-security", "spring-security-"),
    "validation": ("spring-boot-starter-validation", "jakarta.validation"),
    "web": ("spring-boot-starter-web",),
}

SOURCE_CAPABILITY_MARKERS = {
    "batch": ("@EnableBatchProcessing", "@JobScope", "@StepScope"),
    "data-jpa": ("@Entity", "@MappedSuperclass", "JpaRepository", "EntityManager"),
    "messaging": ("@KafkaListener", "@RabbitListener", "@JmsListener"),
    "mybatis": ("@Mapper", "SqlSessionFactory", "SqlSessionTemplate"),
    "reactive-web": ("RouterFunction", "WebFluxConfigurer"),
    "scheduling": ("@Scheduled", "@EnableScheduling"),
    "security": ("SecurityFilterChain", "@EnableMethodSecurity", "@EnableWebSecurity"),
    "validation": ("@Validated", "@Valid"),
    "web": (
        "@RestController",
        "@Controller",
        "@RequestMapping",
        "@GetMapping",
        "@PostMapping",
        "@PutMapping",
        "@PatchMapping",
        "@DeleteMapping",
    ),
}

BASE_INSPECTION_TARGETS = (
    "application-entrypoint",
    "configuration-and-profiles",
    "exception-and-validation-boundaries",
    "external-integrations",
    "tests-and-operations",
)
CAPABILITY_INSPECTION_TARGETS = {
    "actuator": "observability-and-health",
    "batch": "batch-jobs-and-restart-boundaries",
    "data-jpa": "persistence-and-transaction-boundaries",
    "flyway": "database-migrations",
    "liquibase": "database-migrations",
    "messaging": "message-delivery-and-retry-boundaries",
    "mybatis": "persistence-and-transaction-boundaries",
    "reactive-web": "reactive-request-flow",
    "scheduling": "scheduling-and-concurrency",
    "security": "authentication-and-authorization",
    "validation": "request-validation",
    "web": "request-flow",
}


def _git_text(root, commit: str, path: str) -> str:
    return run_git_bytes(root, ["show", f"{commit}:{path}"]).decode(
        "utf-8", errors="replace"
    )


def _git_grep_source_paths(
    root,
    commit: str,
    markers: tuple[str, ...],
    paths: list[str],
) -> list[str]:
    matches = set()
    for offset in range(0, len(paths), GIT_GREP_CHUNK_SIZE):
        chunk = paths[offset : offset + GIT_GREP_CHUNK_SIZE]
        args = ["git", "--no-pager", "grep", "-l", "-z", "-F"]
        for marker in markers:
            args.extend(["-e", marker])
        args.extend([commit, "--", *chunk])
        try:
            result = subprocess.run(
                args,
                cwd=root,
                check=False,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env={**os.environ, "GIT_LITERAL_PATHSPECS": "1"},
            )
        except OSError as error:
            raise ValueError(f"git grep failed: {error}") from error
        if result.returncode == 1:
            continue
        if result.returncode != 0:
            message = result.stderr.decode(errors="replace").strip() or "unknown git error"
            raise ValueError(f"git grep failed: {message}")
        prefix = f"{commit}:"
        matches.update(
            decoded[len(prefix) :] if decoded.startswith(prefix) else decoded
            for path in result.stdout.split(b"\0")
            if path
            for decoded in [os.fsdecode(path)]
        )
    return sorted(matches)


def _spring_entrypoints(root, commit: str, paths: list[str]) -> list[str]:
    candidates = _git_grep_source_paths(
        root,
        commit,
        ("SpringBootApplication",),
        paths,
    )
    return [
        path
        for path in candidates
        if _is_production_source_path(path)
        and SPRING_APPLICATION_RE.search(
            source_code_only(_git_text(root, commit, path))
        )
    ]


def _without_manifest_comments(text: str) -> str:
    return MANIFEST_COMMENT_RE.sub("", text)


def _catalog_accessor(alias: str) -> str:
    return ".".join(
        segment for segment in re.split(r"[-_.]+", alias) if segment
    )


def _catalog_coordinate(value: object) -> str | None:
    if isinstance(value, str):
        parts = value.split(":")
        if len(parts) < 2:
            return None
        group, name = parts[:2]
    elif isinstance(value, dict):
        module = value.get("module")
        if isinstance(module, str):
            parts = module.split(":")
            if len(parts) != 2:
                return None
            group, name = parts
        else:
            group = value.get("group")
            name = value.get("name")
            if not isinstance(group, str) or not isinstance(name, str):
                return None
    else:
        return None
    if not all(
        re.fullmatch(r"[A-Za-z0-9_.-]+", part or "")
        for part in (group, name)
    ):
        return None
    return f"{group}:{name}"


def _catalog_plugin_id(value: object) -> str | None:
    if not isinstance(value, dict):
        return None
    plugin_id = value.get("id")
    if not isinstance(plugin_id, str) or not re.fullmatch(
        r"[A-Za-z0-9_.-]+", plugin_id
    ):
        return None
    return plugin_id


def _scan_toml(value: str) -> tuple[str, int, int]:
    quote = ""
    escaped = False
    braces = 0
    brackets = 0
    for index, char in enumerate(value):
        if escaped:
            escaped = False
            continue
        if quote == '"' and char == "\\":
            escaped = True
            continue
        if char in {'"', "'"}:
            quote = "" if quote == char else char if not quote else quote
            continue
        if char == "#" and not quote:
            return value[:index], braces, brackets
        if not quote:
            braces += (char == "{") - (char == "}")
            brackets += (char == "[") - (char == "]")
            if braces < 0 or brackets < 0:
                return value[: index + 1], -1, -1
    return value, braces, brackets


def _without_toml_comment(line: str) -> str:
    return _scan_toml(line)[0]


def _toml_collection_balance(value: str) -> tuple[int, int]:
    _, braces, brackets = _scan_toml(value)
    return braces, brackets


def _toml_string(value: str) -> str | None:
    value = value.strip()
    if not value:
        return None
    if value[0] == "'":
        match = re.fullmatch(r"'(?P<inner>[^'\r\n]*)'", value)
        return match.group("inner") if match else None
    if value[0] != '"' or not re.fullmatch(
        r'"(?:\\.|[^"\\\r\n])*"', value
    ):
        return None
    index = 1
    while index < len(value) - 1:
        if value[index] != "\\":
            index += 1
            continue
        escape = value[index + 1]
        if escape in {'"', "\\", "b", "t", "n", "f", "r"}:
            index += 2
            continue
        if escape == "u" and re.fullmatch(
            r"[0-9A-Fa-f]{4}", value[index + 2 : index + 6]
        ):
            index += 6
            continue
        return None
    try:
        parsed = json.loads(value)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None
    return parsed if isinstance(parsed, str) else None


def _toml_value_end(value: str, start: int) -> int | None:
    if start >= len(value):
        return None
    if value[start] in {'"', "'"}:
        quote = value[start]
        index = start + 1
        while index < len(value):
            if quote == '"' and value[index] == "\\":
                index += 2
                continue
            if value[index] == quote:
                return index + 1
            index += 1
        return None
    if value[start] in "[{":
        pairs = {"[": "]", "{": "}"}
        stack = [pairs[value[start]]]
        quote = ""
        index = start + 1
        while index < len(value):
            char = value[index]
            if quote:
                if quote == '"' and char == "\\":
                    index += 2
                    continue
                if char == quote:
                    quote = ""
            elif char in {'"', "'"}:
                quote = char
            elif char in pairs:
                stack.append(pairs[char])
            elif char in "]}":
                if not stack or char != stack.pop():
                    return None
                if not stack:
                    return index + 1
            index += 1
        return None
    match = re.match(r"[^\s,]+", value[start:])
    return start + match.end() if match else None


def _toml_inline_table(value: str) -> dict[str, str] | None:
    value = value.strip()
    if not value.startswith("{") or not value.endswith("}"):
        return None
    body = value[1:-1]
    fields = {}
    index = 0
    while True:
        while index < len(body) and body[index].isspace():
            index += 1
        if index == len(body):
            return fields
        key_match = re.match(r"[A-Za-z0-9_.-]+", body[index:])
        if key_match is None:
            return None
        key = key_match.group(0)
        index += key_match.end()
        while index < len(body) and body[index].isspace():
            index += 1
        if index == len(body) or body[index] != "=" or any(
            key == previous
            or key.startswith(previous + ".")
            or previous.startswith(key + ".")
            for previous in fields
        ):
            return None
        index += 1
        while index < len(body) and body[index].isspace():
            index += 1
        end = _toml_value_end(body, index)
        if end is None:
            return None
        raw_value = body[index:end]
        if raw_value.startswith("{") and _toml_inline_table(raw_value) is None:
            return None
        if raw_value.startswith("[") and not _toml_string_array(raw_value):
            return None
        if (
            raw_value[0] not in "[{"
            and _toml_string(raw_value) is None
            and raw_value not in {"true", "false"}
        ):
            return None
        fields[key] = raw_value
        index = end
        while index < len(body) and body[index].isspace():
            index += 1
        if index == len(body):
            return fields
        if body[index] != ",":
            return None
        index += 1
        if not body[index:].strip():
            return None


def _toml_string_array(value: str) -> bool:
    value = value.strip()
    if not value.startswith("[") or not value.endswith("]"):
        return False
    body = value[1:-1]
    index = 0
    while True:
        while index < len(body) and body[index].isspace():
            index += 1
        if index == len(body):
            return True
        end = _toml_value_end(body, index)
        if end is None or _toml_string(body[index:end]) is None:
            return False
        index = end
        while index < len(body) and body[index].isspace():
            index += 1
        if index == len(body):
            return True
        if body[index] != ",":
            return False
        index += 1


def _toml_assignment(
    value: str,
) -> tuple[str, tuple[str, ...], str] | None:
    raw_key, separator, raw_value = value.partition("=")
    if not separator or not raw_value.strip():
        return None
    raw_key = raw_key.strip()
    quoted = len(raw_key) >= 2 and raw_key[0] in {'"', "'"}
    if quoted:
        key = _toml_string(raw_key)
        if key is None or not re.fullmatch(r"[A-Za-z0-9_.-]+", key):
            return None
        key_path = (key,)
    else:
        if not re.fullmatch(
            r"[A-Za-z0-9_-]+(?:[.][A-Za-z0-9_-]+)*",
            raw_key,
        ):
            return None
        key = raw_key
        key_path = tuple(raw_key.split("."))
    return key, key_path, raw_value.strip()


def _valid_catalog_value(section: str, value: str) -> bool:
    string_value = _toml_string(value)
    table_value = _toml_inline_table(value)
    array_value = _toml_string_array(value)
    if section == "versions":
        return string_value is not None or bool(table_value)
    if section == "bundles":
        return array_value
    return string_value is not None or bool(table_value) or array_value


def _parse_version_catalog(
    text: str,
) -> tuple[dict[str, str], dict[str, str]]:
    aliases = {"plugins": {}, "libraries": {}}
    collisions = {"plugins": set(), "libraries": set()}
    section = ""
    statement = ""
    seen_sections = set()
    keys_by_section: dict[str, set[tuple[str, ...]]] = {}

    def add_statement(kind: str, alias: str, raw_value: str) -> bool:
        inline_table = _toml_inline_table(raw_value)
        if kind == "plugins":
            if inline_table is None:
                return False
            plugin_id = _toml_string(inline_table.get("id", ""))
            parsed = _catalog_plugin_id({"id": plugin_id})
        else:
            parsed = _toml_string(raw_value)
            if parsed is None:
                if inline_table is None:
                    return False
                module = _toml_string(inline_table.get("module", ""))
                group = _toml_string(inline_table.get("group", ""))
                name = _toml_string(inline_table.get("name", ""))
                parsed = module or (f"{group}:{name}" if group and name else None)
            parsed = _catalog_coordinate(parsed)
        if parsed is None:
            return False
        accessor = _catalog_accessor(alias)
        if accessor in collisions[kind]:
            return True
        if accessor in aliases[kind]:
            aliases[kind].pop(accessor)
            collisions[kind].add(accessor)
            return True
        aliases[kind][accessor] = parsed
        return True

    def register_key(section_name: str, key_path: tuple[str, ...]) -> bool:
        existing_paths = keys_by_section.setdefault(section_name, set())
        if any(
            key_path[: len(existing)] == existing
            or existing[: len(key_path)] == key_path
            for existing in existing_paths
        ):
            return False
        existing_paths.add(key_path)
        return True

    for raw_line in text.splitlines():
        line = _without_toml_comment(raw_line).strip()
        if not statement and re.fullmatch(r"\[[^][]+\]", line):
            section = line[1:-1].strip()
            if section in seen_sections:
                return {}, {}
            seen_sections.add(section)
            if section.startswith(
                ("versions.", "plugins.", "libraries.", "bundles.")
            ):
                return {}, {}
            continue
        if not line:
            continue
        if not statement and "=" not in line:
            return {}, {}
        statement = f"{statement} {line}".strip()
        braces, brackets = _toml_collection_balance(statement)
        if braces < 0 or brackets < 0:
            return {}, {}
        if braces > 0 or brackets > 0:
            continue
        assignment = _toml_assignment(statement)
        if assignment is None:
            return {}, {}
        key, key_path, raw_value = assignment
        if not register_key(section, key_path):
            return {}, {}
        if section in aliases:
            if not add_statement(section, key, raw_value):
                return {}, {}
        elif not _valid_catalog_value(section, raw_value):
            return {}, {}
        statement = ""
    if statement:
        return {}, {}
    # ponytail: the deterministic parser accepts conventional catalog assignments;
    # revisit when multiline string aliases become part of supported Gradle catalogs.
    return aliases["plugins"], aliases["libraries"]


def _catalog_root(path: str) -> str | None:
    if path == VERSION_CATALOG_SUFFIX:
        return ""
    suffix = f"/{VERSION_CATALOG_SUFFIX}"
    return path[: -len(suffix)] if path.endswith(suffix) else None


def _nearest_version_catalog(
    manifest_path: str,
    catalog_paths: list[str],
) -> str | None:
    candidates = []
    for path in catalog_paths:
        catalog_root = _catalog_root(path)
        if catalog_root is None:
            continue
        if not catalog_root or manifest_path.startswith(f"{catalog_root}/"):
            candidates.append((len(PurePosixPath(catalog_root).parts), path))
    return max(candidates)[1] if candidates else None


def _expand_gradle_catalog_aliases(
    text: str,
    plugin_aliases: dict[str, str],
    library_aliases: dict[str, str],
) -> str:
    def plugin_replacement(match: re.Match[str]) -> str:
        plugin_id = plugin_aliases.get(match.group(1))
        return f'id "{plugin_id}"' if plugin_id else match.group(0)

    def library_replacement(match: re.Match[str]) -> str:
        module = library_aliases.get(match.group(1))
        return f'"{module}"' if module else match.group(0)

    def replace_code_matches(value: str, pattern: re.Pattern, replacement) -> str:
        masked = source_code_only(value, groovy_literals=True)
        parts = []
        cursor = 0
        for match in pattern.finditer(masked):
            parts.append(value[cursor : match.start()])
            parts.append(replacement(match))
            cursor = match.end()
        parts.append(value[cursor:])
        return "".join(parts)

    expanded = replace_code_matches(text, GRADLE_PLUGIN_ALIAS_RE, plugin_replacement)
    return replace_code_matches(
        expanded,
        GRADLE_LIBRARY_ALIAS_RE,
        library_replacement,
    )


def source_code_only(text: str, *, groovy_literals: bool = False) -> str:
    result = []
    state = "code"
    index = 0
    block_depth = 0

    def mask(value: str) -> str:
        return "".join(char if char in "\r\n" else " " for char in value)

    def has_slashy_end(position: int) -> bool:
        position += 1
        while position < len(text) and text[position] not in "\r\n":
            if text[position] == "\\":
                position += 2
                continue
            if text[position] == "/":
                return True
            position += 1
        return False

    while index < len(text):
        pair = text[index : index + 2]
        triple = text[index : index + 3]
        char = text[index]
        if state == "code":
            if pair == "//":
                state = "line-comment"
                result.append("  ")
                index += 2
            elif pair == "/*":
                state = "block-comment"
                block_depth = 1
                result.append("  ")
                index += 2
            elif groovy_literals and pair == "$/":
                state = "dollar-slashy-string"
                result.append("  ")
                index += 2
            elif groovy_literals and char == "/" and has_slashy_end(index):
                state = "slashy-string"
                result.append(" ")
                index += 1
            elif triple == '\"\"\"':
                state = "triple-string"
                result.append("   ")
                index += 3
            elif char == '"':
                state = "string"
                result.append(" ")
                index += 1
            elif char == "'":
                state = "char"
                result.append(" ")
                index += 1
            else:
                result.append(char)
                index += 1
        elif state == "line-comment":
            result.append(mask(char))
            index += 1
            if char in "\r\n":
                state = "code"
        elif state == "block-comment":
            if pair == "/*":
                block_depth += 1
                result.append("  ")
                index += 2
            elif pair == "*/":
                block_depth -= 1
                result.append("  ")
                index += 2
                if block_depth == 0:
                    state = "code"
            else:
                result.append(mask(char))
                index += 1
        elif state == "triple-string":
            if triple == '\"\"\"':
                state = "code"
                result.append("   ")
                index += 3
            else:
                result.append(mask(char))
                index += 1
        elif state == "slashy-string":
            if char == "\\" and index + 1 < len(text):
                result.append(mask(text[index : index + 2]))
                index += 2
            else:
                result.append(mask(char))
                index += 1
                if char == "/":
                    state = "code"
        elif state == "dollar-slashy-string":
            if pair == "/$":
                result.append("  ")
                index += 2
                state = "code"
            else:
                result.append(mask(char))
                index += 1
        else:
            delimiter = '"' if state == "string" else "'"
            if char == "\\" and index + 1 < len(text):
                result.append(mask(text[index : index + 2]))
                index += 2
            else:
                result.append(mask(char))
                index += 1
                if char == delimiter:
                    state = "code"
    # ponytail: this masks Java/Kotlin literals plus common Gradle Groovy slashy forms,
    # not each language's full grammar; extend only for a demonstrated false positive.
    return "".join(result)


def _without_inactive_gradle_plugins(text: str) -> str:
    masked = list(text)
    for match in GRADLE_BOOT_PLUGIN_RE.finditer(text):
        if match.group(0).lstrip().casefold().startswith("apply"):
            continue
        boundary = re.search(
            r"(?m)^[ \t]*(?:id\b|alias\b)|}",
            text[match.end() :],
        )
        end = (
            match.end() + boundary.start()
            if boundary
            else min(len(text), match.end() + 512)
        )
        if re.search(r"\bapply\s+false\b", text[match.end() : end], re.IGNORECASE):
            for index in range(match.start(), match.end()):
                if masked[index] not in "\r\n":
                    masked[index] = " "
    return "".join(masked)


def _gradle_runtime_dependencies(text: str, *, project_scope: bool = False) -> str:
    dependency_suffixes = (
        ("api", "compile", "implementation", "runtime", "runtimeonly")
        if project_scope
        else (
            "annotationprocessor",
            "api",
            "compile",
            "compileonly",
            "developmentonly",
            "implementation",
            "kapt",
            "runtime",
            "runtimeonly",
        )
    )
    declarations = []
    selected_until = -1
    for match in re.finditer(r"\b[A-Za-z_][A-Za-z0-9_]*\b", text):
        if match.start() < selected_until:
            continue
        configuration = match.group(0).casefold()
        if project_scope:
            if configuration not in dependency_suffixes:
                continue
        elif "test" in configuration or not configuration.endswith(
            dependency_suffixes
        ):
            continue
        cursor = match.end()
        while cursor < len(text) and text[cursor] in " \t":
            cursor += 1
        if cursor >= len(text) or text[cursor] == "=":
            continue
        if cursor >= len(text) or text[cursor] != "(":
            end = text.find("\n", cursor)
            end = len(text) if end < 0 else end
        else:
            depth = 0
            quote = None
            end = len(text)
            index = cursor
            while index < len(text):
                char = text[index]
                if quote:
                    if char == "\\":
                        index += 2
                        continue
                    if char == quote:
                        quote = None
                elif char in {'"', "'"}:
                    quote = char
                elif char == "(":
                    depth += 1
                elif char == ")":
                    depth -= 1
                    if depth == 0:
                        end = index + 1
                        break
                index += 1
        declarations.append(text[match.start() : end])
        selected_until = end
    return "\n".join(declarations)


def _gradle_project_dependency_roots(
    active_manifest_text: str, repository_roots: tuple[str, ...]
) -> set[str]:
    runtime_text = _gradle_runtime_dependencies(
        _without_manifest_comments(active_manifest_text), project_scope=True
    )
    roots = {
        match.group("path").strip(":").replace(":", "/")
        for match in GRADLE_PROJECT_DEPENDENCY_RE.finditer(runtime_text)
    }
    repository_root_set = set(repository_roots)
    for match in GRADLE_PROJECTS_ACCESSOR_RE.finditer(runtime_text):
        literal = match.group("path").lstrip(".").replace(".", "/")
        kebab = "/".join(
            re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "-", segment).casefold()
            for segment in match.group("path").lstrip(".").split(".")
        )
        matches = {literal, kebab} & repository_root_set
        if len(matches) == 1:
            roots.update(matches)
    return {root for root in roots if root}


def _gradle_inherited_project_blocks(text: str) -> list[tuple[str, int, int]]:
    masked = source_code_only(text)
    blocks = []
    for match in re.finditer(
        r"(?<![A-Za-z0-9_.])(allprojects|subprojects)\s*[{]", masked
    ):
        open_brace = masked.find("{", match.start(), match.end())
        depth = 0
        end = -1
        for index in range(open_brace, len(masked)):
            depth += (masked[index] == "{") - (masked[index] == "}")
            if depth == 0:
                end = index
                break
        if end < 0:
            continue
        blocks.append((match.group(1), match.start(), end + 1))
    return blocks


def _gradle_inherited_project_dependency_roots(
    text: str, repository_roots: tuple[str, ...]
) -> tuple[set[str], set[str]]:
    inherited = {"allprojects": set(), "subprojects": set()}
    for kind, start, end in _gradle_inherited_project_blocks(text):
        open_brace = text.find("{", start, end)
        inherited[kind].update(
            _gradle_project_dependency_roots(
                text[open_brace + 1 : end - 1], repository_roots
            )
        )
    return inherited["allprojects"], inherited["subprojects"]


def _without_gradle_inherited_blocks(text: str) -> str:
    masked = list(text)
    for _, start, end in _gradle_inherited_project_blocks(text):
        for index in range(start, end):
            if masked[index] not in "\r\n":
                masked[index] = " "
    return "".join(masked)


def _effective_manifest_texts(
    module_roots: tuple[str, ...],
    manifests: list[str],
    manifest_texts: dict[str, str],
    manifest_aliases: dict[str, tuple[dict[str, str], dict[str, str]]],
) -> list[str]:
    manifests_by_root: dict[str, list[str]] = {}
    for path in manifests:
        manifests_by_root.setdefault(_manifest_root(path), []).append(path)
    effective: list[str] = []
    seen: set[str] = set()

    def add(path: str, text: str) -> None:
        active = _active_manifest_text(
            path, text, *manifest_aliases.get(path, ({}, {}))
        )
        if active and active not in seen:
            seen.add(active)
            effective.append(active)

    for module_root in module_roots:
        for path in manifests_by_root.get(module_root, []):
            text = manifest_texts.get(path, "")
            add(
                path,
                _without_gradle_inherited_blocks(text)
                if PurePosixPath(path).name.startswith("build.gradle")
                else text,
            )
        for owner_root, owner_manifests in manifests_by_root.items():
            same_module = owner_root == module_root
            descendant = not owner_root or module_root.startswith(f"{owner_root}/")
            if not same_module and not descendant:
                continue
            for path in owner_manifests:
                if not PurePosixPath(path).name.startswith("build.gradle"):
                    continue
                text = manifest_texts.get(path, "")
                for kind, start, end in _gradle_inherited_project_blocks(text):
                    if kind == "allprojects" or not same_module:
                        add(path, text[start:end])
    return effective


def _active_manifest_text(
    path: str,
    text: str,
    plugin_aliases: dict[str, str] | None = None,
    library_aliases: dict[str, str] | None = None,
) -> str:
    cleaned = _without_manifest_comments(text)
    if PurePosixPath(path).name == "pom.xml":
        active = MAVEN_DEPENDENCY_MANAGEMENT_RE.sub("", cleaned)
        active = MAVEN_PLUGIN_MANAGEMENT_RE.sub("", active)
        active = MAVEN_TEST_DEPENDENCY_RE.sub("", active)
        blocks = []
        for pattern in (
            MAVEN_PARENT_BLOCK_RE,
            MAVEN_DEPENDENCY_BLOCK_RE,
            MAVEN_PLUGIN_BLOCK_RE,
        ):
            blocks.extend(match.group(0) for match in pattern.finditer(active))
        return "\n".join(blocks)
    cleaned = _expand_gradle_catalog_aliases(
        cleaned,
        plugin_aliases or {},
        library_aliases or {},
    )
    active = _without_inactive_gradle_plugins(cleaned)
    plugins = "\n".join(
        match.group(0) for match in GRADLE_BOOT_PLUGIN_RE.finditer(active)
    )
    return f"{plugins}\n{_gradle_runtime_dependencies(active)}"


def _is_spring_manifest(
    path: str,
    text: str,
    plugin_aliases: dict[str, str] | None = None,
    library_aliases: dict[str, str] | None = None,
) -> bool:
    active = _active_manifest_text(
        path,
        text,
        plugin_aliases,
        library_aliases,
    )
    if PurePosixPath(path).name == "pom.xml":
        return bool(MAVEN_SPRING_RE.search(active))
    return bool(
        GRADLE_BOOT_PLUGIN_RE.search(active)
        or GRADLE_BOOT_STARTER_RE.search(active)
    )


def _is_test_path(path: str) -> bool:
    parts = tuple(part.casefold() for part in PurePosixPath(path).parts)
    if parts and parts[0] in {"test", "tests", "e2e", "evals"}:
        return True
    return any(
        parts[index : index + 2]
        in {
            ("src", "test"),
            ("src", "testfixtures"),
            ("src", "integrationtest"),
            ("src", "functionaltest"),
            ("src", "e2e"),
        }
        for index in range(len(parts) - 1)
    )


def _source_root(path: str) -> str | None:
    parts = PurePosixPath(path).parts
    lowered = tuple(part.casefold() for part in parts)
    for index in range(len(parts) - 1):
        if lowered[index] == "src" and lowered[index + 1] in {
            "main",
            "test",
            "testfixtures",
            "integrationtest",
            "functionaltest",
        }:
            return "/".join(parts[:index])
    return None


def _repository_module_roots(
    paths: list[str], manifests: list[str]
) -> tuple[str, ...]:
    roots = {
        "" if str(PurePosixPath(path).parent) == "." else str(PurePosixPath(path).parent)
        for path in manifests
    }
    roots.update(
        root for path in paths if (root := _source_root(path)) is not None
    )
    roots.add("")
    return tuple(sorted(roots, key=lambda root: (len(PurePosixPath(root).parts), root)))


def _module_roots(manifests: list[str], entrypoints: list[str]) -> tuple[str, ...]:
    manifest_roots = {
        "" if str(PurePosixPath(path).parent) == "." else str(PurePosixPath(path).parent)
        for path in manifests
    }
    entrypoint_roots = {
        root for path in entrypoints if (root := _source_root(path)) is not None
    }
    roots = set(entrypoint_roots)
    roots.update(root for root in manifest_roots if root or not entrypoint_roots)
    return tuple(sorted(roots, key=lambda root: (len(PurePosixPath(root).parts), root)))


def _manifest_root(path: str) -> str:
    parent = str(PurePosixPath(path).parent)
    return "" if parent == "." else parent


def _reachable_gradle_module_roots(
    initial_roots: tuple[str, ...],
    manifests: list[str],
    manifest_texts: dict[str, str],
    repository_roots: tuple[str, ...],
) -> tuple[str, ...]:
    manifests_by_root: dict[str, list[str]] = {}
    for path in manifests:
        manifests_by_root.setdefault(_manifest_root(path), []).append(path)
    inherited_by_root: dict[str, tuple[set[str], set[str]]] = {}
    for module_root, module_manifests in manifests_by_root.items():
        allprojects: set[str] = set()
        subprojects: set[str] = set()
        for manifest in module_manifests:
            if PurePosixPath(manifest).name.startswith("build.gradle"):
                all_dependencies, sub_dependencies = (
                    _gradle_inherited_project_dependency_roots(
                        manifest_texts.get(manifest, ""), repository_roots
                    )
                )
                allprojects.update(all_dependencies)
                subprojects.update(sub_dependencies)
        inherited_by_root[module_root] = allprojects, subprojects
    reachable = set(initial_roots)
    pending = list(initial_roots)
    repository_root_set = set(repository_roots)
    while pending:
        module_root = pending.pop()
        dependencies: set[str] = set()
        for manifest in manifests_by_root.get(module_root, []):
            if PurePosixPath(manifest).name.startswith("build.gradle"):
                dependencies.update(
                    _gradle_project_dependency_roots(
                        _without_gradle_inherited_blocks(
                            manifest_texts.get(manifest, "")
                        ),
                        repository_roots,
                    )
                )
        for owner_root, (allprojects, subprojects) in inherited_by_root.items():
            if owner_root == module_root:
                dependencies.update(allprojects)
            elif not owner_root or module_root.startswith(f"{owner_root}/"):
                dependencies.update(allprojects)
                dependencies.update(subprojects)
        for dependency in sorted(dependencies):
            if dependency not in repository_root_set or dependency in reachable:
                continue
            reachable.add(dependency)
            pending.append(dependency)
    return tuple(
        sorted(reachable, key=lambda root: (len(PurePosixPath(root).parts), root))
    )


def module_owner(path: str, repository_roots: tuple[str, ...]) -> str:
    matches = [
        root
        for root in repository_roots
        if not root or path == root or path.startswith(f"{root}/")
    ]
    return (
        max(matches, key=lambda root: len(PurePosixPath(root).parts))
        if matches
        else ""
    )


def _in_module_scope(
    path: str,
    module_roots: tuple[str, ...],
    repository_roots: tuple[str, ...],
) -> bool:
    return module_owner(path, repository_roots) in module_roots


def _resource_scope(path: str, module_roots: tuple[str, ...]) -> str | None:
    pure = PurePosixPath(path)
    parts = tuple(part.casefold() for part in pure.parts)
    for index in range(len(parts) - 2):
        root = parts[index : index + 3]
        if root == ("src", "main", "resources"):
            return "runtime"
        if root == ("src", "test", "resources"):
            return "test"
    for module_root in module_roots:
        if module_root:
            if path == module_root or not path.startswith(f"{module_root}/"):
                continue
            relative = PurePosixPath(path[len(module_root) + 1 :])
        else:
            relative = pure
        relative_parts = tuple(part.casefold() for part in relative.parts)
        if len(relative_parts) == 1 or (
            relative_parts and relative_parts[0] == "config"
        ):
            return "runtime"
    return None


def _spring_configuration_paths(
    paths: list[str], module_roots: tuple[str, ...], *, test_scope: bool
) -> list[str]:
    result = []
    for path in paths:
        pure = PurePosixPath(path)
        lowered = path.casefold()
        parts = {part.casefold() for part in pure.parts[:-1]}
        scope = _resource_scope(path, module_roots)
        if (
            not is_context_relevant_path(path)
            or SENSITIVE_PATH_RE.search(lowered)
            or parts & GENERATED_RESOURCE_SEGMENTS
            or parts & NON_RUNTIME_RESOURCE_SEGMENTS
            or scope != ("test" if test_scope else "runtime")
        ):
            continue
        if SPRING_CONFIG_RE.fullmatch(pure.name) or pure.name.casefold() == "logback-spring.xml":
            result.append(path)
            continue
        if "/meta-inf/spring/" in f"/{lowered}":
            result.append(path)
    return sorted(result)


def _languages(paths: list[str]) -> list[str]:
    production_paths = [path for path in paths if _is_production_source_path(path)]
    languages = []
    if any(path.endswith(".java") for path in production_paths):
        languages.append("java")
    if any(path.endswith(".kt") for path in production_paths):
        languages.append("kotlin")
    return languages


def _is_production_source_path(path: str) -> bool:
    if _is_test_path(path) or not is_context_relevant_path(path):
        return False
    pure = PurePosixPath(path)
    parts = tuple(part.casefold() for part in pure.parts)
    if set(parts[:-1]) & {"build", "generated", "generated-sources", "out", "target"}:
        return False
    main_source_indexes = [
        index
        for index in range(len(parts) - 2)
        if parts[index : index + 3]
        in {("src", "main", "java"), ("src", "main", "kotlin")}
    ]
    has_main_source_root = bool(main_source_indexes) and not any(
        set(parts[:index]) & NON_PRODUCTION_SOURCE_SEGMENTS
        for index in main_source_indexes
    )
    return has_main_source_root and pure.suffix.casefold() in {".java", ".kt"}


def _source_capabilities(root, commit: str, paths: list[str]) -> set[str]:
    production_paths = {
        path for path in paths if _is_production_source_path(path)
    }
    if not production_paths:
        return set()
    markers = tuple(
        sorted(
            {
                marker
                for capability_markers in SOURCE_CAPABILITY_MARKERS.values()
                for marker in capability_markers
            }
        )
    )
    candidates = _git_grep_source_paths(
        root,
        commit,
        markers,
        sorted(production_paths),
    )
    capabilities = set()
    scoped_candidates = [path for path in candidates if path in production_paths]
    for path, source in git_show_many(root, commit, scoped_candidates).items():
        text = source_code_only(source)
        for capability, capability_markers in SOURCE_CAPABILITY_MARKERS.items():
            if any(marker in text for marker in capability_markers):
                capabilities.add(capability)
    return capabilities


def _capabilities(root, commit: str, paths: list[str], manifest_text: str) -> list[str]:
    lowered_manifest = manifest_text.casefold()
    capabilities = {
        capability
        for capability, markers in CAPABILITY_MARKERS.items()
        if any(marker in lowered_manifest for marker in markers)
    }
    capabilities.update(_source_capabilities(root, commit, paths))
    if "reactive-web" in capabilities:
        capabilities.discard("web")
    return sorted(capabilities)


def _inspection_targets(capabilities: list[str]) -> list[str]:
    targets = list(BASE_INSPECTION_TARGETS)
    for capability in capabilities:
        target = CAPABILITY_INSPECTION_TARGETS.get(capability)
        if target and target not in targets:
            targets.append(target)
    return targets


def _bounded_paths(paths: list[str]) -> list[str]:
    return paths[:MAX_REPORTED_PATHS]


def _is_profile_manifest_path(path: str) -> bool:
    directories = {
        part.casefold() for part in PurePosixPath(path).parts[:-1]
    }
    return bool(
        PurePosixPath(path).name in SPRING_MANIFEST_NAMES
        and is_context_relevant_path(path)
        and not SENSITIVE_PATH_RE.search(path.casefold())
        and not directories & NON_PRODUCTION_SOURCE_SEGMENTS
    )


def detect_project_profile_scope(
    root,
    commit: str,
) -> tuple[
    dict | None,
    list[str],
    tuple[str, ...],
    list[str],
    dict[str, frozenset[str]],
]:
    paths = committed_tree_paths(root, commit)
    manifests = [path for path in paths if _is_profile_manifest_path(path)]
    # ponytail: only conventional committed libs.versions.toml catalogs are resolved;
    # revisit when settings-defined custom catalogs must participate in Spring detection.
    catalog_paths = [
        path for path in paths if _catalog_root(path) is not None
    ]
    catalog_cache: dict[str, tuple[dict[str, str], dict[str, str]]] = {}
    spring_manifests = []
    manifest_texts: dict[str, str] = {}
    manifest_aliases: dict[str, tuple[dict[str, str], dict[str, str]]] = {}
    for path in manifests:
        text = _git_text(root, commit, path)
        manifest_texts[path] = text
        catalog_path = (
            _nearest_version_catalog(path, catalog_paths)
            if PurePosixPath(path).name != "pom.xml"
            else None
        )
        aliases = ({}, {})
        if catalog_path is not None:
            aliases = catalog_cache.setdefault(
                catalog_path,
                _parse_version_catalog(
                    _git_text(root, commit, catalog_path)
                ),
            )
        manifest_aliases[path] = aliases
        direct_text = (
            _without_gradle_inherited_blocks(text)
            if PurePosixPath(path).name.startswith("build.gradle")
            else text
        )
        if _is_spring_manifest(path, direct_text, *aliases):
            spring_manifests.append(path)

    production_paths = [path for path in paths if _is_production_source_path(path)]
    entrypoints = _spring_entrypoints(root, commit, production_paths)
    if not spring_manifests and not entrypoints:
        return None, [], (), [], {}

    repository_roots = _repository_module_roots(paths, manifests)
    module_roots = _reachable_gradle_module_roots(
        _module_roots(spring_manifests, entrypoints),
        manifests,
        manifest_texts,
        repository_roots,
    )
    scoped_manifests = [
        path for path in manifests if _manifest_root(path) in module_roots
    ]
    scoped_paths = [
        path
        for path in paths
        if _in_module_scope(path, module_roots, repository_roots)
    ]
    capabilities = _capabilities(
        root,
        commit,
        scoped_paths,
        "\n".join(
            _effective_manifest_texts(
                module_roots,
                manifests,
                manifest_texts,
                manifest_aliases,
            )
        ),
    )
    module_capabilities = {
        module_root: frozenset(
            _capabilities(
                root,
                commit,
                [
                    path
                    for path in scoped_paths
                    if module_owner(path, repository_roots) == module_root
                ],
                "\n".join(
                    _effective_manifest_texts(
                        (module_root,),
                        manifests,
                        manifest_texts,
                        manifest_aliases,
                    )
                ),
            )
        )
        for module_root in module_roots
    }
    configuration_files = _spring_configuration_paths(
        scoped_paths, module_roots, test_scope=False
    )
    test_configuration_files = _spring_configuration_paths(
        scoped_paths, module_roots, test_scope=True
    )
    # ponytail: the profile inventories configuration paths but never parses values or imports;
    # revisit only when a key-only parser can prove secret values never leave the process.
    profile = {
        "profile_version": PROFILE_VERSION,
        "id": "spring",
        "framework": "spring-boot",
        "languages": _languages(scoped_paths),
        "module_roots": _bounded_paths([root or "." for root in module_roots]),
        "module_root_count": len(module_roots),
        "module_roots_truncated": len(module_roots) > MAX_REPORTED_PATHS,
        "manifests": _bounded_paths(scoped_manifests),
        "manifest_count": len(scoped_manifests),
        "manifests_truncated": len(scoped_manifests) > MAX_REPORTED_PATHS,
        "entrypoints": _bounded_paths(entrypoints),
        "entrypoint_count": len(entrypoints),
        "entrypoints_truncated": len(entrypoints) > MAX_REPORTED_PATHS,
        "configuration_files": _bounded_paths(configuration_files),
        "configuration_file_count": len(configuration_files),
        "configuration_files_truncated": len(configuration_files) > MAX_REPORTED_PATHS,
        "test_configuration_files": _bounded_paths(test_configuration_files),
        "test_configuration_file_count": len(test_configuration_files),
        "test_configuration_files_truncated": len(test_configuration_files) > MAX_REPORTED_PATHS,
        "capabilities": capabilities,
        "inspection_targets": _inspection_targets(capabilities),
    }
    return profile, scoped_paths, module_roots, entrypoints, module_capabilities


def detect_project_profile(root, commit: str) -> dict | None:
    profile, _, _, _, _ = detect_project_profile_scope(root, commit)
    return profile
