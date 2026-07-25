from __future__ import annotations

import io
import os
import re
import subprocess
import tarfile
from pathlib import PurePosixPath

from project_context_coverage import is_context_relevant_path
from project_context_safety import run_git_bytes


PROFILE_VERSION = 1
MAX_REPORTED_PATHS = 32
MAX_ARCHIVE_PATHS = 256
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


def _tree_paths(root, commit: str) -> list[str]:
    output = run_git_bytes(
        root,
        ["ls-tree", "-r", "-z", "--name-only", "--full-tree", commit],
    )
    return sorted(os.fsdecode(path) for path in output.split(b"\0") if path)


def _git_text(root, commit: str, path: str) -> str:
    return run_git_bytes(root, ["show", f"{commit}:{path}"]).decode(
        "utf-8", errors="replace"
    )


def _git_texts(root, commit: str, paths: list[str]) -> dict[str, str]:
    texts = {}
    for offset in range(0, len(paths), MAX_ARCHIVE_PATHS):
        chunk = paths[offset : offset + MAX_ARCHIVE_PATHS]
        result = subprocess.run(
            ["git", "--no-pager", "archive", "--format=tar", commit, "--", *chunk],
            cwd=root,
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env={**os.environ, "GIT_LITERAL_PATHSPECS": "1"},
        )
        if result.returncode != 0:
            message = result.stderr.decode(errors="replace").strip() or "unknown git error"
            raise ValueError(f"git archive failed: {message}")
        with tarfile.open(fileobj=io.BytesIO(result.stdout), mode="r:") as archive:
            for member in archive.getmembers():
                if not member.isfile():
                    continue
                source = archive.extractfile(member)
                if source is not None:
                    texts[member.name] = source.read().decode("utf-8", errors="replace")
    return texts


def _git_grep_source_paths(
    root,
    commit: str,
    markers: tuple[str, ...],
    paths: list[str],
) -> list[str]:
    matches = set()
    for offset in range(0, len(paths), MAX_ARCHIVE_PATHS):
        chunk = paths[offset : offset + MAX_ARCHIVE_PATHS]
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
        ("@SpringBootApplication",),
        paths,
    )
    return [
        path
        for path in candidates
        if _is_production_source_path(path)
        and SPRING_APPLICATION_RE.search(
            _source_code_only(_git_text(root, commit, path))
        )
    ]


def _without_manifest_comments(text: str) -> str:
    return MANIFEST_COMMENT_RE.sub("", text)


def _source_code_only(text: str) -> str:
    result = []
    state = "code"
    index = 0
    block_depth = 0

    def mask(value: str) -> str:
        return "".join(char if char in "\r\n" else " " for char in value)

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
    # ponytail: this masks Java/Kotlin comments and literal forms, not full language grammar;
    # revisit if a new contextual literal can place annotations in non-code text.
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


def _gradle_runtime_dependencies(text: str) -> str:
    dependency_suffixes = (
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
    declarations = []
    selected_until = -1
    for match in re.finditer(r"\b[A-Za-z_][A-Za-z0-9_]*\b", text):
        if match.start() < selected_until:
            continue
        configuration = match.group(0).casefold()
        if "test" in configuration or not configuration.endswith(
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


def _active_manifest_text(path: str, text: str) -> str:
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
    active = _without_inactive_gradle_plugins(cleaned)
    plugins = "\n".join(
        match.group(0) for match in GRADLE_BOOT_PLUGIN_RE.finditer(active)
    )
    return f"{plugins}\n{_gradle_runtime_dependencies(active)}"


def _is_spring_manifest(path: str, text: str) -> bool:
    active = _active_manifest_text(path, text)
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


def _module_owner(path: str, repository_roots: tuple[str, ...]) -> str:
    matches = [
        root
        for root in repository_roots
        if not root or path == root or path.startswith(f"{root}/")
    ]
    return max(matches, key=lambda root: len(PurePosixPath(root).parts))


def _in_module_scope(
    path: str,
    module_roots: tuple[str, ...],
    repository_roots: tuple[str, ...],
) -> bool:
    return _module_owner(path, repository_roots) in module_roots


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
    for path, source in _git_texts(root, commit, scoped_candidates).items():
        text = _source_code_only(source)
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


def detect_project_profile(root, commit: str) -> dict | None:
    paths = _tree_paths(root, commit)
    manifests = [path for path in paths if _is_profile_manifest_path(path)]
    spring_manifests = []
    manifest_texts = []
    for path in manifests:
        text = _git_text(root, commit, path)
        if _is_spring_manifest(path, text):
            spring_manifests.append(path)
            manifest_texts.append(_active_manifest_text(path, text))

    production_paths = [path for path in paths if _is_production_source_path(path)]
    entrypoints = _spring_entrypoints(root, commit, production_paths)
    if not spring_manifests and not entrypoints:
        return None

    module_roots = _module_roots(spring_manifests, entrypoints)
    repository_roots = _repository_module_roots(paths, manifests)
    scoped_paths = [
        path
        for path in paths
        if _in_module_scope(path, module_roots, repository_roots)
    ]
    capabilities = _capabilities(
        root,
        commit,
        scoped_paths,
        "\n".join(manifest_texts),
    )
    configuration_files = _spring_configuration_paths(
        scoped_paths, module_roots, test_scope=False
    )
    test_configuration_files = _spring_configuration_paths(
        scoped_paths, module_roots, test_scope=True
    )
    # ponytail: v1 inventories configuration paths but never parses values or imports;
    # revisit only when a key-only parser can prove secret values never leave the process.
    return {
        "profile_version": PROFILE_VERSION,
        "id": "spring",
        "framework": "spring-boot",
        "languages": _languages(scoped_paths),
        "module_roots": _bounded_paths([root or "." for root in module_roots]),
        "module_root_count": len(module_roots),
        "module_roots_truncated": len(module_roots) > MAX_REPORTED_PATHS,
        "manifests": _bounded_paths(spring_manifests),
        "manifest_count": len(spring_manifests),
        "manifests_truncated": len(spring_manifests) > MAX_REPORTED_PATHS,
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
