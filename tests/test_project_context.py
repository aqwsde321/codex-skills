import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_ROOT = REPOSITORY_ROOT / "skills" / "project-context" / "scripts"


def load_script(name):
    spec = importlib.util.spec_from_file_location(name, SCRIPT_ROOT / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


project_context_agents = load_script("project_context_agents")
project_context_coverage = load_script("project_context_coverage")
project_context_domain = load_script("project_context_domain")
project_context_history = load_script("project_context_history")
project_context_index = load_script("project_context_index")
project_context_profile = load_script("project_context_profile")
project_context_update = load_script("project_context_update")
validate_project_context = load_script("validate_project_context")


class ProjectContextTest(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary_directory.name) / "repo"
        self.root.mkdir()
        self.root = self.root.resolve()
        self.git("init")
        self.git("config", "user.name", "Codex")
        self.git("config", "user.email", "codex@example.invalid")
        (self.root / "README.md").write_text("# Fixture\n", encoding="utf-8")
        (self.root / "app.py").write_text("print('hello')\n", encoding="utf-8")
        self.git("add", "README.md", "app.py")
        self.git("commit", "-m", "init fixture")

    def tearDown(self):
        self.temporary_directory.cleanup()

    def git(self, *args):
        completed = subprocess.run(
            ["git", *args],
            cwd=self.root,
            check=True,
            capture_output=True,
            text=True,
        )
        return completed.stdout.strip()

    def run_script(self, script, *args, cwd=None):
        return subprocess.run(
            [sys.executable, str(SCRIPT_ROOT / script), *map(str, args)],
            cwd=cwd or self.root,
            check=False,
            capture_output=True,
            text=True,
        )

    def commit_files(self, files, message):
        for rel_path, content in files.items():
            path = self.root / rel_path
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
        self.git("add", *files)
        self.git("commit", "-m", message)
        return self.git("rev-parse", "HEAD")

    def write_context(self):
        source_commit = self.git("rev-parse", "HEAD")
        context = self.root / "docs" / "project-context.md"
        context.parent.mkdir(parents=True, exist_ok=True)
        context.write_text(
            f"""---
generated_by: project-context
source_commit: {source_commit}
updated_at: 2026-07-20T00:00:00.000Z
mode: single-page
---

# Project Context

## 목적

Fixture 작업 기준을 기록한다.

## 프로젝트 요약

작은 Python 프로젝트다.

## 기술 스택과 실행 명령

Python으로 실행한다.

## 핵심 모듈·디렉터리

`app.py`가 진입점이다.

## 주요 흐름

프로그램이 인사 문구를 출력한다.

## 작업 전 확인 지점

출력 계약을 유지한다.

## 검증 방법

`python3 app.py`를 실행한다.

## 미확정 사항

없음.

## 근거

- [README](../README.md)
- [Entrypoint](../app.py)

## 갱신 기록

- 초기 문서 생성.
""",
            encoding="utf-8",
        )
        project_context_agents.ensure_file(self.root / "AGENTS.md", create_if_missing=True)
        return context

    def write_multi_context(self):
        source_commit = self.git("rev-parse", "HEAD")
        context = self.root / "docs" / "project-context.md"
        context_dir = self.root / "docs" / "project-context"
        context_dir.mkdir(parents=True, exist_ok=True)
        context.write_text(
            f"""---
generated_by: project-context
source_commit: {source_commit}
updated_at: 2026-07-20T00:00:00.000Z
mode: multi-page
---

# Project Context

## 프로젝트 요약

작은 Python 프로젝트다.

## 작업 전 확인 지점

출력 계약을 유지한다.

<!-- project-context:index:start -->
<!-- project-context:index:end -->

## 근거

- [README](../README.md)
""",
            encoding="utf-8",
        )
        supporting_body = "이 문서는 관련 구조와 변경 기준을 source 근거로 설명한다. " * 20
        for area, title, description, read_when in (
            ("architecture", "Architecture", "모듈 경계와 진입점", "모듈 소유권이나 시작 흐름 변경"),
            ("workflows", "Workflows", "주요 실행 흐름과 검증 지점", "실행 흐름 변경 또는 동작 검증"),
        ):
            area_dir = context_dir / area
            area_dir.mkdir()
            (area_dir / "index.md").write_text(
                f"""---
title: {title}
description: {description}
read_when: {read_when}
generated_by: project-context-index
---

# {title}

<!-- project-context:index:start -->
<!-- project-context:index:end -->
""",
                encoding="utf-8",
            )
        (context_dir / "architecture" / "overview.md").write_text(
            f"""---
type: architecture
title: Architecture Overview
description: 모듈 구조와 진입점 상세
read_when: 모듈 구조의 구현 근거 확인
---

# Architecture Overview

[Project context](../../project-context.md)

{supporting_body}

## 근거

- [Entrypoint](../../../app.py)
""",
            encoding="utf-8",
        )
        (context_dir / "workflows" / "overview.md").write_text(
            f"""---
type: workflow
title: Workflow Overview
description: 주요 실행 흐름 상세
read_when: 실행 흐름의 구현 근거 확인
---

# Workflow Overview

[Project context](../../project-context.md)

{supporting_body}

## 근거

- [Entrypoint](../../../app.py)
""",
            encoding="utf-8",
        )
        project_context_agents.ensure_file(self.root / "AGENTS.md", create_if_missing=True)
        return context

    def write_legacy_multi_context(self):
        source_commit = self.git("rev-parse", "HEAD")
        context = self.root / "docs" / "project-context.md"
        context_dir = self.root / "docs" / "project-context"
        context_dir.mkdir(parents=True, exist_ok=True)
        context.write_text(
            f"""---
generated_by: project-context
source_commit: {source_commit}
updated_at: 2026-07-20T00:00:00.000Z
mode: multi-page
custom_home: preserve-me
---

# Project Context

## 프로젝트 요약

작은 Python 프로젝트다.

## 작업 전 확인 지점

출력 계약을 유지한다.

<!-- project-context:index:start -->
<!-- project-context:index:end -->

## 근거

- [README](../README.md)
""",
            encoding="utf-8",
        )
        supporting_body = "기존 문서 내용과 알 수 없는 frontmatter를 보존해야 한다. " * 20
        (context_dir / "architecture.md").write_text(
            f"""---
title: Architecture
description: 모듈 경계와 진입점
read_when: 모듈 소유권이나 시작 흐름 변경
custom_field: preserve-me
---

# Architecture

[Project context](../project-context.md)

{supporting_body}

## 근거

- [Entrypoint](../../app.py)
""",
            encoding="utf-8",
        )
        (context_dir / "workflows.md").write_text(
            f"""---
title: Workflows
description: 주요 실행 흐름과 검증 지점
read_when: 실행 흐름 변경 또는 동작 검증
---

# Workflows

[Architecture](architecture.md)은 실행 흐름의 모듈 경계를 설명한다.

{supporting_body}

## 근거

- [Entrypoint](../../app.py)
""",
            encoding="utf-8",
        )
        project_context_agents.ensure_file(self.root / "AGENTS.md", create_if_missing=True)
        return context

    def coverage_resolutions(self, commit=None, *, ignore_previous=False):
        docs = project_context_update.discover_docs(
            self.root, project_context_update.DEFAULT_DOC
        )
        pages = project_context_update.wiki_inventory(
            docs, project_context_update.DEFAULT_DOC
        )["pages"]
        candidates = project_context_coverage.coverage_candidates_at_commit(
            self.root, commit or self.git("rev-parse", "HEAD")
        )
        metadata_path = self.root / project_context_update.DEFAULT_METADATA
        previous_metadata = (
            json.loads(metadata_path.read_text(encoding="utf-8"))
            if metadata_path.is_file() and not ignore_previous
            else None
        )
        return (
            project_context_update.coverage_resolutions_for_plan(
                self.root,
                candidates,
                list(pages),
                previous_metadata,
            )
        )

    def record(self, run_mode="init"):
        local_context_resolutions = []
        metadata_path = self.root / project_context_update.DEFAULT_METADATA
        if not metadata_path.is_file():
            docs = project_context_update.discover_docs(
                self.root, project_context_update.DEFAULT_DOC
            )
            inventory = project_context_update.wiki_inventory(
                docs, project_context_update.DEFAULT_DOC
            )
            pages = list(inventory["pages"])
            indexes = list(inventory["indexes"])
            doc_hashes = project_context_update.page_content_hashes(
                self.root, pages
            )
            index_hashes = project_context_update.page_content_hashes(
                self.root, indexes
            )
            local_context_resolutions = [
                {
                    "path": path,
                    "resolution": "reviewed",
                    "reason": "the test fixture intentionally created this context page",
                }
                for path in project_context_update.local_context_drift_paths(
                    self.root,
                    docs,
                    pages,
                    indexes,
                    doc_hashes,
                    index_hashes,
                    None,
                    project_context_update.DEFAULT_DOC,
                )
            ]
        return project_context_update.record_metadata(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
            run_mode,
            False,
            None,
            coverage_resolutions=self.coverage_resolutions(),
            local_context_resolutions=local_context_resolutions,
        )

    def record_and_commit_context(self, message):
        self.record()
        self.git("add", "AGENTS.md", "docs")
        self.git("commit", "-m", message)

    def snapshot_docs_tree(self):
        docs = self.root / "docs"
        return {
            path.relative_to(self.root).as_posix(): (
                "directory" if path.is_dir() else path.read_bytes()
            )
            for path in sorted(docs.rglob("*"))
        }

    def review_local_context_plan(self, plan_path):
        markdown = plan_path.read_text(encoding="utf-8")
        entries = project_context_update.parse_local_context_resolutions(markdown)
        reviewed = [
            {
                "path": entry["path"],
                "resolution": "reviewed",
                "reason": "this managed local context edit is intentional",
            }
            for entry in entries
        ]
        start = markdown.index(project_context_update.LOCAL_CONTEXT_START_MARKER)
        end = (
            markdown.index(project_context_update.LOCAL_CONTEXT_END_MARKER)
            + len(project_context_update.LOCAL_CONTEXT_END_MARKER)
        )
        block = "\n".join(
            [
                project_context_update.LOCAL_CONTEXT_START_MARKER,
                "```json",
                *project_context_update.safe_json_dumps(reviewed).splitlines(),
                "```",
                project_context_update.LOCAL_CONTEXT_END_MARKER,
            ]
        )
        plan_path.write_text(
            markdown[:start] + block + markdown[end:],
            encoding="utf-8",
        )

    def write_reviewed_local_context_plan(self):
        plan_path = project_context_update.write_temp_plan(
            self.root,
            project_context_update.DEFAULT_TEMP_PLAN,
            project_context_update.build_plan(
                self.root,
                project_context_update.DEFAULT_DOC,
                project_context_update.DEFAULT_METADATA,
            ),
        )
        self.review_local_context_plan(plan_path)
        return plan_path

    def ignore_coverage_in_plan(self, plan_path, candidate_id):
        markdown = plan_path.read_text(encoding="utf-8")
        entries = project_context_update.parse_coverage_resolutions(markdown)
        for entry in entries:
            if entry["id"] == candidate_id:
                entry["resolution"] = "ignored"
                entry["reason"] = "operational helper is outside durable context scope"
        start = markdown.index(project_context_update.COVERAGE_START_MARKER)
        end = (
            markdown.index(project_context_update.COVERAGE_END_MARKER)
            + len(project_context_update.COVERAGE_END_MARKER)
        )
        block = "\n".join(
            project_context_update.render_coverage_resolution_block(entries)
        )
        plan_path.write_text(
            markdown[:start] + block + markdown[end:],
            encoding="utf-8",
        )

    def replace_domain_resolutions(self, plan_path, transform):
        markdown = plan_path.read_text(encoding="utf-8")
        entries = project_context_update.parse_domain_resolutions(markdown)
        transform(entries)
        start = markdown.index(project_context_update.DOMAIN_START_MARKER)
        end = (
            markdown.index(project_context_update.DOMAIN_END_MARKER)
            + len(project_context_update.DOMAIN_END_MARKER)
        )
        block = "\n".join(
            project_context_update.render_domain_resolution_block(entries)
        )
        plan_path.write_text(
            markdown[:start] + block + markdown[end:],
            encoding="utf-8",
        )

    def prepare_committed_stale_architecture_index(self):
        context = self.write_multi_context()
        project_context_update.sync_context_index(
            self.root, project_context_update.DEFAULT_DOC
        )
        self.record_and_commit_context("docs: add multi-page context")
        architecture = (
            self.root
            / "docs"
            / "project-context"
            / "architecture"
            / "overview.md"
        )
        architecture.write_text(
            architecture.read_text(encoding="utf-8").replace(
                "description: 모듈 구조와 진입점 상세",
                "description: 모듈 경계와 애플리케이션 진입점 상세",
            ),
            encoding="utf-8",
        )
        self.git("add", "docs/project-context/architecture/overview.md")
        self.git("commit", "-m", "docs: make generated index stale")
        before_hash = project_context_update.docs_content_hash(
            self.root,
            project_context_update.discover_docs(
                self.root, project_context_update.DEFAULT_DOC
            ),
        )
        architecture_index = (
            self.root / "docs/project-context/architecture/index.md"
        )
        return context, architecture_index, before_hash

    def test_init_record_and_validate(self):
        self.write_context()

        metadata = self.record()
        code, messages, warnings = validate_project_context.validate(
            self.root, validate_project_context.DEFAULT_DOC
        )

        self.assertEqual(code, 0, (messages, warnings))
        self.assertEqual(metadata["generator"], "project-context")
        self.assertEqual(metadata["run_mode"], "init")
        self.assertEqual(metadata["source_commit"], metadata["reviewed_commit"])
        self.assertEqual(
            set(metadata),
            {
                "generator",
                "generator_version",
                "schema_version",
                "updated_at",
                "run_mode",
                "source_commit",
                "source_commit_short",
                "reviewed_commit",
                "primary_doc",
                "pages",
                "indexes",
                "doc_sources",
                "doc_hashes",
                "index_hashes",
                "history_hash",
                "unmapped_resolutions",
                "coverage_version",
                "coverage_resolutions",
                "domain_inventory_version",
                "domain_resolutions",
                "content_hash",
            },
        )
        self.assertEqual(
            metadata["doc_hashes"],
            project_context_update.page_content_hashes(
                self.root, metadata["pages"]
            ),
        )
        self.assertEqual(
            metadata["index_hashes"],
            project_context_update.page_content_hashes(
                self.root, metadata["indexes"]
            ),
        )
        self.assertEqual(metadata["unmapped_resolutions"], [])
        self.assertEqual(metadata["domain_resolutions"], [])

    def test_validator_reports_home_concepts_and_indexes_separately(self):
        self.write_multi_context()
        project_context_update.sync_context_index(
            self.root, project_context_update.DEFAULT_DOC
        )
        self.record()

        code, messages, warnings = validate_project_context.validate(
            self.root, validate_project_context.DEFAULT_DOC
        )

        self.assertEqual(code, 0, warnings)
        self.assertEqual(
            messages,
            [
                "project context valid:\n"
                "home: 1\n"
                "concepts: 2\n"
                "area indexes: 2\n"
                "documents: 5"
            ],
        )

    def test_document_count_formatter_uses_completion_contract_fields(self):
        rendered = project_context_index.format_wiki_document_counts(
            {"home": 1, "concepts": 3, "indexes": 2, "documents": 6}
        )

        self.assertEqual(
            rendered,
            "home: 1\nconcepts: 3\narea indexes: 2\ndocuments: 6",
        )

    def test_writer_and_validator_share_version_contract(self):
        contract = load_script("project_context_contract")

        self.assertEqual(
            project_context_update.GENERATOR_VERSION,
            contract.GENERATOR_VERSION,
        )
        self.assertEqual(
            validate_project_context.GENERATOR_VERSION,
            contract.GENERATOR_VERSION,
        )
        self.assertEqual(
            project_context_update.SCHEMA_VERSION,
            contract.SCHEMA_VERSION,
        )
        self.assertEqual(
            validate_project_context.SCHEMA_VERSION,
            contract.SCHEMA_VERSION,
        )
        self.assertEqual(
            project_context_update.COVERAGE_VERSION,
            contract.COVERAGE_VERSION,
        )
        self.assertEqual(
            validate_project_context.COVERAGE_VERSION,
            contract.COVERAGE_VERSION,
        )
        self.assertEqual(
            project_context_update.DOMAIN_INVENTORY_VERSION,
            contract.DOMAIN_INVENTORY_VERSION,
        )
        self.assertEqual(
            validate_project_context.DOMAIN_INVENTORY_VERSION,
            contract.DOMAIN_INVENTORY_VERSION,
        )

    def test_spring_domain_inventory_groups_feature_and_layer_packages(self):
        entrypoint = "src/main/java/com/example/ExampleApplication.java"
        paths = [
            entrypoint,
            "src/main/java/com/example/platform/vendor/controller/VendorController.java",
            "src/main/java/com/example/bos/controller/vendor/VendorAdminController.java",
            "src/main/java/com/example/core/controller/VendorController.java",
            "src/main/java/com/example/core/service/VendorService.java",
            "src/main/java/com/example/core/repository/VendorRepository.java",
            "src/main/java/com/example/core/entity/Vendor.java",
            "src/main/java/com/example/bos/controller/inquiry/InquiryController.java",
            "src/main/java/com/example/core/service/billing/BillingService.java",
            "src/main/java/com/example/features/shipping/ShippingService.java",
            "src/main/java/com/example/core/service/category/CategoryService.java",
            "src/main/java/com/example/core/service/order/OrderService.java",
            "src/main/java/com/example/core/service/OrderClaimService.java",
            "src/main/java/com/example/core/service/external/sap/history/SapHistoryService.java",
            "src/main/java/com/example/security/jwt/JwtFilter.java",
            "src/main/java/com/example/controller/CustomerController.java",
            "src/main/java/com/example/service/CustomerRegistrationService.java",
            "src/main/java/com/example/repository/CustomerRepository.java",
            "src/main/java/com/example/entity/Customer.java",
            "src/main/java/com/example/service/CustomerReader.java",
            "src/main/java/com/example/entity/BaseEntity.java",
            "src/main/java/com/example/config/WebConfig.java",
            "src/test/java/com/example/vendor/VendorControllerTest.java",
        ]

        first = project_context_domain.build_spring_domain_candidates(
            paths, [entrypoint]
        )
        second = project_context_domain.build_spring_domain_candidates(
            list(reversed(paths)), [entrypoint]
        )

        self.assertEqual(first, second)
        self.assertEqual(
            [candidate["id"] for candidate in first],
            [
                "spring-domain:business:billing",
                "spring-domain:business:category",
                "spring-domain:business:customer",
                "spring-domain:business:inquiry",
                "spring-domain:business:order",
                "spring-domain:business:shipping",
                "spring-domain:business:vendor",
                "spring-domain:integration:sap",
                "spring-domain:security:jwt",
            ],
        )
        vendor = next(
            candidate
            for candidate in first
            if candidate["id"] == "spring-domain:business:vendor"
        )
        self.assertEqual(vendor["file_count"], 6)
        self.assertEqual(
            set(vendor["member_paths"]),
            {
                "src/main/java/com/example/platform/vendor/controller/VendorController.java",
                "src/main/java/com/example/bos/controller/vendor/VendorAdminController.java",
                "src/main/java/com/example/core/controller/VendorController.java",
                "src/main/java/com/example/core/service/VendorService.java",
                "src/main/java/com/example/core/repository/VendorRepository.java",
                "src/main/java/com/example/core/entity/Vendor.java",
            },
        )
        order = next(
            candidate
            for candidate in first
            if candidate["id"] == "spring-domain:business:order"
        )
        self.assertEqual(order["file_count"], 2)
        customer = next(
            candidate
            for candidate in first
            if candidate["id"] == "spring-domain:business:customer"
        )
        self.assertEqual(customer["file_count"], 5)

    def test_spring_domain_inventory_keeps_business_keys_after_technical_packages(self):
        entrypoint = "src/main/java/com/example/ExampleApplication.java"
        candidates = project_context_domain.build_spring_domain_candidates(
            [
                entrypoint,
                "src/main/java/com/example/api/v1/order/OrderController.java",
                "src/main/java/com/example/service/impl/order/OrderService.java",
                "src/main/java/com/example/api/v1/customer/CustomerController.java",
                "src/main/java/com/example/batch/invoice/InvoiceJob.java",
                "src/main/java/com/example/batch/payout/PayoutJob.java",
                "src/main/java/com/example/security/order/OrderAuthorizationService.java",
            ],
            [entrypoint],
        )

        self.assertEqual(
            [candidate["id"] for candidate in candidates],
            [
                "spring-domain:batch:invoice",
                "spring-domain:batch:payout",
                "spring-domain:business:customer",
                "spring-domain:business:order",
                "spring-domain:security:order",
            ],
        )
        order = next(
            candidate
            for candidate in candidates
            if candidate["id"] == "spring-domain:business:order"
        )
        self.assertEqual(order["file_count"], 2)

    def test_spring_domain_inventory_splits_sibling_and_type_boundaries(self):
        nested_entrypoint = "src/main/java/com/acme/app/AppApplication.java"
        sibling_candidates = project_context_domain.build_spring_domain_candidates(
            [
                nested_entrypoint,
                "src/main/java/com/acme/orders/OrderService.java",
                "src/main/java/com/acme/customers/CustomerService.java",
            ],
            [nested_entrypoint],
        )
        self.assertEqual(
            [candidate["id"] for candidate in sibling_candidates],
            [
                "spring-domain:business:customers",
                "spring-domain:business:orders",
            ],
        )

        entrypoint = "src/main/java/com/acme/AppApplication.java"
        paths_and_types = {
            entrypoint: ("AppApplication",),
            "src/main/java/com/acme/batch/InvoiceJobConfiguration.java": (
                "InvoiceJobConfiguration",
            ),
            "src/main/java/com/acme/batch/PayoutTasklet.java": ("PayoutTasklet",),
            "src/main/java/com/acme/batch/RefundBatchConfiguration.java": (
                "RefundBatchConfiguration",
            ),
            "src/main/java/com/acme/batch/SettlementStepConfiguration.java": (
                "SettlementStepConfiguration",
            ),
            "src/main/java/com/acme/batch/TaxJobConfig.java": ("TaxJobConfig",),
            "src/main/java/com/acme/batch/TransferBatchConfig.java": (
                "TransferBatchConfig",
            ),
            "src/main/java/com/acme/batch/InvoiceItemReader.java": (
                "InvoiceItemReader",
            ),
            "src/main/java/com/acme/batch/PayoutItemWriter.java": (
                "PayoutItemWriter",
            ),
            "src/main/java/com/acme/batch/RefundItemProcessor.java": (
                "RefundItemProcessor",
            ),
            "src/main/java/com/acme/security/JwtFilter.java": ("JwtFilter",),
            "src/main/java/com/acme/security/ApiKeyFilter.java": ("ApiKeyFilter",),
            "src/main/java/com/acme/security/JwtAuthenticationProvider.java": (
                "JwtAuthenticationProvider",
            ),
            "src/main/java/com/acme/security/RoleAuthorizationManager.java": (
                "RoleAuthorizationManager",
            ),
            "src/main/java/com/acme/security/SessionSecurityConfiguration.java": (
                "SessionSecurityConfiguration",
            ),
            "src/main/java/com/acme/security/TokenAuthenticationConverter.java": (
                "TokenAuthenticationConverter",
            ),
            "src/main/java/com/acme/security/SessionAuthenticationManager.java": (
                "SessionAuthenticationManager",
            ),
            "src/main/java/com/acme/security/WebSecurityConfigurer.java": (
                "WebSecurityConfigurer",
            ),
            "src/main/kotlin/com/acme/order/Adapters.kt": (
                "PaymentClient",
                "ShippingGateway",
            ),
            "src/main/java/com/acme/persistence/OrderEntity.java": ("OrderEntity",),
        }
        candidates = project_context_domain.build_spring_domain_candidates(
            list(paths_and_types),
            [entrypoint],
            declared_types=paths_and_types,
        )

        self.assertEqual(
            [candidate["id"] for candidate in candidates],
            [
                "spring-domain:batch:invoice",
                "spring-domain:batch:payout",
                "spring-domain:batch:refund",
                "spring-domain:batch:settlement",
                "spring-domain:batch:tax",
                "spring-domain:batch:transfer",
                "spring-domain:business:order",
                "spring-domain:integration:payment",
                "spring-domain:integration:shipping",
                "spring-domain:security:api-key",
                "spring-domain:security:jwt",
                "spring-domain:security:role",
                "spring-domain:security:session",
                "spring-domain:security:token",
                "spring-domain:security:web",
            ],
        )

    def test_spring_domain_inventory_splits_generic_boundary_types(self):
        entrypoint = "src/main/java/com/acme/AppApplication.java"
        paths_and_types = {
            entrypoint: ("AppApplication",),
            "src/main/java/com/acme/security/JwtTokenProvider.java": (
                "JwtTokenProvider",
            ),
            "src/main/java/com/acme/security/ApiKeyTokenProvider.java": (
                "ApiKeyTokenProvider",
            ),
            "src/main/java/com/acme/security/converter/JwtTokenConverter.java": (
                "JwtTokenConverter",
            ),
            "src/main/java/com/acme/security/converter/ApiKeyTokenConverter.java": (
                "ApiKeyTokenConverter",
            ),
            "src/main/java/com/acme/security/provider/JwtTokenProvider.java": (
                "JwtTokenProvider",
            ),
            "src/main/java/com/acme/security/provider/ApiKeyTokenProvider.java": (
                "ApiKeyTokenProvider",
            ),
            "src/main/java/com/acme/batch/InvoiceConfiguration.java": (
                "InvoiceConfiguration",
            ),
            "src/main/java/com/acme/batch/PayoutConfiguration.java": (
                "PayoutConfiguration",
            ),
            "src/main/java/com/acme/batch/tasklet/InvoiceTasklet.java": (
                "InvoiceTasklet",
            ),
            "src/main/java/com/acme/batch/tasklet/PayoutTasklet.java": (
                "PayoutTasklet",
            ),
        }

        candidates = project_context_domain.build_spring_domain_candidates(
            list(paths_and_types),
            [entrypoint],
            declared_types=paths_and_types,
        )

        self.assertEqual(
            [candidate["id"] for candidate in candidates],
            [
                "spring-domain:batch:invoice",
                "spring-domain:batch:payout",
                "spring-domain:security:api-key",
                "spring-domain:security:jwt",
            ],
        )

    def test_spring_domain_inventory_uses_module_scoped_batch_fallback(self):
        source_commit = self.commit_files(
            {
                "settings.gradle": "include 'fulfillment-batch', 'storefront'\n",
                "fulfillment-batch/build.gradle": (
                    "plugins { id 'org.springframework.boot' version '3.5.0' }\n"
                    "dependencies { implementation "
                    "'org.springframework.boot:spring-boot-starter-batch' }\n"
                ),
                "fulfillment-batch/src/main/java/com/acme/InvoiceConfiguration.java": (
                    "package com.acme;\nclass InvoiceConfiguration {}\n"
                ),
                "fulfillment-batch/src/main/java/com/acme/PayoutConfiguration.java": (
                    "package com.acme;\nclass PayoutConfiguration {}\n"
                ),
                "storefront/build.gradle": (
                    "plugins { id 'org.springframework.boot' version '3.5.0' }\n"
                    "dependencies { implementation "
                    "'org.springframework.boot:spring-boot-starter-web' }\n"
                ),
                "storefront/src/main/java/com/storefront/OrderConfiguration.java": (
                    "package com.storefront;\nclass OrderConfiguration {}\n"
                ),
            },
            "add flat batch module fixture",
        )

        candidates = project_context_domain.spring_domain_candidates_at_commit(
            self.root, source_commit
        )

        self.assertEqual(
            [
                (candidate["category"], candidate["key"], candidate["module_root"])
                for candidate in candidates
            ],
            [
                ("batch", "invoice", "fulfillment-batch"),
                ("batch", "payout", "fulfillment-batch"),
            ],
        )

    def test_spring_domain_inventory_keeps_business_and_integration_separate(self):
        entrypoint = "src/main/java/com/acme/AppApplication.java"
        paths_and_types = {
            entrypoint: ("AppApplication",),
            "src/main/java/com/acme/PaymentService.java": ("PaymentService",),
            "src/main/java/com/acme/PaymentClient.java": ("PaymentClient",),
        }

        candidates = project_context_domain.build_spring_domain_candidates(
            list(paths_and_types),
            [entrypoint],
            declared_types=paths_and_types,
        )

        self.assertEqual(
            [candidate["id"] for candidate in candidates],
            [
                "spring-domain:business:payment",
                "spring-domain:integration:payment",
            ],
        )

    def test_spring_domain_inventory_keeps_non_application_declarations_in_entrypoint_file(self):
        entrypoint = "src/main/kotlin/com/acme/AppApplication.kt"
        candidates = project_context_domain.build_spring_domain_candidates(
            [entrypoint],
            [entrypoint],
            declared_types={entrypoint: ("AppApplication", "OrderService")},
        )

        self.assertEqual(
            [candidate["id"] for candidate in candidates],
            ["spring-domain:business:order"],
        )

    def test_spring_domain_inventory_scopes_packages_per_module_namespace(self):
        entrypoints = [
            "src/main/java/com/acme/app/AppApplication.java",
            "src/main/java/org/vendor/app/VendorApplication.java",
        ]
        candidates = project_context_domain.build_spring_domain_candidates(
            [
                *entrypoints,
                "src/main/java/com/acme/orders/OrderService.java",
                "src/main/java/org/vendor/customers/CustomerService.java",
            ],
            entrypoints,
        )

        unrelated_candidates = project_context_domain.build_spring_domain_candidates(
            [
                entrypoints[0],
                "src/main/java/org/vendor/customers/CustomerService.java",
                "src/main/java/org/vendor/orders/OrderService.java",
            ],
            [entrypoints[0]],
        )
        self.assertEqual(
            [candidate["id"] for candidate in unrelated_candidates],
            [
                "spring-domain:business:customers",
                "spring-domain:business:orders",
            ],
        )

        self.assertEqual(
            [candidate["id"] for candidate in candidates],
            [
                "spring-domain:business:customers",
                "spring-domain:business:orders",
            ],
        )

    def test_spring_domain_inventory_shares_package_bases_across_languages(self):
        entrypoint = "src/main/java/com/acme/bootstrap/AppApplication.java"
        candidates = project_context_domain.build_spring_domain_candidates(
            [
                entrypoint,
                "src/main/kotlin/com/acme/CustomerService.kt",
                "src/main/kotlin/com/acme/OrderService.kt",
            ],
            [entrypoint],
        )

        self.assertEqual(
            [candidate["id"] for candidate in candidates],
            [
                "spring-domain:business:customer",
                "spring-domain:business:order",
            ],
        )

    def test_spring_library_domain_ids_survive_unrelated_namespace_addition(self):
        original_paths = [
            "src/main/java/com/acme/customers/CustomerService.java",
            "src/main/java/com/acme/orders/OrderService.java",
        ]
        before = project_context_domain.build_spring_domain_candidates(
            original_paths,
            [],
        )
        after = project_context_domain.build_spring_domain_candidates(
            [
                *original_paths,
                "src/main/java/org/vendor/audit/AuditService.java",
            ],
            [],
        )

        self.assertEqual(
            [candidate["id"] for candidate in before],
            [
                "spring-domain:business:customers",
                "spring-domain:business:orders",
            ],
        )
        self.assertTrue(
            {candidate["id"] for candidate in before}
            <= {candidate["id"] for candidate in after}
        )

        hosted_paths = [
            "src/main/java/io/gitee/team1/customers/CustomerService.java",
            "src/main/java/io/gitee/team1/orders/OrderService.java",
        ]
        hosted_before = project_context_domain.build_spring_domain_candidates(
            hosted_paths,
            [],
        )
        hosted_after = project_context_domain.build_spring_domain_candidates(
            [
                *hosted_paths,
                "src/main/java/io/gitee/team2/audit/AuditService.java",
            ],
            [],
        )
        self.assertTrue(
            {candidate["id"] for candidate in hosted_before}
            <= {candidate["id"] for candidate in hosted_after}
        )

        collision_candidates = project_context_domain.build_spring_domain_candidates(
            [
                "src/main/java/com/foo_bar/orders/OrderService.java",
                "src/main/java/com/fooBar/customers/CustomerService.java",
            ],
            [],
        )
        self.assertEqual(
            [candidate["id"] for candidate in collision_candidates],
            [
                "spring-domain:business:customers",
                "spring-domain:business:orders",
            ],
        )

    def test_spring_library_root_package_uses_type_boundaries(self):
        candidates = project_context_domain.build_spring_domain_candidates(
            [
                "src/main/java/com/acme/Customer.java",
                "src/main/java/com/acme/Order.java",
            ],
            [],
        )

        self.assertEqual(candidates, [])

        entrypoint = "src/main/java/com/acme/AppApplication.java"
        application_candidates = project_context_domain.build_spring_domain_candidates(
            [
                entrypoint,
                "src/main/java/com/acme/Customer.java",
                "src/main/java/com/acme/Order.java",
            ],
            [entrypoint],
        )
        self.assertEqual(application_candidates, [])

    def test_spring_domain_inventory_uses_root_entity_annotation_without_plain_type_noise(self):
        source_commit = self.commit_files(
            {
                "build.gradle": (
                    "plugins { id 'org.springframework.boot' version '3.5.0' }\n"
                ),
                "src/main/java/com/acme/AppApplication.java": (
                    "package com.acme;\n"
                    "@SpringBootApplication class AppApplication {}\n"
                ),
                "src/main/java/com/acme/Order.java": (
                    "package com.acme;\n"
                    "@jakarta.persistence.Entity public class Order {}\n"
                ),
                "src/main/kotlin/com/acme/Catalog.kt": (
                    "package com.acme\n"
                    "@org.springframework.data.mongodb.core.mapping.Document\n"
                    "data class Catalog(val id: String)\n"
                ),
                "src/main/java/com/acme/Money.java": (
                    "package com.acme;\nclass Money {}\n"
                ),
                "src/main/java/com/acme/Clock.java": (
                    "package com.acme;\nclass Clock {}\n"
                ),
                "src/main/java/com/acme/Address.java": (
                    "package com.acme;\nclass Address {}\n"
                ),
            },
            "add annotated entity fixture",
        )

        candidates = project_context_domain.spring_domain_candidates_at_commit(
            self.root, source_commit
        )

        self.assertEqual(
            [candidate["id"] for candidate in candidates],
            [
                "spring-domain:business:catalog",
                "spring-domain:business:order",
            ],
        )

    def test_spring_domain_inventory_splits_entities_without_helper_candidates(self):
        entrypoint = "src/main/java/com/acme/AppApplication.java"
        paths_and_types = {
            entrypoint: ("AppApplication",),
            "src/main/java/com/acme/persistence/jpa/OrderEntity.java": (
                "OrderEntity",
            ),
            "src/main/java/com/acme/persistence/jpa/CustomerEntity.java": (
                "CustomerEntity",
            ),
            "src/main/java/com/acme/persistence/Invoice.java": ("Invoice",),
            "src/main/java/com/acme/persistence/mongo/Catalog.java": ("Catalog",),
            "src/main/java/com/acme/persistence/JpaConfiguration.java": (
                "JpaConfiguration",
            ),
            "src/main/java/com/acme/persistence/PersistenceUtils.java": (
                "PersistenceUtils",
            ),
            "src/main/java/com/acme/persistence/OrderMapper.java": (
                "OrderMapper",
            ),
            "src/main/java/com/acme/persistence/mongo/MongoConfiguration.java": (
                "MongoConfiguration",
            ),
        }

        candidates = project_context_domain.build_spring_domain_candidates(
            list(paths_and_types),
            [entrypoint],
            declared_types=paths_and_types,
        )

        self.assertEqual(
            [candidate["id"] for candidate in candidates],
            [
                "spring-domain:business:catalog",
                "spring-domain:business:customer",
                "spring-domain:business:invoice",
                "spring-domain:business:order",
            ],
        )
        self.assertEqual(
            {
                path
                for candidate in candidates
                for path in candidate["member_paths"]
            },
            {
                "src/main/java/com/acme/persistence/jpa/OrderEntity.java",
                "src/main/java/com/acme/persistence/jpa/CustomerEntity.java",
                "src/main/java/com/acme/persistence/Invoice.java",
                "src/main/java/com/acme/persistence/mongo/Catalog.java",
                "src/main/java/com/acme/persistence/OrderMapper.java",
            },
        )

    def test_spring_domain_inventory_keeps_prefixed_persistence_entities_separate(self):
        entrypoint = "src/main/java/com/acme/AppApplication.java"
        paths_and_types = {
            entrypoint: ("AppApplication",),
            "src/main/java/com/acme/persistence/jpa/CustomerEntity.java": (
                "CustomerEntity",
            ),
            "src/main/java/com/acme/persistence/jpa/CustomerAddressEntity.java": (
                "CustomerAddressEntity",
            ),
        }

        candidates = project_context_domain.build_spring_domain_candidates(
            list(paths_and_types),
            [entrypoint],
            declared_types=paths_and_types,
        )

        self.assertEqual(
            [candidate["id"] for candidate in candidates],
            [
                "spring-domain:business:customer",
                "spring-domain:business:customer-address",
            ],
        )

    def test_spring_domain_inventory_preserves_general_domain_family_folding(self):
        entrypoint = "src/main/java/com/acme/AppApplication.java"
        paths_and_types = {
            entrypoint: ("AppApplication",),
            "src/main/java/com/acme/domain/Order.java": ("Order",),
            "src/main/java/com/acme/domain/OrderStatus.java": ("OrderStatus",),
            "src/main/java/com/acme/domain/LegacyOrder.java": ("LegacyOrder",),
        }

        candidates = project_context_domain.build_spring_domain_candidates(
            list(paths_and_types),
            [entrypoint],
            declared_types=paths_and_types,
        )

        self.assertEqual(
            [candidate["id"] for candidate in candidates],
            ["spring-domain:business:order"],
        )
        self.assertEqual(
            candidates[0]["member_paths"],
            (
                "src/main/java/com/acme/domain/LegacyOrder.java",
                "src/main/java/com/acme/domain/Order.java",
                "src/main/java/com/acme/domain/OrderStatus.java",
            ),
        )

    def test_spring_domain_inventory_attaches_persistence_helpers_to_existing_entity(self):
        entrypoint = "src/main/java/com/acme/AppApplication.java"
        paths_and_types = {
            entrypoint: ("AppApplication",),
            "src/main/java/com/acme/persistence/OrderEntity.java": (
                "OrderEntity",
            ),
            "src/main/java/com/acme/persistence/OrderMapper.java": (
                "OrderMapper",
            ),
            "src/main/java/com/acme/persistence/OrderUtils.java": (
                "OrderUtils",
            ),
        }

        candidates = project_context_domain.build_spring_domain_candidates(
            list(paths_and_types),
            [entrypoint],
            declared_types=paths_and_types,
        )

        self.assertEqual(
            [candidate["id"] for candidate in candidates],
            ["spring-domain:business:order"],
        )
        self.assertEqual(
            candidates[0]["member_paths"],
            (
                "src/main/java/com/acme/persistence/OrderEntity.java",
                "src/main/java/com/acme/persistence/OrderMapper.java",
                "src/main/java/com/acme/persistence/OrderUtils.java",
            ),
        )

    def test_spring_domain_inventory_attaches_helper_only_to_business_entity(self):
        entrypoint = "src/main/java/com/acme/AppApplication.java"
        paths_and_types = {
            entrypoint: ("AppApplication",),
            "src/main/java/com/acme/persistence/OrderEntity.java": (
                "OrderEntity",
            ),
            "src/main/java/com/acme/persistence/OrderMapper.java": (
                "OrderMapper",
            ),
            "src/main/java/com/acme/persistence/LegacyOrderMapper.java": (
                "LegacyOrderMapper",
            ),
            "src/main/java/com/acme/security/OrderAuthorizationManager.java": (
                "OrderAuthorizationManager",
            ),
        }

        candidates = project_context_domain.build_spring_domain_candidates(
            list(paths_and_types),
            [entrypoint],
            declared_types=paths_and_types,
        )

        self.assertEqual(
            {
                candidate["id"]: candidate["member_paths"]
                for candidate in candidates
            },
            {
                "spring-domain:business:order": (
                    "src/main/java/com/acme/persistence/OrderEntity.java",
                    "src/main/java/com/acme/persistence/OrderMapper.java",
                ),
                "spring-domain:security:order": (
                    "src/main/java/com/acme/security/OrderAuthorizationManager.java",
                ),
            },
        )

    def test_spring_domain_inventory_rejects_nested_persistence_helper_candidates(self):
        entrypoint = "src/main/java/com/acme/AppApplication.java"
        paths_and_types = {
            entrypoint: ("AppApplication",),
            "src/main/java/com/acme/persistence/order/OrderMapper.java": (
                "OrderMapper",
            ),
            "src/main/java/com/acme/persistence/customer/CustomerUtils.java": (
                "CustomerUtils",
            ),
        }

        candidates = project_context_domain.build_spring_domain_candidates(
            list(paths_and_types),
            [entrypoint],
            declared_types=paths_and_types,
        )

        self.assertEqual(candidates, [])

    def test_spring_domain_inventory_attaches_helpers_to_nested_persistence_entity(self):
        entrypoint = "src/main/java/com/acme/AppApplication.java"
        paths_and_types = {
            entrypoint: ("AppApplication",),
            "src/main/java/com/acme/persistence/order/OrderEntity.java": (
                "OrderEntity",
            ),
            "src/main/java/com/acme/persistence/OrderMapper.java": (
                "OrderMapper",
            ),
            "src/main/java/com/acme/persistence/order/OrderUtils.java": (
                "OrderUtils",
            ),
        }

        candidates = project_context_domain.build_spring_domain_candidates(
            list(paths_and_types),
            [entrypoint],
            declared_types=paths_and_types,
        )

        self.assertEqual(
            [candidate["id"] for candidate in candidates],
            ["spring-domain:business:order"],
        )
        self.assertEqual(
            candidates[0]["member_paths"],
            (
                "src/main/java/com/acme/persistence/OrderMapper.java",
                "src/main/java/com/acme/persistence/order/OrderEntity.java",
                "src/main/java/com/acme/persistence/order/OrderUtils.java",
            ),
        )

    def test_spring_domain_inventory_excludes_annotated_application_when_filename_differs(self):
        source_commit = self.commit_files(
            {
                "build.gradle.kts": (
                    "plugins { id(\"org.springframework.boot\") version \"3.5.0\" }\n"
                ),
                "src/main/kotlin/com/acme/Bootstrap.kt": (
                    "package com.acme\n"
                    "@org.springframework.boot.autoconfigure.SpringBootApplication\n"
                    "class BootstrapService\n"
                    "class OrderService\n"
                ),
            },
            "add mismatched Spring entrypoint filename",
        )

        candidates = project_context_domain.spring_domain_candidates_at_commit(
            self.root, source_commit
        )

        self.assertEqual(
            [candidate["id"] for candidate in candidates],
            ["spring-domain:business:order"],
        )

    def test_spring_domain_inventory_preserves_shallow_boundary_packages(self):
        entrypoint = "src/main/java/security/AppApplication.java"
        candidates = project_context_domain.build_spring_domain_candidates(
            [
                entrypoint,
                "src/main/java/security/ApiKeyFilter.java",
                "src/main/java/batch/InvoiceJobConfig.java",
            ],
            [entrypoint],
        )

        self.assertEqual(
            [candidate["id"] for candidate in candidates],
            [
                "spring-domain:batch:invoice",
                "spring-domain:security:api-key",
            ],
        )

        nested_candidates = project_context_domain.build_spring_domain_candidates(
            [
                "src/main/java/app/AppApplication.java",
                "src/main/java/security/filter/ApiKeyFilter.java",
                "src/main/java/batch/config/InvoiceJobConfig.java",
            ],
            ["src/main/java/app/AppApplication.java"],
        )
        self.assertEqual(
            [candidate["id"] for candidate in nested_candidates],
            [
                "spring-domain:batch:invoice",
                "spring-domain:security:api-key",
            ],
        )

    def test_spring_domain_inventory_scopes_modules_and_reads_declared_types(self):
        source_commit = self.commit_files(
            {
                "sales/build.gradle": (
                    "plugins { id 'org.springframework.boot' version '3.5.0' }\n"
                ),
                "sales/src/main/java/com/sales/SalesApplication.java": (
                    "package com.sales;\n"
                    "@SpringBootApplication class SalesApplication {}\n"
                ),
                "sales/src/main/java/com/sales/order/OrderController.java": (
                    "package com.sales.order;\nclass OrderController {}\n"
                ),
                "sales/src/main/kotlin/com/sales/service/Adapters.kt": (
                    "package com.sales.service\n"
                    "interface PaymentClient\n"
                    "class ShippingGateway\n"
                    "class Wrapper { class HiddenClient }\n"
                    "val fake = \"class StringClient\"\n"
                ),
                "fulfillment/build.gradle": (
                    "plugins { id 'org.springframework.boot' version '3.5.0' }\n"
                ),
                "fulfillment/src/main/java/com/fulfillment/FulfillmentApplication.java": (
                    "package com.fulfillment;\n"
                    "@SpringBootApplication class FulfillmentApplication {}\n"
                ),
                "fulfillment/src/main/java/com/fulfillment/order/OrderService.java": (
                    "package com.fulfillment.order;\nclass OrderService {}\n"
                ),
                "tooling/build.gradle": "plugins { id 'java' }\n",
                "tooling/src/main/java/com/tooling/order/OrderService.java": (
                    "package com.tooling.order;\nclass OrderService {}\n"
                ),
            },
            "add multi-module Spring domain fixture",
        )

        candidates = project_context_domain.spring_domain_candidates_at_commit(
            self.root, source_commit
        )
        order_candidates = [
            candidate
            for candidate in candidates
            if candidate["category"] == "business" and candidate["key"] == "order"
        ]

        self.assertEqual(len(order_candidates), 2)
        self.assertEqual(
            {candidate["module_root"] for candidate in order_candidates},
            {"sales", "fulfillment"},
        )
        self.assertEqual(len({candidate["id"] for candidate in order_candidates}), 2)
        self.assertFalse(
            any(
                path.startswith("tooling/")
                for candidate in candidates
                for path in candidate["member_paths"]
            )
        )
        self.assertEqual(
            {
                candidate["key"]
                for candidate in candidates
                if candidate["category"] == "integration"
            },
            {"payment", "shipping"},
        )

    def test_spring_domain_id_stays_stable_when_sibling_module_is_added(self):
        sales_entrypoint = "sales/src/main/java/com/sales/SalesApplication.java"
        sales_order = "sales/src/main/java/com/sales/order/OrderService.java"
        fulfillment_entrypoint = (
            "fulfillment/src/main/java/com/fulfillment/FulfillmentApplication.java"
        )
        fulfillment_order = (
            "fulfillment/src/main/java/com/fulfillment/order/OrderService.java"
        )
        before = project_context_domain.build_spring_domain_candidates(
            [sales_entrypoint, sales_order],
            [sales_entrypoint],
            module_roots=("sales",),
        )
        after = project_context_domain.build_spring_domain_candidates(
            [
                sales_entrypoint,
                sales_order,
                fulfillment_entrypoint,
                fulfillment_order,
            ],
            [sales_entrypoint, fulfillment_entrypoint],
            module_roots=("sales", "fulfillment"),
        )
        before_sales = next(
            candidate
            for candidate in before
            if candidate["module_root"] == "sales"
            and candidate["key"] == "order"
        )
        after_sales = next(
            candidate
            for candidate in after
            if candidate["module_root"] == "sales"
            and candidate["key"] == "order"
        )

        self.assertEqual(before_sales["id"], after_sales["id"])
        self.assertRegex(
            before_sales["id"], r"^spring-domain:business:order@sales-[0-9a-f]{6}$"
        )

    def test_spring_domain_inventory_does_not_read_sensitive_sources(self):
        source_commit = self.commit_files(
            {
                "build.gradle": (
                    "plugins { id 'org.springframework.boot' version '3.5.0' }\n"
                ),
                "src/main/java/com/example/ExampleApplication.java": (
                    "package com.example;\n"
                    "@SpringBootApplication class ExampleApplication {}\n"
                ),
                "src/main/java/com/example/order/OrderController.java": (
                    "package com.example.order;\nclass OrderController {}\n"
                ),
                "src/main/java/com/example/.secrets/Credential.java": (
                    "package com.example;\nclass Credential {}\n"
                ),
            },
            "add sensitive Spring source fixture",
        )
        requested_paths = []
        git_show_many = project_context_domain.git_show_many

        def capture_paths(root, commit, paths):
            requested_paths.extend(paths)
            return git_show_many(root, commit, paths)

        with mock.patch.object(
            project_context_domain,
            "git_show_many",
            side_effect=capture_paths,
        ):
            project_context_domain.spring_domain_candidates_at_commit(
                self.root, source_commit
            )

        self.assertNotIn(
            "src/main/java/com/example/.secrets/Credential.java",
            requested_paths,
        )

    def test_spring_domain_inventory_uses_unbounded_module_entrypoints(self):
        files = {
            f"m{index:02d}/src/main/java/com/m{index:02d}/ModuleApplication.java": (
                f"package com.m{index:02d};\n"
                "@SpringBootApplication class ModuleApplication {}\n"
            )
            for index in range(33)
        }
        files[
            "m32/src/main/java/com/m32/order/OrderService.java"
        ] = "package com.m32.order;\nclass OrderService {}\n"
        source_commit = self.commit_files(files, "add many Spring modules")

        profile = project_context_profile.detect_project_profile(
            self.root, source_commit
        )
        candidates = project_context_domain.spring_domain_candidates_at_commit(
            self.root, source_commit, profile
        )

        self.assertEqual(profile["entrypoint_count"], 33)
        self.assertEqual(len(profile["entrypoints"]), 32)
        self.assertTrue(profile["entrypoints_truncated"])
        self.assertTrue(
            any(
                candidate["module_root"] == "m32"
                and candidate["category"] == "business"
                and candidate["key"] == "order"
                for candidate in candidates
            )
        )

    def test_spring_domain_inventory_includes_reachable_gradle_library_modules(self):
        source_commit = self.commit_files(
            {
                "settings.gradle.kts": (
                    'include(":service", ":domain", ":shared:order-core", '
                    '":policy", ":camelLib", ":tooling", ":codegen", '
                    '":annotations", ":fixture", ":catalog-core")\n'
                ),
                "build.gradle.kts": (
                    "subprojects {\n"
                    "    dependencies {\n"
                    '        implementation(project(":policy"))\n'
                    '        implementation("org.springframework.boot:'
                    'spring-boot-starter-security")\n'
                    "    }\n"
                    "}\n"
                ),
                "service/build.gradle.kts": (
                    'plugins { id("java") }\n'
                    "dependencies {\n"
                    '    implementation(project(":domain"))\n'
                    "    implementation(projects.camelLib)\n"
                    "    implementation(customLibs.projects.catalogCore)\n"
                    '    compileOnly(project(":codegen"))\n'
                    '    compileOnlyApi(project(":annotations"))\n'
                    '    integrationImplementation(project(":fixture"))\n'
                    "}\n"
                ),
                "service/src/main/java/com/service/ServiceApplication.java": (
                    "package com.service;\n"
                    "@SpringBootApplication class ServiceApplication {}\n"
                ),
                "domain/build.gradle.kts": (
                    'plugins { id("java-library") }\n'
                    "dependencies { api(projects.shared.orderCore) }\n"
                ),
                "domain/src/main/java/com/domain/order/Order.java": (
                    "package com.domain.order;\nclass Order {}\n"
                ),
                "shared/order-core/build.gradle.kts": (
                    'plugins { id("java-library") }\n'
                ),
                "shared/order-core/src/main/java/com/shared/customer/Customer.java": (
                    "package com.shared.customer;\nclass Customer {}\n"
                ),
                "policy/build.gradle.kts": 'plugins { id("java-library") }\n',
                "policy/src/main/java/com/policy/rule/PolicyRule.java": (
                    "package com.policy.rule;\nclass PolicyRule {}\n"
                ),
                "camelLib/build.gradle.kts": 'plugins { id("java-library") }\n',
                "camelLib/src/main/java/com/camel/address/Address.java": (
                    "package com.camel.address;\nclass Address {}\n"
                ),
                "tooling/build.gradle.kts": 'plugins { id("java") }\n',
                "tooling/src/main/java/com/tooling/report/Report.java": (
                    "package com.tooling.report;\nclass Report {}\n"
                ),
                "codegen/build.gradle.kts": 'plugins { id("java") }\n',
                "codegen/src/main/java/com/codegen/schema/SchemaGenerator.java": (
                    "package com.codegen.schema;\nclass SchemaGenerator {}\n"
                ),
                "annotations/build.gradle.kts": 'plugins { id("java") }\n',
                "annotations/src/main/java/com/annotations/Marker.java": (
                    "package com.annotations;\nclass Marker {}\n"
                ),
                "fixture/build.gradle.kts": 'plugins { id("java") }\n',
                "fixture/src/main/java/com/fixture/sample/Sample.java": (
                    "package com.fixture.sample;\nclass Sample {}\n"
                ),
                "catalog-core/build.gradle.kts": 'plugins { id("java") }\n',
                "catalog-core/src/main/java/com/catalog/report/CatalogReport.java": (
                    "package com.catalog.report;\nclass CatalogReport {}\n"
                ),
            },
            "add reachable Spring library modules",
        )

        profile = project_context_profile.detect_project_profile(
            self.root, source_commit
        )
        candidates = project_context_domain.spring_domain_candidates_at_commit(
            self.root, source_commit, profile
        )

        self.assertEqual(
            set(profile["module_roots"]),
            {"service", "domain", "shared/order-core", "policy", "camelLib"},
        )
        self.assertIn("security", profile["capabilities"])
        self.assertEqual(
            set(profile["manifests"]),
            {
                "service/build.gradle.kts",
                "domain/build.gradle.kts",
                "shared/order-core/build.gradle.kts",
                "policy/build.gradle.kts",
                "camelLib/build.gradle.kts",
            },
        )
        self.assertTrue(
            {
                ("domain", "order"),
                ("shared/order-core", "customer"),
                ("policy", "rule"),
                ("camelLib", "address"),
            }
            <= {
                (candidate["module_root"], candidate["key"])
                for candidate in candidates
            }
        )
        self.assertFalse(
            any(
                path.startswith(
                    (
                        "tooling/",
                        "codegen/",
                        "annotations/",
                        "fixture/",
                        "catalog-core/",
                    )
                )
                for candidate in candidates
                for path in candidate["member_paths"]
            )
        )

    def test_root_spring_app_does_not_inherit_subprojects_dependencies(self):
        source_commit = self.commit_files(
            {
                "build.gradle.kts": (
                    'plugins { id("org.springframework.boot") version "3.5.0" }\n'
                    "subprojects {\n"
                    "    dependencies {\n"
                    '        implementation(project(":policy"))\n'
                    '        implementation("org.springframework.boot:'
                    'spring-boot-starter-security")\n'
                    "    }\n"
                    "}\n"
                ),
                "src/main/java/com/example/ExampleApplication.java": (
                    "package com.example;\n"
                    "@SpringBootApplication class ExampleApplication {}\n"
                ),
                "src/main/java/com/example/order/OrderService.java": (
                    "package com.example.order;\nclass OrderService {}\n"
                ),
                "policy/build.gradle.kts": 'plugins { id("java-library") }\n',
                "policy/src/main/java/com/policy/rule/PolicyRule.java": (
                    "package com.policy.rule;\nclass PolicyRule {}\n"
                ),
            },
            "add root Spring app with child-only dependency",
        )

        profile = project_context_profile.detect_project_profile(
            self.root, source_commit
        )
        candidates = project_context_domain.spring_domain_candidates_at_commit(
            self.root, source_commit, profile
        )

        self.assertEqual(profile["module_roots"], ["."])
        self.assertNotIn("security", profile["capabilities"])
        self.assertFalse(
            any(
                path.startswith("policy/")
                for candidate in candidates
                for path in candidate["member_paths"]
            )
        )

    def test_spring_plan_requires_domain_completeness_review(self):
        spring_paths = {
            "build.gradle": "plugins { id 'org.springframework.boot' version '3.5.0' }\n",
            "src/main/java/com/example/ExampleApplication.java": (
                "package com.example;\n@SpringBootApplication class ExampleApplication {}\n"
            ),
            "src/main/java/com/example/vendor/VendorController.java": (
                "package com.example.vendor;\n@RestController class VendorController {}\n"
            ),
            "src/main/java/com/example/inquiry/InquiryController.java": (
                "package com.example.inquiry;\n@RestController class InquiryController {}\n"
            ),
        }
        self.commit_files(spring_paths, "add spring domains")
        context = self.write_context()
        context.write_text(
            context.read_text(encoding="utf-8").replace(
                "- [Entrypoint](../app.py)",
                "- [Vendor](../src/main/java/com/example/vendor/VendorController.java)\n"
                "- [Entrypoint](../app.py)",
            ),
            encoding="utf-8",
        )

        plan = project_context_update.build_plan(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
        )

        self.assertTrue(plan["domain_review_required"])
        self.assertIn("review-domain-completeness", plan["required_actions"])
        self.assertEqual(
            {entry["resolution"] for entry in plan["domain_resolutions"]},
            {"pending"},
        )
        self.assertEqual(
            {candidate["id"] for candidate in plan["domain_candidates"]},
            {
                "spring-domain:business:inquiry",
                "spring-domain:business:vendor",
            },
        )

    def test_domain_members_expands_only_requested_candidate(self):
        spring_paths = {
            "build.gradle": "plugins { id 'org.springframework.boot' version '3.5.0' }\n",
            "src/main/java/com/example/ExampleApplication.java": (
                "package com.example;\n@SpringBootApplication class ExampleApplication {}\n"
            ),
            "src/main/java/com/example/vendor/VendorController.java": (
                "package com.example.vendor;\n@RestController class VendorController {}\n"
            ),
            "src/main/java/com/example/vendor/VendorService.java": (
                "package com.example.vendor;\nclass VendorService {}\n"
            ),
            "src/main/java/com/example/inquiry/InquiryController.java": (
                "package com.example.inquiry;\n@RestController class InquiryController {}\n"
            ),
        }
        source_commit = self.commit_files(
            spring_paths, "add Spring domain members"
        )

        completed = self.run_script(
            "project_context_update.py",
            "domain-members",
            self.root,
            "--source-commit",
            source_commit,
            "--candidate-id",
            "spring-domain:business:vendor",
            "--json",
        )
        details = json.loads(completed.stdout)

        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertEqual(details["id"], "spring-domain:business:vendor")
        self.assertEqual(
            set(details["member_paths"]),
            {
                "src/main/java/com/example/vendor/VendorController.java",
                "src/main/java/com/example/vendor/VendorService.java",
            },
        )

    def test_domain_concept_resolution_requires_unique_concept_pages(self):
        candidates = [
            {
                "id": "spring-domain:business:inquiry",
                "fingerprint": "1" * 64,
                "member_paths": ("src/InquiryController.java",),
            },
            {
                "id": "spring-domain:business:vendor",
                "fingerprint": "2" * 64,
                "member_paths": ("src/VendorController.java",),
            },
        ]
        entries = [
            {
                "id": candidate["id"],
                "fingerprint": candidate["fingerprint"],
                "resolution": "concept",
                "concept_path": "docs/project-context/domains/combined.md",
                "reason": "",
            }
            for candidate in candidates
        ]

        with self.assertRaisesRegex(ValueError, "one Spring domain candidate"):
            project_context_update._resolve_domain_entries(
                candidates,
                entries,
                {
                    "docs/project-context/domains/combined.md": {
                        "src/InquiryController.java",
                        "src/VendorController.java",
                    }
                },
                [],
            )

    def test_spring_domain_finalize_requires_and_records_dedicated_concepts(self):
        spring_paths = {
            "build.gradle": "plugins { id 'org.springframework.boot' version '3.5.0' }\n",
            "src/main/java/com/example/ExampleApplication.java": (
                "package com.example;\n@SpringBootApplication class ExampleApplication {}\n"
            ),
            "src/main/java/com/example/vendor/VendorController.java": (
                "package com.example.vendor;\n@RestController class VendorController {}\n"
            ),
            "src/main/java/com/example/inquiry/InquiryController.java": (
                "package com.example.inquiry;\n@RestController class InquiryController {}\n"
            ),
        }
        source_commit = self.commit_files(spring_paths, "add spring domains")

        context_dir = self.root / "docs/project-context/domains"
        context_dir.mkdir(parents=True)
        (self.root / "docs/project-context.md").write_text(
            f"""---
generated_by: project-context
source_commit: {source_commit}
updated_at: 2026-07-20T00:00:00.000Z
mode: multi-page
---

# Project Context

## 프로젝트 요약

Spring 도메인 fixture다.

## 변경 판단

도메인별 전용 문서를 확인한다.

<!-- project-context:index:start -->
<!-- project-context:index:end -->

## 근거

- [README](../README.md)
- [Python fixture](../app.py)
- [Build](../build.gradle)
- [Application](../src/main/java/com/example/ExampleApplication.java)
""",
            encoding="utf-8",
        )
        for slug, title in (("vendor", "Vendor"), ("inquiry", "Inquiry")):
            (context_dir / f"{slug}.md").write_text(
                f"""---
type: domain
title: {title}
description: {title} 업무 경계와 요청 흐름
read_when: {title} 기능이나 상태 흐름을 변경할 때
---

# {title}

{title} 요청의 소유권과 변경 경계를 설명한다. 실패 시 입력을 거부하고 상태를 보존한다.

## 근거

- [{title} controller](../../../src/main/java/com/example/{slug}/{title}Controller.java)
""",
                encoding="utf-8",
            )
        project_context_agents.ensure_file(
            self.root / "AGENTS.md", create_if_missing=True
        )
        plan = project_context_update.build_plan(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
        )
        plan_path = project_context_update.write_temp_plan(
            self.root, project_context_update.DEFAULT_TEMP_PLAN, plan
        )
        self.review_local_context_plan(plan_path)
        resolved_domain_entries = project_context_update.parse_domain_resolutions(
            plan_path.read_text(encoding="utf-8")
        )
        for entry in resolved_domain_entries:
            slug = entry["id"].rsplit(":", 1)[-1]
            entry.update(
                resolution="concept",
                concept_path=f"docs/project-context/domains/{slug}.md",
                reason="",
            )
        self.replace_domain_resolutions(
            plan_path,
            lambda entries: entries.__setitem__(slice(None), resolved_domain_entries),
        )

        def make_vendor_pending(entries):
            vendor = next(entry for entry in entries if entry["id"].endswith(":vendor"))
            vendor.update(resolution="pending", concept_path="", reason="")

        self.replace_domain_resolutions(plan_path, make_vendor_pending)
        with self.assertRaisesRegex(ValueError, "Spring domain candidate"):
            project_context_update.finalize_context(
                self.root,
                project_context_update.DEFAULT_DOC,
                project_context_update.DEFAULT_METADATA,
                "init",
                False,
                None,
                source_commit=source_commit,
            )
        self.assertTrue(plan_path.exists())

        self.replace_domain_resolutions(
            plan_path,
            lambda entries: entries.__setitem__(slice(None), resolved_domain_entries),
        )
        result = project_context_update.finalize_context(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
            "init",
            False,
            None,
            source_commit=source_commit,
        )
        metadata = json.loads(
            (self.root / project_context_update.DEFAULT_METADATA).read_text(
                encoding="utf-8"
            )
        )
        code, messages, warnings = validate_project_context.validate(
            self.root, validate_project_context.DEFAULT_DOC
        )

        self.assertTrue(result["finalized"])
        self.assertFalse(plan_path.exists())
        self.assertEqual(code, 0, (messages, warnings))
        self.assertEqual(
            {entry["concept_path"] for entry in metadata["domain_resolutions"]},
            {
                "docs/project-context/domains/inquiry.md",
                "docs/project-context/domains/vendor.md",
            },
        )
        self.assertFalse(
            project_context_update.build_plan(
                self.root,
                project_context_update.DEFAULT_DOC,
                project_context_update.DEFAULT_METADATA,
            )["domain_review_required"]
        )

        docs_before_backfill = {
            path: (self.root / path).read_bytes()
            for path in project_context_update.discover_docs(
                self.root, project_context_update.DEFAULT_DOC
            )
        }
        metadata.pop("domain_inventory_version")
        metadata.pop("domain_resolutions")
        metadata["generator_version"] = "23"
        metadata_path = self.root / project_context_update.DEFAULT_METADATA
        metadata_path.write_text(
            project_context_update.safe_json_dumps(metadata) + "\n",
            encoding="utf-8",
        )
        backfill_plan = project_context_update.build_plan(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
        )
        self.assertFalse(backfill_plan["migration_required"])
        self.assertTrue(backfill_plan["domain_review_required"])
        self.assertEqual(
            {entry["resolution"] for entry in backfill_plan["domain_resolutions"]},
            {"pending"},
        )
        plan_path = project_context_update.write_temp_plan(
            self.root,
            project_context_update.DEFAULT_TEMP_PLAN,
            backfill_plan,
        )

        def resolve_backfill(entries):
            for entry in entries:
                slug = entry["id"].rsplit(":", 1)[-1]
                entry.update(
                    resolution="concept",
                    concept_path=f"docs/project-context/domains/{slug}.md",
                    reason="",
                )

        self.replace_domain_resolutions(plan_path, resolve_backfill)
        before_hash = project_context_update.docs_content_hash(
            self.root,
            project_context_update.discover_docs(
                self.root, project_context_update.DEFAULT_DOC
            ),
        )
        project_context_update.finalize_context(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
            "update",
            True,
            before_hash,
            source_commit=source_commit,
        )
        backfilled = json.loads(metadata_path.read_text(encoding="utf-8"))

        self.assertEqual(
            docs_before_backfill,
            {
                path: (self.root / path).read_bytes()
                for path in project_context_update.discover_docs(
                    self.root, project_context_update.DEFAULT_DOC
                )
            },
        )
        self.assertEqual(
            backfilled["domain_inventory_version"],
            project_context_update.DOMAIN_INVENTORY_VERSION,
        )

    def test_removed_spring_domains_require_explicit_retirement(self):
        self.write_context()
        metadata = self.record()
        retired = {
            "id": "spring-domain:business:vendor",
            "fingerprint": "a" * 64,
            "resolution": "concept",
            "concept_path": "docs/project-context/domains/vendor.md",
            "reason": "",
        }
        metadata["domain_resolutions"] = [retired, {"bad": True}]
        (self.root / project_context_update.DEFAULT_METADATA).write_text(
            project_context_update.safe_json_dumps(metadata) + "\n",
            encoding="utf-8",
        )

        plan = project_context_update.build_plan(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
        )

        self.assertTrue(plan["domain_review_required"])
        self.assertTrue(plan["domain_metadata_invalid"])
        self.assertEqual(
            plan["retired_domain_candidates"],
            [{"id": retired["id"], "fingerprint": retired["fingerprint"]}],
        )
        self.assertEqual(plan["domain_resolutions"][0]["resolution"], "pending")
        markdown = project_context_update.format_temp_plan(plan)
        entries = project_context_update.parse_domain_resolutions(markdown)
        entries[0].update(
            resolution="ignored",
            reason="the pinned tree no longer contains this Spring domain",
        )
        start = markdown.index(project_context_update.DOMAIN_START_MARKER)
        end = (
            markdown.index(project_context_update.DOMAIN_END_MARKER)
            + len(project_context_update.DOMAIN_END_MARKER)
        )
        reviewed_markdown = (
            markdown[:start]
            + "\n".join(
                project_context_update.render_domain_resolution_block(entries)
            )
            + markdown[end:]
        )

        self.assertEqual(
            project_context_update.resolve_domain_candidates(
                self.root, plan, reviewed_markdown
            ),
            [],
        )

        metadata.pop("domain_resolutions")
        (self.root / project_context_update.DEFAULT_METADATA).write_text(
            project_context_update.safe_json_dumps(metadata) + "\n",
            encoding="utf-8",
        )
        missing_field_plan = project_context_update.build_plan(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
        )
        self.assertTrue(missing_field_plan["domain_review_required"])
        self.assertTrue(missing_field_plan["domain_metadata_invalid"])

    def test_temp_plan_keeps_domain_inventory_compact(self):
        candidates = [
            {
                "id": f"spring-domain:business:domain-{index:02d}",
                "file_count": 20,
                "sample_path": f"src/main/java/example/domain{index:02d}/Controller.java",
            }
            for index in range(64)
        ]
        resolutions = [
            {
                "id": candidate["id"],
                "fingerprint": f"{index:064x}",
                "resolution": "pending",
                "concept_path": "",
                "reason": "",
            }
            for index, candidate in enumerate(candidates)
        ]

        rendered = project_context_update.format_temp_plan(
            {
                "current_head": "f" * 40,
                "domain_candidates": candidates,
                "domain_resolutions": resolutions,
                "domain_review_required": True,
                "required_actions": ["review-domain-completeness"],
            }
        )

        self.assertLess(len(rendered.encode("utf-8")), 20_000)
        self.assertNotIn(candidates[0]["sample_path"], rendered)
        self.assertIn("domain-members", rendered)

    def test_coverage_partition_is_order_independent_and_non_overlapping(self):
        paths = [
            "README.md",
            "src/orders/api.py",
            "src/orders/service.py",
            "src/customers/service.py",
            "tests/test_orders.py",
            "scripts/start.sh",
            "docs/project-context.md",
        ]

        first = project_context_coverage.build_coverage_candidates(paths)
        second = project_context_coverage.build_coverage_candidates(
            list(reversed(paths))
        )
        members = [
            path
            for candidate in first
            for path in candidate["member_paths"]
        ]

        self.assertEqual(first, second)
        self.assertEqual(len(members), len(set(members)))
        self.assertEqual(
            set(members),
            set(paths) - {project_context_update.DEFAULT_DOC},
        )
        self.assertLessEqual(
            len(first), project_context_coverage.MAX_COVERAGE_CANDIDATES
        )

    def test_coverage_partition_preserves_wide_domain_boundaries(self):
        paths = [f"src/domain{index:02d}/service.py" for index in range(25)]

        candidates = project_context_coverage.build_coverage_candidates(paths)

        self.assertEqual(len(candidates), 25)
        self.assertEqual(
            {candidate["root"] for candidate in candidates},
            {f"src/domain{index:02d}" for index in range(25)},
        )

    def test_coverage_cap_coalesces_without_collapsing_the_repository(self):
        paths = [
            f"src/domain{domain:02d}/package{package}/file{index:02d}.py"
            for domain in range(22)
            for package in range(3)
            for index in range(41)
        ]

        candidates = project_context_coverage.build_coverage_candidates(paths)
        members = [
            path
            for candidate in candidates
            for path in candidate["member_paths"]
        ]

        self.assertGreater(len(candidates), 1)
        self.assertLessEqual(
            len(candidates), project_context_coverage.MAX_COVERAGE_CANDIDATES
        )
        self.assertEqual(set(members), set(paths))
        self.assertEqual(len(members), len(set(members)))
        for candidate in candidates:
            if not candidate["scope"].startswith("group-"):
                continue
            domains = {
                "/".join(Path(path).parts[:2])
                for path in candidate["member_paths"]
            }
            self.assertEqual(len(domains), 1)

    def test_coverage_members_expands_one_bounded_candidate(self):
        for package in range(70):
            source = self.root / "packages" / f"pkg{package:03d}" / "main.py"
            source.parent.mkdir(parents=True)
            source.write_text(f"VALUE = {package}\n", encoding="utf-8")
        self.git("add", "packages")
        self.git("commit", "-m", "add wide package tree")
        source_commit = self.git("rev-parse", "HEAD")
        candidates = project_context_coverage.coverage_candidates_at_commit(
            self.root, source_commit
        )
        candidate = next(
            item
            for item in candidates
            if item["scope"].startswith("group-")
        )

        completed = self.run_script(
            "project_context_update.py",
            "coverage-members",
            self.root,
            "--source-commit",
            source_commit,
            "--candidate-id",
            candidate["id"],
            "--json",
        )
        details = json.loads(completed.stdout)

        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertEqual(details["id"], candidate["id"])
        self.assertEqual(details["fingerprint"], candidate["fingerprint"])
        self.assertEqual(details["member_paths"], list(candidate["member_paths"]))

    def test_coverage_inventory_excludes_secrets_and_nested_artifacts(self):
        paths = [
            ".npmrc",
            ".npmrc.local",
            ".npmrc.bak",
            ".netrc",
            ".netrc.old",
            ".pypirc",
            ".pypirc.backup",
            ".authinfo.backup",
            ".docker/config.json",
            "build/tasks/release.py",
            "config/server.key",
            "config/credentials.yml",
            "config/prod-secrets.yml",
            "config/service-account.json",
            "config/oauth-token.json",
            "config/gcp-service-account.json",
            "config/service-account-key.json",
            "config/api-key.json",
            "config/api_key.txt",
            "config/apikey.properties",
            "config/privateKey.json",
            "config/privateKey.js",
            "config/private-key.json",
            "config/ssh-private-key.txt",
            "config/clientSecret.ts",
            "accessKey.txt",
            "api-key.xml",
            "clientSecret.json",
            "credentials/prod.json",
            "credentials/private-key.js",
            "credentials/token.ts",
            "credentials.xml",
            "frontend/node_modules/pkg/index.js",
            "vendor/library/src/main/java/org/library/Client.java",
            "vendored/library/src/main/kotlin/org/library/Adapter.kt",
            "third_party/library/src/main/java/org/library/Service.java",
            "third-party/library/src/main/java/org/library/Repository.java",
            "packages/web/dist/bundle.js",
            "private/.secrets/token",
            "private/access-token.txt",
            "private/api-keys/prod.json",
            "private/id_rsa.bak",
            "private-key.asc",
            "private-key.ppk",
            "private.key.bak",
            "private/prod-secrets/config.json",
            "private/prod-secrets/token.ts",
            "private/token",
            "private/token.txt",
            "token.dat",
            "production.env",
            "config/prod.env",
            "app.env",
            "config/APP.ENV",
            "app/insurance/coverage/PolicyService.ts",
            "backend/insurance/coverage/PolicyService.ts",
            "docs/coverage/insurance.md",
            "docs/credentials.md",
            "lib/io/out/writer.rb",
            "modules/domain/target/TargetSelector.ts",
            "packages/insurance/coverage/Policy.ts",
            "services/insurance/coverage/PolicyService.ts",
            "services/coverage/main.go",
            "backend/target/main.go",
            "modules/out/writer.ts",
            "packages/coverage/index.ts",
            "client/coverage/Policy.ts",
            "secret.env",
            "serviceAccount.json",
            "secrets/credentials.py",
            "signingKey.toml",
            "src/domain/target/TargetSelector.java",
            "src/domain/secrets/SecretService.java",
            "src/insurance/coverage/PolicyService.java",
            "src/io/out/Writer.java",
            "src/main.py",
            "src/security/credentials/CredentialService.java",
            "src/security/credentials.proto",
            "src/security/JwtTokenService.java",
            "src/main/java/com/example/vendor/VendorService.java",
            "storefront/src/main/java/security/ApiKeyFilter.java",
            "src/security/secrets.tf",
            "src/security/token.sql",
            "src/token.txt",
            "scripts/access-token.txt",
            "services/private-key.txt",
            "docs/credentials.rst",
            "docs/security/credentials.txt",
            "docs/security/secrets.adoc",
            "coverage/__init__.py",
            "coverage/Coverage.java",
            "coverage/control.py",
            "coverage/index.ts",
            "coverage/report.go",
            "coverage/lcov-report/prettify.js",
            "src/routes/secrets.svelte",
            "src/components/Credentials.astro",
            "src/security/credentials.hcl",
            "src/security/secrets.hs",
        ]

        candidates = project_context_coverage.build_coverage_candidates(paths)
        members = {
            path
            for candidate in candidates
            for path in candidate["member_paths"]
        }

        self.assertEqual(
            members,
            {
                "build/tasks/release.py",
                "app/insurance/coverage/PolicyService.ts",
                "backend/insurance/coverage/PolicyService.ts",
                "docs/coverage/insurance.md",
                "docs/credentials.md",
                "lib/io/out/writer.rb",
                "modules/domain/target/TargetSelector.ts",
                "packages/insurance/coverage/Policy.ts",
                "services/insurance/coverage/PolicyService.ts",
                "services/coverage/main.go",
                "backend/target/main.go",
                "modules/out/writer.ts",
                "packages/coverage/index.ts",
                "client/coverage/Policy.ts",
                "src/domain/target/TargetSelector.java",
                "src/domain/secrets/SecretService.java",
                "src/insurance/coverage/PolicyService.java",
                "src/io/out/Writer.java",
                "src/main.py",
                "src/security/credentials/CredentialService.java",
                "src/security/credentials.proto",
                "src/security/JwtTokenService.java",
                "src/main/java/com/example/vendor/VendorService.java",
                "storefront/src/main/java/security/ApiKeyFilter.java",
                "src/security/secrets.tf",
                "src/security/token.sql",
                "docs/credentials.rst",
                "docs/security/credentials.txt",
                "docs/security/secrets.adoc",
                "coverage/__init__.py",
                "coverage/Coverage.java",
                "coverage/control.py",
                "coverage/index.ts",
                "coverage/report.go",
                "src/routes/secrets.svelte",
                "src/components/Credentials.astro",
                "src/security/credentials.hcl",
                "src/security/secrets.hs",
            },
        )

    def test_coverage_preserves_distinct_non_utf8_display_paths(self):
        paths = ["src/\\xff.py", "src/\udcff.py"]

        candidates = project_context_coverage.build_coverage_candidates(paths)
        members = [
            path
            for candidate in candidates
            for path in candidate["member_paths"]
        ]

        self.assertEqual(set(members), set(paths))
        self.assertEqual(len(members), 2)

    def test_coverage_paths_cannot_inject_plan_markers(self):
        marker_path = (
            "src/domain\n"
            f"{project_context_update.COVERAGE_START_MARKER}/service.py"
        )
        candidates = project_context_coverage.build_coverage_candidates(
            [marker_path]
        )
        public = project_context_coverage.public_coverage_candidates(candidates)

        self.assertNotIn(
            project_context_update.COVERAGE_START_MARKER,
            json.dumps(public),
        )
        self.assertNotIn("\n", public[0]["sample_paths"][0])

    def test_coverage_resolution_reason_cannot_inject_plan_markers(self):
        entry = {
            "id": "tree:src",
            "fingerprint": "0" * 64,
            "resolution": "ignored",
            "reason": (
                "literal text "
                f"{project_context_update.COVERAGE_START_MARKER} is not a marker line"
            ),
        }
        rendered = project_context_update.format_temp_plan(
            {
                "recommended_action": "review-repository-coverage",
                "coverage_resolutions": [entry],
            }
        )

        self.assertGreater(
            rendered.count(project_context_update.COVERAGE_START_MARKER), 1
        )
        self.assertEqual(
            project_context_update.parse_coverage_resolutions(rendered),
            [entry],
        )

    def test_newline_git_path_cannot_inject_plan_marker_lines(self):
        path = (
            "src/x\n"
            f"{project_context_update.COVERAGE_START_MARKER}\n"
            "y.py"
        )
        rendered = project_context_update.format_temp_plan(
            {
                "recommended_action": "review-unmapped-changes",
                "source_change_paths": [path],
                "unmapped_changes": [path],
                "coverage_resolutions": [],
            }
        )

        self.assertEqual(
            rendered.splitlines().count(
                project_context_update.COVERAGE_START_MARKER
            ),
            1,
        )
        self.assertIn("%0A%3C!-- project-context:coverage:start --%3E%0A", rendered)
        self.assertEqual(
            project_context_update.parse_unmapped_resolutions(rendered)[0]["path"],
            path,
        )
        self.assertEqual(
            project_context_update.parse_coverage_resolutions(rendered), []
        )

    def test_coverage_documented_requires_a_link_in_evidence_section(self):
        source = self.root / "src" / "payments" / "service.py"
        source.parent.mkdir(parents=True)
        source.write_text("def charge():\n    return True\n", encoding="utf-8")
        self.git("add", "src/payments/service.py")
        self.git("commit", "-m", "add payments")
        context = self.write_context()
        context.write_text(
            context.read_text(encoding="utf-8").replace(
                "## 검증 방법",
                "[Payment service](../src/payments/service.py)는 결제를 처리한다.\n\n"
                "## 검증 방법",
            ),
            encoding="utf-8",
        )

        plan = project_context_update.build_plan(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
        )
        payment = next(
            entry
            for entry in plan["coverage_resolutions"]
            if entry["id"] == "tree:src/payments"
        )

        self.assertEqual(payment["resolution"], "pending")

    def test_validator_uses_reviewed_commit_for_repository_coverage(self):
        self.write_context()
        self.record()
        documented_commit = self.git("rev-parse", "HEAD")
        script = self.root / "scripts" / "deploy.sh"
        script.parent.mkdir()
        script.write_text("#!/bin/sh\n", encoding="utf-8")
        self.git("add", "scripts/deploy.sh")
        self.git("commit", "-m", "add deployment script")

        code, messages, warnings = validate_project_context.validate(
            self.root, validate_project_context.DEFAULT_DOC
        )
        plan = project_context_update.build_plan(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
        )

        self.assertEqual(code, 0, (messages, warnings))
        self.assertEqual(
            json.loads(
                (self.root / project_context_update.DEFAULT_METADATA).read_text(
                    encoding="utf-8"
                )
            )["reviewed_commit"],
            documented_commit,
        )
        self.assertTrue(plan["coverage_review_required"])
        self.assertIn("review-repository-coverage", plan["required_actions"])
        self.assertIn(
            "tree:scripts",
            [candidate["id"] for candidate in plan["coverage_candidates"]],
        )

    def test_coverage_membership_change_requires_review_even_when_id_is_stable(self):
        self.write_context()
        self.record()
        (self.root / "extra.py").write_text("value = 1\n", encoding="utf-8")
        self.git("add", "extra.py")
        self.git("commit", "-m", "add root source")

        plan = project_context_update.build_plan(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
        )

        self.assertTrue(plan["coverage_review_required"])
        self.assertIn("review-repository-coverage", plan["required_actions"])
        with self.assertRaisesRegex(
            ValueError, "membership changed and requires review"
        ):
            project_context_update.record_metadata(
                self.root,
                project_context_update.DEFAULT_DOC,
                project_context_update.DEFAULT_METADATA,
                "update",
                True,
                project_context_update.docs_content_hash(
                    self.root,
                    project_context_update.discover_docs(
                        self.root, project_context_update.DEFAULT_DOC
                    ),
                ),
            )

    def test_v21_metadata_requires_coverage_backfill_without_schema_migration(self):
        self.write_context()
        self.record()
        metadata_path = self.root / project_context_update.DEFAULT_METADATA
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        metadata["generator_version"] = "21"
        metadata.pop("coverage_version")
        metadata.pop("coverage_resolutions")
        metadata_path.write_text(json.dumps(metadata), encoding="utf-8")

        plan = project_context_update.build_plan(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
        )

        self.assertFalse(plan["migration_required"])
        self.assertTrue(plan["coverage_review_required"])
        self.assertEqual(plan["recommended_action"], "review-repository-coverage")

    def test_record_rejects_uncovered_repository_candidate(self):
        self.write_context()
        script = self.root / "scripts" / "deploy.sh"
        script.parent.mkdir()
        script.write_text("#!/bin/sh\n", encoding="utf-8")
        self.git("add", "scripts/deploy.sh")
        self.git("commit", "-m", "add deployment script")

        with self.assertRaisesRegex(
            ValueError, "coverage candidate must be documented"
        ):
            self.record()

        self.assertFalse(
            (self.root / project_context_update.DEFAULT_METADATA).exists()
        )

    def test_record_reuses_valid_empty_coverage_for_zero_candidate_repo(self):
        self.git("rm", "README.md", "app.py")
        (self.root / "logo.png").write_bytes(b"\x89PNG\r\n\x1a\n")
        self.git("add", "logo.png")
        self.git("commit", "-m", "keep only binary project input")
        context = self.write_context()
        context.write_text(
            context.read_text(encoding="utf-8").replace(
                "- [README](../README.md)\n- [Entrypoint](../app.py)",
                "- [Logo](../logo.png)",
            ),
            encoding="utf-8",
        )
        initial = self.record()
        before_hash = initial["content_hash"]

        result = project_context_update.record_metadata(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
            "update",
            True,
            before_hash,
        )
        code, messages, warnings = validate_project_context.validate(
            self.root, validate_project_context.DEFAULT_DOC
        )

        self.assertEqual(initial["coverage_resolutions"], [])
        self.assertTrue(result["skipped"])
        self.assertEqual(code, 0, (messages, warnings))

    def test_validator_rejects_missing_coverage_metadata(self):
        self.write_context()
        self.record()
        metadata_path = self.root / project_context_update.DEFAULT_METADATA
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        metadata.pop("coverage_version")
        metadata.pop("coverage_resolutions")
        metadata_path.write_text(json.dumps(metadata), encoding="utf-8")

        code, messages, _ = validate_project_context.validate(
            self.root, validate_project_context.DEFAULT_DOC
        )

        self.assertEqual(code, 1)
        self.assertTrue(
            any("coverage_version must be" in message for message in messages)
        )
        self.assertTrue(
            any(
                "coverage_resolutions must be a list" in message
                for message in messages
            )
        )

    def test_validator_rejects_stale_page_hashes(self):
        self.write_context()
        self.record()
        metadata_path = self.root / project_context_update.DEFAULT_METADATA
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        metadata["doc_hashes"][project_context_update.DEFAULT_DOC] = "0" * 64
        metadata_path.write_text(json.dumps(metadata), encoding="utf-8")

        code, messages, _ = validate_project_context.validate(
            self.root, validate_project_context.DEFAULT_DOC
        )

        self.assertEqual(code, 1)
        self.assertTrue(any("doc_hashes do not match" in message for message in messages))

    def test_validator_rejects_stale_area_index_hashes(self):
        self.write_multi_context()
        project_context_update.sync_context_index(
            self.root, project_context_update.DEFAULT_DOC
        )
        self.record()
        metadata_path = self.root / project_context_update.DEFAULT_METADATA
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        index = metadata["indexes"][0]
        metadata["index_hashes"][index] = "0" * 64
        metadata_path.write_text(json.dumps(metadata), encoding="utf-8")

        code, messages, _ = validate_project_context.validate(
            self.root, validate_project_context.DEFAULT_DOC
        )

        self.assertEqual(code, 1)
        self.assertTrue(
            any("index_hashes do not match" in message for message in messages)
        )

    def test_validator_reports_broken_internal_link_as_error(self):
        context = self.write_context()
        self.record()
        context.write_text(
            context.read_text(encoding="utf-8").replace(
                "[Entrypoint](../app.py)", "[Entrypoint](../missing.py)"
            ),
            encoding="utf-8",
        )

        code, messages, _ = validate_project_context.validate(
            self.root, validate_project_context.DEFAULT_DOC
        )

        self.assertEqual(code, 1)
        self.assertTrue(any("broken link: ../missing.py" in message for message in messages))

    def test_validator_uses_head_for_source_link_existence(self):
        self.write_context()
        self.record()
        (self.root / "app.py").unlink()

        code, messages, warnings = validate_project_context.validate(
            self.root, validate_project_context.DEFAULT_DOC
        )

        self.assertEqual(code, 0, (messages, warnings))

    def test_validator_rejects_untracked_worktree_source_link(self):
        context = self.write_context()
        (self.root / "new.py").write_text("print('untracked')\n", encoding="utf-8")
        context.write_text(
            context.read_text(encoding="utf-8").replace(
                "[Entrypoint](../app.py)", "[Entrypoint](../new.py)"
            ),
            encoding="utf-8",
        )
        self.record()

        code, messages, _ = validate_project_context.validate(
            self.root, validate_project_context.DEFAULT_DOC
        )

        self.assertEqual(code, 1)
        self.assertTrue(any("broken link: ../new.py" in message for message in messages))

    def test_validator_uses_home_source_commit_for_source_link_existence(self):
        source_commit = self.git("rev-parse", "HEAD")
        context = self.write_context()
        (self.root / "new.py").write_text("print('new')\n", encoding="utf-8")
        self.git("add", "new.py")
        self.git("commit", "-m", "feat: add later source")
        context.write_text(
            context.read_text(encoding="utf-8").replace(
                "[Entrypoint](../app.py)", "[Entrypoint](../new.py)"
            ),
            encoding="utf-8",
        )
        project_context_update.record_metadata(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
            "update",
            False,
            None,
            coverage_resolutions=self.coverage_resolutions(source_commit),
            local_context_resolutions=[
                {
                    "path": project_context_update.DEFAULT_DOC,
                    "resolution": "reviewed",
                    "reason": "the fixture intentionally created this context home",
                }
            ],
            reviewed_commit_override=source_commit,
        )

        code, messages, _ = validate_project_context.validate(
            self.root, validate_project_context.DEFAULT_DOC
        )

        self.assertEqual(code, 1)
        self.assertTrue(any("broken link: ../new.py" in message for message in messages))

    def test_untracked_worktree_sources_are_ignored_without_collapsing_paths(self):
        self.write_context()
        new_source = self.root / "src" / "new.py"
        new_source.parent.mkdir()
        new_source.write_text("value = 1\n", encoding="utf-8")

        plan = project_context_update.build_plan(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
        )

        self.assertNotIn("src/new.py", plan["source_change_paths"])
        self.assertNotIn("src/", plan["source_change_paths"])
        self.assertIn("src/new.py", plan["ignored_worktree_source_paths"])
        self.assertIn(
            "docs/project-context.md", plan["generated_context_doc_changes"]
        )
        self.assertNotIn("docs/", plan["source_change_paths"])

    def test_dirty_agent_worktree_does_not_hide_committed_rule_change(self):
        self.write_context()
        self.record_and_commit_context("docs: add project context")
        agent_path = self.root / "AGENTS.md"
        baseline_agent = agent_path.read_text(encoding="utf-8")
        agent_path.write_text(
            f"{baseline_agent.rstrip()}\n\n커밋된 추가 규칙이다.\n",
            encoding="utf-8",
        )
        self.git("add", "AGENTS.md")
        self.git("commit", "-m", "docs: add agent rule")
        agent_path.write_text(baseline_agent, encoding="utf-8")

        plan = project_context_update.build_plan(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
        )

        self.assertIn("AGENTS.md", plan["source_change_paths"])
        self.assertIn("AGENTS.md", plan["ignored_worktree_source_paths"])

    def test_context_only_commit_does_not_make_plan_stale(self):
        self.write_context()
        self.record()
        self.git("add", "AGENTS.md", "docs")
        self.git("commit", "-m", "docs: add project context")
        before_hash = project_context_update.docs_content_hash(
            self.root,
            project_context_update.discover_docs(
                self.root, project_context_update.DEFAULT_DOC
            ),
        )
        record_result = project_context_update.record_metadata(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
            "update",
            True,
            before_hash,
        )

        plan = project_context_update.build_plan(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
        )
        code, messages, warnings = validate_project_context.validate(
            self.root, validate_project_context.DEFAULT_DOC
        )

        self.assertEqual(plan["recommended_action"], "no-op")
        self.assertEqual(plan["required_actions"], ["no-op"])
        self.assertFalse(plan["structure_review_required"])
        self.assertEqual(plan["structure_issues"], [])
        self.assertEqual(plan["source_change_paths"], [])
        self.assertTrue(record_result["skipped"])
        self.assertEqual(code, 0, (messages, warnings))
        self.assertFalse(any("stale" in warning for warning in warnings))

    def test_source_change_maps_to_linked_document_and_noop_record_skips(self):
        self.write_context()
        metadata = self.record()
        before_hash = project_context_update.docs_content_hash(
            self.root, project_context_update.discover_docs(self.root, project_context_update.DEFAULT_DOC)
        )
        skipped = project_context_update.record_metadata(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
            "update",
            True,
            before_hash,
        )
        (self.root / "app.py").write_text("print('changed')\n", encoding="utf-8")
        self.git("add", "app.py")
        self.git("commit", "-m", "change committed source")
        plan = project_context_update.build_plan(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
        )

        self.assertTrue(skipped["skipped"])
        self.assertEqual(
            json.loads(
                (self.root / project_context_update.DEFAULT_METADATA).read_text(
                    encoding="utf-8"
                )
            )["updated_at"],
            metadata["updated_at"],
        )
        self.assertEqual(
            plan["affected_docs"], {"docs/project-context.md": ["app.py"]}
        )

    def test_reviewed_commit_advances_without_document_changes(self):
        self.write_context()
        initial_metadata = self.record()
        self.git("add", "AGENTS.md", "docs")
        self.git("commit", "-m", "docs: add project context")
        (self.root / "internal.txt").write_text("reviewed\n", encoding="utf-8")
        self.git("add", "internal.txt")
        self.git("commit", "-m", "add internal source")
        current_head = self.git("rev-parse", "HEAD")
        before_hash = project_context_update.docs_content_hash(
            self.root,
            project_context_update.discover_docs(
                self.root, project_context_update.DEFAULT_DOC
            ),
        )

        result = project_context_update.record_metadata(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
            "update",
            True,
            before_hash,
            coverage_resolutions=self.coverage_resolutions(),
        )
        persisted = json.loads(
            (self.root / project_context_update.DEFAULT_METADATA).read_text(
                encoding="utf-8"
            )
        )
        plan = project_context_update.build_plan(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
        )
        code, messages, warnings = validate_project_context.validate(
            self.root, validate_project_context.DEFAULT_DOC
        )

        self.assertTrue(result["review_only"])
        self.assertEqual(persisted["source_commit"], initial_metadata["source_commit"])
        self.assertEqual(persisted["reviewed_commit"], current_head)
        self.assertEqual(plan["recommended_action"], "no-op")
        self.assertEqual(code, 0, (messages, warnings))

    def test_dirty_source_is_ignored_by_committed_plan(self):
        self.write_context()
        initial_metadata = self.record()
        before_hash = project_context_update.docs_content_hash(
            self.root,
            project_context_update.discover_docs(
                self.root, project_context_update.DEFAULT_DOC
            ),
        )
        (self.root / "app.py").write_text("print('dirty')\n", encoding="utf-8")

        result = project_context_update.record_metadata(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
            "update",
            True,
            before_hash,
        )
        persisted = json.loads(
            (self.root / project_context_update.DEFAULT_METADATA).read_text(
                encoding="utf-8"
            )
        )
        plan = project_context_update.build_plan(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
        )

        self.assertTrue(result["skipped"])
        self.assertEqual(
            persisted["reviewed_commit"], initial_metadata["reviewed_commit"]
        )
        self.assertEqual(plan["affected_docs"], {})
        self.assertEqual(plan["source_change_paths"], [])
        self.assertEqual(plan["ignored_worktree_source_paths"], ["app.py"])

    def test_plan_uses_all_committed_changes_but_ignores_worktree_overlay(self):
        self.write_context()
        self.record_and_commit_context("docs: add project context")
        (self.root / "app.py").write_text("print('committed')\n", encoding="utf-8")
        self.git("add", "app.py")
        self.git("commit", "-m", "change committed behavior")
        (self.root / "app.py").write_text("print('dirty')\n", encoding="utf-8")

        plan = project_context_update.build_plan(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
        )

        self.assertEqual(plan["source_change_paths"], ["app.py"])
        self.assertEqual(
            plan["affected_docs"], {"docs/project-context.md": ["app.py"]}
        )
        self.assertEqual(plan["ignored_worktree_source_paths"], ["app.py"])

    def test_record_allows_changed_docs_while_ignoring_dirty_source(self):
        context = self.write_context()
        self.record()
        metadata_path = self.root / project_context_update.DEFAULT_METADATA
        original_metadata = metadata_path.read_bytes()
        context.write_text(
            context.read_text(encoding="utf-8").replace(
                "작은 Python 프로젝트다.", "변경된 Python 프로젝트다."
            ),
            encoding="utf-8",
        )
        (self.root / "app.py").write_text("print('dirty')\n", encoding="utf-8")
        fresh_hash = project_context_update.docs_content_hash(
            self.root,
            project_context_update.discover_docs(
                self.root, project_context_update.DEFAULT_DOC
            ),
        )

        result = project_context_update.record_metadata(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
            "update",
            True,
            fresh_hash,
            local_context_resolutions=[
                {
                    "path": project_context_update.DEFAULT_DOC,
                    "resolution": "reviewed",
                    "reason": "the local context edit is intentional",
                }
            ],
        )
        persisted = json.loads(metadata_path.read_text(encoding="utf-8"))
        code, messages, warnings = validate_project_context.validate(
            self.root, validate_project_context.DEFAULT_DOC
        )

        self.assertNotEqual(metadata_path.read_bytes(), original_metadata)
        self.assertEqual(result["source_commit"], self.git("rev-parse", "HEAD"))
        self.assertEqual(persisted["reviewed_commit"], self.git("rev-parse", "HEAD"))
        self.assertEqual((self.root / "app.py").read_text(encoding="utf-8"), "print('dirty')\n")
        self.assertEqual(code, 0, (messages, warnings))

    def test_finalize_allows_changed_docs_while_ignoring_dirty_source(self):
        context = self.write_context()
        self.record_and_commit_context("docs: add project context")
        before_hash = project_context_update.docs_content_hash(
            self.root,
            project_context_update.discover_docs(
                self.root, project_context_update.DEFAULT_DOC
            ),
        )
        metadata_path = self.root / project_context_update.DEFAULT_METADATA
        previous_source_commit = json.loads(
            metadata_path.read_text(encoding="utf-8")
        )["source_commit"]
        current_head = self.git("rev-parse", "HEAD")
        (self.root / "app.py").write_text("print('dirty')\n", encoding="utf-8")
        context.write_text(
            context.read_text(encoding="utf-8")
            .replace(
                f"source_commit: {previous_source_commit}",
                f"source_commit: {current_head}",
            )
            .replace(
                "프로그램이 인사 문구를 출력한다.",
                "프로그램 실행 흐름을 명시한다.",
            ),
            encoding="utf-8",
        )

        result = project_context_update.finalize_context(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
            "update",
            True,
            before_hash,
            source_commit=self.git("rev-parse", "HEAD"),
        )
        persisted = json.loads(metadata_path.read_text(encoding="utf-8"))

        self.assertTrue(result["finalized"])
        self.assertEqual(persisted["source_commit"], current_head)
        self.assertEqual((self.root / "app.py").read_text(encoding="utf-8"), "print('dirty')\n")

    def test_metadata_less_finalize_uses_head_while_source_is_dirty(self):
        project_context_update.write_temp_plan(
            self.root,
            project_context_update.DEFAULT_TEMP_PLAN,
            project_context_update.build_plan(
                self.root,
                project_context_update.DEFAULT_DOC,
                project_context_update.DEFAULT_METADATA,
            ),
        )
        self.write_context()
        metadata_path = self.root / project_context_update.DEFAULT_METADATA
        (self.root / "app.py").write_text("print('dirty')\n", encoding="utf-8")
        fresh_hash = project_context_update.docs_content_hash(
            self.root,
            project_context_update.discover_docs(
                self.root, project_context_update.DEFAULT_DOC
            ),
        )

        result = project_context_update.finalize_context(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
            "init",
            True,
            fresh_hash,
            source_commit=self.git("rev-parse", "HEAD"),
        )
        persisted = json.loads(metadata_path.read_text(encoding="utf-8"))

        self.assertTrue(result["finalized"])
        self.assertEqual(persisted["source_commit"], self.git("rev-parse", "HEAD"))
        self.assertEqual((self.root / "app.py").read_text(encoding="utf-8"), "print('dirty')\n")

    def test_finalize_rejects_head_change_after_source_commit_is_pinned(self):
        source_commit = self.git("rev-parse", "HEAD")
        before_hash = project_context_update.docs_content_hash(
            self.root,
            project_context_update.discover_docs(
                self.root, project_context_update.DEFAULT_DOC
            ),
        )
        project_context_update.write_temp_plan(
            self.root,
            project_context_update.DEFAULT_TEMP_PLAN,
            project_context_update.build_plan(
                self.root,
                project_context_update.DEFAULT_DOC,
                project_context_update.DEFAULT_METADATA,
            ),
        )
        self.write_context()
        original_build_plan = project_context_update.build_plan

        def build_plan_and_advance_head(*args, **kwargs):
            plan = original_build_plan(*args, **kwargs)
            (self.root / "race.py").write_text("print('race')\n", encoding="utf-8")
            self.git("add", "race.py")
            self.git("commit", "-m", "feat: advance head during finalize")
            return plan

        with mock.patch.object(
            project_context_update,
            "build_plan",
            side_effect=build_plan_and_advance_head,
        ):
            with self.assertRaisesRegex(ValueError, "HEAD changed.*snapshot"):
                project_context_update.finalize_context(
                    self.root,
                    project_context_update.DEFAULT_DOC,
                    project_context_update.DEFAULT_METADATA,
                    "init",
                    True,
                    before_hash,
                    source_commit=source_commit,
                )

        self.assertFalse(
            (self.root / project_context_update.DEFAULT_METADATA).exists()
        )

    def test_finalize_allows_local_only_project_context_ignored_by_git(self):
        gitignore = self.root / ".gitignore"
        gitignore.write_text("/docs/project-context.md\n/docs/project-context/\n", encoding="utf-8")
        self.git("add", ".gitignore")
        self.git("commit", "-m", "ignore docs")
        project_context_update.write_temp_plan(
            self.root,
            project_context_update.DEFAULT_TEMP_PLAN,
            project_context_update.build_plan(
                self.root,
                project_context_update.DEFAULT_DOC,
                project_context_update.DEFAULT_METADATA,
            ),
        )
        self.write_context()
        metadata_path = self.root / project_context_update.DEFAULT_METADATA
        (self.root / "app.py").write_text("print('dirty')\n", encoding="utf-8")
        fresh_hash = project_context_update.docs_content_hash(
            self.root,
            project_context_update.discover_docs(
                self.root, project_context_update.DEFAULT_DOC
            ),
        )

        result = project_context_update.finalize_context(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
            "init",
            True,
            fresh_hash,
            source_commit=self.git("rev-parse", "HEAD"),
        )
        code, messages, warnings = validate_project_context.validate(
            self.root, validate_project_context.DEFAULT_DOC
        )

        self.assertTrue(result["finalized"])
        self.assertTrue(metadata_path.is_file())
        self.assertEqual(code, 0, messages)
        self.assertTrue(any("local-only" in warning for warning in warnings))
        self.assertEqual(
            gitignore.read_text(encoding="utf-8"),
            "/docs/project-context.md\n/docs/project-context/\n",
        )

    def test_metadata_less_plan_flags_existing_local_concepts(self):
        self.commit_files({".gitignore": "docs/\n"}, "ignore local context")
        self.write_multi_context()

        plan = project_context_update.build_plan(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
        )

        self.assertEqual(
            set(plan["local_only_context_drift"]),
            {
                "docs/project-context.md",
                "docs/project-context/architecture/index.md",
                "docs/project-context/architecture/overview.md",
                "docs/project-context/workflows/index.md",
                "docs/project-context/workflows/overview.md",
            },
        )
        self.assertIn("review-local-only-context-drift", plan["required_actions"])

    def test_metadata_less_init_accepts_context_created_after_plan(self):
        self.commit_files({".gitignore": "docs/\n"}, "ignore local context")
        initial_plan = project_context_update.build_plan(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
        )
        plan_path = project_context_update.write_temp_plan(
            self.root, project_context_update.DEFAULT_TEMP_PLAN, initial_plan
        )
        self.write_multi_context()
        current_plan = project_context_update.build_plan(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
        )

        self.assertTrue(current_plan["local_only_context_drift"])
        resolutions = project_context_update.resolve_local_context_drift(
            current_plan, plan_path.read_text(encoding="utf-8")
        )
        self.assertEqual(
            {entry["path"] for entry in resolutions},
            {
                "docs/project-context.md",
                "docs/project-context/architecture/index.md",
                "docs/project-context/architecture/overview.md",
                "docs/project-context/workflows/index.md",
                "docs/project-context/workflows/overview.md",
            },
        )
        self.assertTrue(
            all(entry["resolution"] == "reviewed" for entry in resolutions)
        )

    def test_invalid_metadata_file_does_not_enable_metadata_less_init(self):
        self.commit_files({".gitignore": "docs/\n"}, "ignore local context")
        self.write_context()
        metadata_path = self.root / project_context_update.DEFAULT_METADATA
        metadata_path.parent.mkdir(parents=True)

        for payload in ("{}\n", "not-json\n"):
            with self.subTest(payload=payload.strip()):
                metadata_path.write_text(payload, encoding="utf-8")
                plan = project_context_update.build_plan(
                    self.root,
                    project_context_update.DEFAULT_DOC,
                    project_context_update.DEFAULT_METADATA,
                )
                plan_path = project_context_update.write_temp_plan(
                    self.root,
                    project_context_update.DEFAULT_TEMP_PLAN,
                    plan,
                )
                foreign = self.root / "docs/project-context/foreign/overview.md"
                foreign.parent.mkdir(parents=True, exist_ok=True)
                foreign.write_text("# Foreign context\n", encoding="utf-8")
                current_plan = project_context_update.build_plan(
                    self.root,
                    project_context_update.DEFAULT_DOC,
                    project_context_update.DEFAULT_METADATA,
                )

                self.assertTrue(plan["metadata_present"])
                self.assertIn(
                    "docs/project-context.md",
                    plan["local_only_context_drift"],
                )
                with self.assertRaisesRegex(ValueError, "must be reviewed or removed"):
                    project_context_update.resolve_local_context_drift(
                        current_plan, plan_path.read_text(encoding="utf-8")
                    )

                foreign.unlink()
                plan_path.unlink()

    def test_metadata_less_plan_rejects_removed_baseline_entry(self):
        self.commit_files({".gitignore": "docs/\n"}, "ignore local context")
        self.write_multi_context()
        plan_path = project_context_update.write_temp_plan(
            self.root,
            project_context_update.DEFAULT_TEMP_PLAN,
            project_context_update.build_plan(
                self.root,
                project_context_update.DEFAULT_DOC,
                project_context_update.DEFAULT_METADATA,
            ),
        )
        markdown = plan_path.read_text(encoding="utf-8")
        entries = project_context_update.parse_local_context_resolutions(markdown)
        entries.pop()
        start = markdown.index(project_context_update.LOCAL_CONTEXT_START_MARKER)
        end = (
            markdown.index(project_context_update.LOCAL_CONTEXT_END_MARKER)
            + len(project_context_update.LOCAL_CONTEXT_END_MARKER)
        )
        replacement = "\n".join(
            [
                project_context_update.LOCAL_CONTEXT_START_MARKER,
                "```json",
                *project_context_update.safe_json_dumps(entries).splitlines(),
                "```",
                project_context_update.LOCAL_CONTEXT_END_MARKER,
            ]
        )
        plan_path.write_text(
            markdown[:start] + replacement + markdown[end:], encoding="utf-8"
        )
        current_plan = project_context_update.build_plan(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
        )

        with self.assertRaisesRegex(ValueError, "baseline was altered"):
            project_context_update.resolve_local_context_drift(
                current_plan, plan_path.read_text(encoding="utf-8")
            )

    def test_update_plan_rejects_metadata_presence_tampering(self):
        self.write_context()
        self.record()
        plan_path = project_context_update.write_temp_plan(
            self.root,
            project_context_update.DEFAULT_TEMP_PLAN,
            project_context_update.build_plan(
                self.root,
                project_context_update.DEFAULT_DOC,
                project_context_update.DEFAULT_METADATA,
            ),
        )
        tampered_plan = plan_path.read_text(encoding="utf-8").replace(
            "- metadata_present: true",
            "- metadata_present: false",
        )
        current_plan = project_context_update.build_plan(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
        )

        with self.assertRaisesRegex(ValueError, "baseline changed"):
            project_context_update.resolve_local_context_drift(
                current_plan, tampered_plan
            )

    def test_update_plan_does_not_become_init_when_metadata_is_removed(self):
        self.write_context()
        self.record()
        plan_path = project_context_update.write_temp_plan(
            self.root,
            project_context_update.DEFAULT_TEMP_PLAN,
            project_context_update.build_plan(
                self.root,
                project_context_update.DEFAULT_DOC,
                project_context_update.DEFAULT_METADATA,
            ),
        )
        (self.root / project_context_update.DEFAULT_METADATA).unlink()
        foreign = self.root / "docs/project-context/foreign/overview.md"
        foreign.parent.mkdir(parents=True)
        foreign.write_text("# Foreign context\n", encoding="utf-8")
        current_plan = project_context_update.build_plan(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
        )

        with self.assertRaisesRegex(ValueError, "baseline changed"):
            project_context_update.resolve_local_context_drift(
                current_plan, plan_path.read_text(encoding="utf-8")
            )

    def test_init_plan_rejects_metadata_created_by_another_run(self):
        plan_path = project_context_update.write_temp_plan(
            self.root,
            project_context_update.DEFAULT_TEMP_PLAN,
            project_context_update.build_plan(
                self.root,
                project_context_update.DEFAULT_DOC,
                project_context_update.DEFAULT_METADATA,
            ),
        )
        self.write_context()
        self.record()
        current_plan = project_context_update.build_plan(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
        )

        with self.assertRaisesRegex(ValueError, "baseline changed"):
            project_context_update.resolve_local_context_drift(
                current_plan, plan_path.read_text(encoding="utf-8")
            )

    def test_finalize_does_not_auto_adopt_unrecorded_local_only_context_page(self):
        self.write_context()
        self.record()
        metadata_path = self.root / project_context_update.DEFAULT_METADATA
        original_metadata = metadata_path.read_bytes()
        gitignore = self.root / ".gitignore"
        gitignore.write_text("/docs/project-context/\n", encoding="utf-8")
        self.git("add", ".gitignore")
        self.git("commit", "-m", "ignore local context pages")
        foreign_page = self.root / "docs/project-context/foreign/overview.md"
        foreign_page.parent.mkdir(parents=True)
        foreign_page.write_text(
            """---
type: domain
title: Foreign branch policy
description: 다른 브랜치에서 남은 정책
read_when: 브랜치 정책을 변경할 때
---

# Foreign branch policy

이 문서는 다른 브랜치에서 남은 로컬 전용 문서를 재현한다.

## 근거

- [Entrypoint](../../../app.py)
""",
            encoding="utf-8",
        )

        plan = project_context_update.build_plan(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
        )

        self.assertEqual(
            plan["local_only_context_drift"],
            ["docs/project-context/foreign/overview.md"],
        )
        self.assertIn("review-local-only-context-drift", plan["required_actions"])
        plan_path = project_context_update.write_temp_plan(
            self.root, project_context_update.DEFAULT_TEMP_PLAN, plan
        )

        with self.assertRaisesRegex(
            ValueError, "local-only context page must be reviewed or removed"
        ):
            project_context_update.finalize_context(
                self.root,
                project_context_update.DEFAULT_DOC,
                project_context_update.DEFAULT_METADATA,
                "update",
                True,
                project_context_update.docs_content_hash(
                    self.root,
                    project_context_update.discover_docs(
                        self.root, project_context_update.DEFAULT_DOC
                    ),
                ),
                source_commit=self.git("rev-parse", "HEAD"),
            )

        self.assertEqual(metadata_path.read_bytes(), original_metadata)
        self.assertTrue(plan_path.exists())

    def test_plan_flags_nonignored_untracked_context_page(self):
        self.write_context()
        self.record()
        page = self.root / "docs/project-context/architecture/foreign.md"
        page.parent.mkdir(parents=True)
        page.write_text(
            """---
type: domain
title: Untracked policy
description: metadata 밖의 미추적 정책
read_when: 정책 문서를 변경할 때
---

# Untracked policy

metadata에 기록되지 않은 문서다.

## 근거

- [Entrypoint](../../../app.py)
""",
            encoding="utf-8",
        )

        plan = project_context_update.build_plan(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
        )

        self.assertEqual(
            plan["local_only_context_drift"],
            ["docs/project-context/architecture/foreign.md"],
        )

    def test_plan_flags_changed_same_path_ignored_context_page(self):
        gitignore = self.root / ".gitignore"
        gitignore.write_text("/docs/project-context.md\n/docs/project-context/\n", encoding="utf-8")
        self.git("add", ".gitignore")
        self.git("commit", "-m", "ignore local context")
        self.write_multi_context()
        project_context_update.sync_context_index(
            self.root, project_context_update.DEFAULT_DOC
        )
        self.record()
        page_rel = "docs/project-context/architecture/overview.md"
        page = self.root / page_rel
        page.write_text(
            page.read_text(encoding="utf-8").replace(
                "모듈 구조와 진입점 상세", "이전 브랜치의 모듈 경계"
            ),
            encoding="utf-8",
        )
        original_metadata = (
            self.root / project_context_update.DEFAULT_METADATA
        ).read_bytes()

        plan = project_context_update.build_plan(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
        )

        self.assertIn(page_rel, plan["changed_context_pages"])
        self.assertIn(page_rel, plan["local_only_context_drift"])
        with self.assertRaisesRegex(
            ValueError, "local-only context page must be reviewed or removed"
        ):
            project_context_update.record_metadata(
                self.root,
                project_context_update.DEFAULT_DOC,
                project_context_update.DEFAULT_METADATA,
                "update",
                False,
                None,
                coverage_resolutions=self.coverage_resolutions(),
            )
        self.assertEqual(
            (self.root / project_context_update.DEFAULT_METADATA).read_bytes(),
            original_metadata,
        )

    def test_plan_flags_changed_same_path_ignored_area_index(self):
        gitignore = self.root / ".gitignore"
        gitignore.write_text(
            "/docs/project-context.md\n/docs/project-context/\n",
            encoding="utf-8",
        )
        self.git("add", ".gitignore")
        self.git("commit", "-m", "ignore local context")
        self.write_multi_context()
        project_context_update.sync_context_index(
            self.root, project_context_update.DEFAULT_DOC
        )
        self.record()
        index_rel = "docs/project-context/architecture/index.md"
        index = self.root / index_rel
        index.write_text(
            index.read_text(encoding="utf-8")
            + "\n이전 브랜치의 정책을 계속 적용한다.\n",
            encoding="utf-8",
        )
        original_metadata = (
            self.root / project_context_update.DEFAULT_METADATA
        ).read_bytes()

        plan = project_context_update.build_plan(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
        )

        self.assertIn(index_rel, plan["changed_context_indexes"])
        self.assertIn(index_rel, plan["local_only_context_drift"])
        with self.assertRaisesRegex(
            ValueError, "local-only context page must be reviewed or removed"
        ):
            project_context_update.record_metadata(
                self.root,
                project_context_update.DEFAULT_DOC,
                project_context_update.DEFAULT_METADATA,
                "update",
                False,
                None,
                coverage_resolutions=self.coverage_resolutions(),
            )
        self.assertEqual(
            (self.root / project_context_update.DEFAULT_METADATA).read_bytes(),
            original_metadata,
        )

    def test_missing_page_hash_requires_local_context_review(self):
        gitignore = self.root / ".gitignore"
        gitignore.write_text(
            "/docs/project-context.md\n/docs/project-context/\n",
            encoding="utf-8",
        )
        self.git("add", ".gitignore")
        self.git("commit", "-m", "ignore local context")
        self.write_multi_context()
        project_context_update.sync_context_index(
            self.root, project_context_update.DEFAULT_DOC
        )
        self.record()
        page_rel = "docs/project-context/architecture/overview.md"
        metadata_path = self.root / project_context_update.DEFAULT_METADATA
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        metadata["doc_hashes"].pop(page_rel)
        metadata_path.write_text(json.dumps(metadata), encoding="utf-8")
        page = self.root / page_rel
        page.write_text(
            page.read_text(encoding="utf-8")
            + "\n이전 브랜치의 정책을 계속 적용한다.\n",
            encoding="utf-8",
        )

        plan = project_context_update.build_plan(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
        )

        self.assertIn(page_rel, plan["local_only_context_drift"])
        with self.assertRaisesRegex(
            ValueError, "local-only context page must be reviewed or removed"
        ):
            project_context_update.record_metadata(
                self.root,
                project_context_update.DEFAULT_DOC,
                project_context_update.DEFAULT_METADATA,
                "update",
                False,
                None,
                coverage_resolutions=self.coverage_resolutions(),
            )

    def test_finalize_creates_new_area_index_after_concept_review(self):
        gitignore = self.root / ".gitignore"
        gitignore.write_text(
            "/docs/project-context.md\n/docs/project-context/\n",
            encoding="utf-8",
        )
        self.git("add", ".gitignore")
        self.git("commit", "-m", "ignore local context")
        self.write_multi_context()
        project_context_update.sync_context_index(
            self.root, project_context_update.DEFAULT_DOC
        )
        initial_metadata = self.record()
        concept_rel = "docs/project-context/domains/orders.md"
        concept = self.root / concept_rel
        concept.parent.mkdir()
        concept.write_text(
            """---
type: domain
title: Orders
description: 주문 처리 경계와 검증 지점
read_when: 주문 처리 동작을 변경할 때
---

# Orders

주문 처리의 책임과 변경 검토 지점을 설명한다.

## 근거

- [Entrypoint](../../../app.py)
""",
            encoding="utf-8",
        )
        plan = project_context_update.build_plan(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
        )
        plan_path = project_context_update.write_temp_plan(
            self.root, project_context_update.DEFAULT_TEMP_PLAN, plan
        )
        self.review_local_context_plan(plan_path)

        result = project_context_update.finalize_context(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
            "update",
            True,
            initial_metadata["content_hash"],
            source_commit=self.git("rev-parse", "HEAD"),
        )
        index_rel = "docs/project-context/domains/index.md"
        metadata = json.loads(
            (self.root / project_context_update.DEFAULT_METADATA).read_text(
                encoding="utf-8"
            )
        )
        code, messages, warnings = validate_project_context.validate(
            self.root, validate_project_context.DEFAULT_DOC
        )

        self.assertTrue(result["finalized"])
        self.assertIn(index_rel, result["sync"]["created_indexes"])
        self.assertTrue((self.root / index_rel).is_file())
        self.assertIn(index_rel, metadata["index_hashes"])
        self.assertFalse(plan_path.exists())
        self.assertEqual(code, 0, (messages, warnings))

    def test_finalize_allows_local_only_ignored_agent_entrypoint(self):
        gitignore = self.root / ".gitignore"
        gitignore.write_text("/AGENTS.md\n", encoding="utf-8")
        self.git("add", ".gitignore")
        self.git("commit", "-m", "ignore agent entrypoint")
        project_context_update.write_temp_plan(
            self.root,
            project_context_update.DEFAULT_TEMP_PLAN,
            project_context_update.build_plan(
                self.root,
                project_context_update.DEFAULT_DOC,
                project_context_update.DEFAULT_METADATA,
            ),
        )
        self.write_context()
        metadata_path = self.root / project_context_update.DEFAULT_METADATA
        fresh_hash = project_context_update.docs_content_hash(
            self.root,
            project_context_update.discover_docs(
                self.root, project_context_update.DEFAULT_DOC
            ),
        )

        result = project_context_update.finalize_context(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
            "init",
            True,
            fresh_hash,
            source_commit=self.git("rev-parse", "HEAD"),
        )
        code, messages, warnings = validate_project_context.validate(
            self.root, validate_project_context.DEFAULT_DOC
        )

        self.assertTrue(result["finalized"])
        self.assertTrue(metadata_path.is_file())
        self.assertEqual(code, 0, messages)
        self.assertTrue(any("AGENTS.md" in warning for warning in warnings))
        self.assertEqual(gitignore.read_text(encoding="utf-8"), "/AGENTS.md\n")

    def test_record_allows_local_only_project_context_ignored_by_git(self):
        (self.root / ".gitignore").write_text("docs/\n", encoding="utf-8")
        self.git("add", ".gitignore")
        self.git("commit", "-m", "ignore docs")
        self.write_context()

        result = self.record()

        self.assertEqual(result["source_commit"], self.git("rev-parse", "HEAD"))
        self.assertTrue(
            (self.root / project_context_update.DEFAULT_METADATA).is_file()
        )

    def test_record_cli_uses_head_while_source_worktree_is_dirty(self):
        context = self.write_context()
        self.record_and_commit_context("docs: add project context")
        before_hash = project_context_update.docs_content_hash(
            self.root,
            project_context_update.discover_docs(
                self.root, project_context_update.DEFAULT_DOC
            ),
        )
        metadata_path = self.root / project_context_update.DEFAULT_METADATA
        previous_source_commit = json.loads(
            metadata_path.read_text(encoding="utf-8")
        )["source_commit"]
        current_head = self.git("rev-parse", "HEAD")
        (self.root / "app.py").write_text("print('dirty')\n", encoding="utf-8")
        context.write_text(
            context.read_text(encoding="utf-8")
            .replace(
                f"source_commit: {previous_source_commit}",
                f"source_commit: {current_head}",
            )
            .replace(
                "프로그램이 인사 문구를 출력한다.",
                "프로그램 실행 흐름을 명시한다.",
            ),
            encoding="utf-8",
        )

        completed = self.run_script(
            "project_context_update.py",
            "record",
            self.root,
            "--mode",
            "update",
            "--if-changed",
            "--before-hash",
            before_hash,
        )

        self.assertEqual(completed.returncode, 0, completed.stderr)
        persisted = json.loads(metadata_path.read_text(encoding="utf-8"))
        self.assertEqual(persisted["source_commit"], current_head)
        self.assertEqual((self.root / "app.py").read_text(encoding="utf-8"), "print('dirty')\n")

    def test_write_plan_reports_ignored_dirty_source_without_using_it(self):
        self.write_context()
        (self.root / "app.py").write_text("print('dirty')\n", encoding="utf-8")

        completed = self.run_script(
            "project_context_update.py",
            "write-plan",
            self.root,
            "--json",
        )

        self.assertEqual(completed.returncode, 0, completed.stderr)
        payload = json.loads(completed.stdout)
        self.assertEqual(payload["source_change_paths"], [])
        self.assertEqual(payload["ignored_worktree_source_paths"], ["app.py"])
        self.assertTrue((self.root / project_context_update.DEFAULT_TEMP_PLAN).is_file())

    def test_dirty_agent_marker_only_change_uses_head_baseline(self):
        self.write_context()
        self.record_and_commit_context("docs: add project context")
        agent_path = self.root / "AGENTS.md"
        agent_path.write_text(
            f"# User Rule\n\n{agent_path.read_text(encoding='utf-8')}",
            encoding="utf-8",
        )
        self.git("add", "AGENTS.md")
        self.git("commit", "-m", "docs: add user agent rule")
        agent_path.write_text(
            agent_path.read_text(encoding="utf-8").replace(
                "모든 개념 문서를 미리 읽지 않는다.",
                "각 개념 문서를 미리 읽지 않는다.",
            ),
            encoding="utf-8",
        )

        plan = project_context_update.build_plan(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
        )

        self.assertIn("AGENTS.md", plan["source_change_paths"])
        self.assertNotIn("AGENTS.md", plan["ignored_worktree_source_paths"])

    def test_legacy_metadata_backfills_reviewed_commit(self):
        self.write_context()
        self.record()
        metadata_path = self.root / project_context_update.DEFAULT_METADATA
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        metadata.pop("reviewed_commit")
        metadata["generator_version"] = "18"
        metadata_path.write_text(json.dumps(metadata), encoding="utf-8")
        before_hash = project_context_update.docs_content_hash(
            self.root,
            project_context_update.discover_docs(
                self.root, project_context_update.DEFAULT_DOC
            ),
        )

        result = project_context_update.record_metadata(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
            "update",
            True,
            before_hash,
            coverage_resolutions=self.coverage_resolutions(
                ignore_previous=True
            ),
        )
        persisted = json.loads(metadata_path.read_text(encoding="utf-8"))
        code, messages, warnings = validate_project_context.validate(
            self.root, validate_project_context.DEFAULT_DOC
        )

        self.assertTrue(result["review_only"])
        self.assertEqual(persisted["reviewed_commit"], self.git("rev-parse", "HEAD"))
        self.assertEqual(
            persisted["generator_version"], project_context_update.GENERATOR_VERSION
        )
        self.assertEqual(code, 0, (messages, warnings))

    def test_invalid_reviewed_commit_fails_validation_and_planner_falls_back(self):
        self.write_context()
        self.record()
        metadata_path = self.root / project_context_update.DEFAULT_METADATA
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        metadata["reviewed_commit"] = "deadbeef"
        metadata_path.write_text(json.dumps(metadata), encoding="utf-8")

        plan = project_context_update.build_plan(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
        )
        code, messages, warnings = validate_project_context.validate(
            self.root, validate_project_context.DEFAULT_DOC
        )

        self.assertEqual(plan["previous_commit_source"], "docs/project-context/.metadata.json#source_commit")
        self.assertEqual(code, 1)
        self.assertTrue(any("reviewed_commit does not exist" in message for message in messages))

    def test_divergent_reviewed_commit_fails_validation_and_planner_falls_back(self):
        self.write_context()
        self.record()
        current_branch = self.git("branch", "--show-current")
        self.git("checkout", "-b", "divergent-review")
        (self.root / "README.md").write_text("# Divergent fixture\n", encoding="utf-8")
        self.git("add", "README.md")
        self.git("commit", "-m", "divergent fixture")
        divergent_commit = self.git("rev-parse", "HEAD")
        self.git("checkout", current_branch)

        metadata_path = self.root / project_context_update.DEFAULT_METADATA
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        metadata["reviewed_commit"] = divergent_commit
        metadata_path.write_text(json.dumps(metadata), encoding="utf-8")

        plan = project_context_update.build_plan(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
        )
        code, messages, _ = validate_project_context.validate(
            self.root, validate_project_context.DEFAULT_DOC
        )

        self.assertEqual(plan["previous_commit_source"], "docs/project-context/.metadata.json#source_commit")
        self.assertEqual(code, 1)
        self.assertTrue(any("reviewed_commit must be between source_commit and HEAD" in message for message in messages))

        before_hash = project_context_update.docs_content_hash(
            self.root,
            project_context_update.discover_docs(
                self.root, project_context_update.DEFAULT_DOC
            ),
        )
        result = project_context_update.record_metadata(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
            "update",
            True,
            before_hash,
            coverage_resolutions=self.coverage_resolutions(
                ignore_previous=True
            ),
        )
        persisted = json.loads(metadata_path.read_text(encoding="utf-8"))

        self.assertTrue(result["review_only"])
        self.assertEqual(persisted["reviewed_commit"], self.git("rev-parse", "HEAD"))

    def test_plan_requires_reinitialization_when_context_source_is_foreign_history(self):
        original_branch = self.git("branch", "--show-current")
        self.git("checkout", "-b", "context-from-other-history")
        (self.root / "app.py").write_text("print('other branch')\n", encoding="utf-8")
        self.git("add", "app.py")
        self.git("commit", "-m", "other branch context source")
        self.write_context()
        self.record()
        metadata_path = self.root / project_context_update.DEFAULT_METADATA
        original_metadata = metadata_path.read_bytes()

        self.git("checkout", original_branch)
        plan = project_context_update.build_plan(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
        )

        self.assertTrue(plan["context_lineage_conflict"])
        self.assertEqual(plan["previous_commit"], None)
        self.assertEqual(plan["recommended_action"], "reinitialize-diverged-context")

        with self.assertRaisesRegex(ValueError, "belongs to another Git history"):
            project_context_update.finalize_context(
                self.root,
                project_context_update.DEFAULT_DOC,
                project_context_update.DEFAULT_METADATA,
                "update",
                True,
                project_context_update.docs_content_hash(
                    self.root,
                    project_context_update.discover_docs(
                        self.root, project_context_update.DEFAULT_DOC
                    ),
                ),
                source_commit=self.git("rev-parse", "HEAD"),
            )

        self.assertEqual(metadata_path.read_bytes(), original_metadata)

    def test_plan_rejects_unresolvable_context_source_commit(self):
        context = self.write_context()
        invalid_source = "f" * 40
        context.write_text(
            project_context_update.set_frontmatter_field(
                context.read_text(encoding="utf-8"),
                "source_commit",
                invalid_source,
            ),
            encoding="utf-8",
        )

        plan = project_context_update.build_plan(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
        )

        self.assertEqual(
            plan["context_lineage_conflict"]["source"],
            project_context_update.DEFAULT_DOC,
        )
        self.assertEqual(
            plan["context_lineage_conflict"]["source_commit"], invalid_source
        )
        self.assertEqual(plan["recommended_action"], "reinitialize-diverged-context")
        with self.assertRaisesRegex(ValueError, "cannot resolve existing project context"):
            project_context_update.finalize_context(
                self.root,
                project_context_update.DEFAULT_DOC,
                project_context_update.DEFAULT_METADATA,
                "update",
                False,
                None,
                source_commit=self.git("rev-parse", "HEAD"),
            )

    def test_foreign_metadata_is_not_hidden_by_a_current_document_source(self):
        original_branch = self.git("branch", "--show-current")
        self.git("checkout", "-b", "foreign-metadata")
        (self.root / "app.py").write_text("print('foreign')\n", encoding="utf-8")
        self.git("add", "app.py")
        self.git("commit", "-m", "foreign metadata source")
        context = self.write_context()
        self.record()
        metadata_path = self.root / project_context_update.DEFAULT_METADATA
        original_metadata = metadata_path.read_bytes()

        self.git("checkout", original_branch)
        current_head = self.git("rev-parse", "HEAD")
        context.write_text(
            project_context_update.set_frontmatter_field(
                context.read_text(encoding="utf-8"),
                "source_commit",
                current_head,
            ),
            encoding="utf-8",
        )

        plan = project_context_update.build_plan(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
        )

        self.assertEqual(
            plan["context_lineage_conflict"]["source"],
            "docs/project-context/.metadata.json#source_commit",
        )
        with self.assertRaisesRegex(ValueError, "belongs to another Git history"):
            project_context_update.record_metadata(
                self.root,
                project_context_update.DEFAULT_DOC,
                project_context_update.DEFAULT_METADATA,
                "update",
                False,
                None,
                coverage_resolutions=self.coverage_resolutions(),
            )
        self.assertEqual(metadata_path.read_bytes(), original_metadata)

    def test_planner_rejects_unresolvable_metadata_source_commit(self):
        self.write_context()
        self.record()
        metadata_path = self.root / project_context_update.DEFAULT_METADATA
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        metadata["reviewed_commit"] = "deadbeef"
        metadata["source_commit"] = "cafebabe"
        metadata["source_commit_short"] = "cafebabe"
        metadata_path.write_text(json.dumps(metadata), encoding="utf-8")

        plan = project_context_update.build_plan(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
        )

        self.assertEqual(
            plan["context_lineage_conflict"]["source"],
            "docs/project-context/.metadata.json#source_commit",
        )
        self.assertEqual(
            plan["context_lineage_conflict"]["source_commit"], "cafebabe"
        )
        self.assertIsNone(plan["previous_commit"])
        self.assertEqual(plan["recommended_action"], "reinitialize-diverged-context")

    def test_reverted_committed_source_change_advances_reviewed_commit(self):
        self.write_context()
        initial_metadata = self.record()
        self.git("add", "AGENTS.md", "docs")
        self.git("commit", "-m", "docs: add project context")
        (self.root / "app.py").write_text("print('changed')\n", encoding="utf-8")
        self.git("add", "app.py")
        self.git("commit", "-m", "change fixture")
        (self.root / "app.py").write_text("print('hello')\n", encoding="utf-8")
        self.git("add", "app.py")
        self.git("commit", "-m", "revert fixture change")
        current_head = self.git("rev-parse", "HEAD")
        before_hash = project_context_update.docs_content_hash(
            self.root,
            project_context_update.discover_docs(
                self.root, project_context_update.DEFAULT_DOC
            ),
        )

        result = project_context_update.record_metadata(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
            "update",
            True,
            before_hash,
        )
        persisted = json.loads(
            (self.root / project_context_update.DEFAULT_METADATA).read_text(
                encoding="utf-8"
            )
        )

        self.assertTrue(result["review_only"])
        self.assertEqual(persisted["source_commit"], initial_metadata["source_commit"])
        self.assertEqual(persisted["reviewed_commit"], current_head)

    def test_reverted_general_agent_instruction_advances_reviewed_commit(self):
        self.write_context()
        self.record()
        self.git("add", "AGENTS.md", "docs")
        self.git("commit", "-m", "docs: add project context")
        agent_path = self.root / "AGENTS.md"
        marker_only = agent_path.read_text(encoding="utf-8")
        agent_path.write_text(f"# User Rule\n\n{marker_only}", encoding="utf-8")
        self.git("add", "AGENTS.md")
        self.git("commit", "-m", "add user agent rule")
        agent_path.write_text(marker_only, encoding="utf-8")
        self.git("add", "AGENTS.md")
        self.git("commit", "-m", "revert user agent rule")
        current_head = self.git("rev-parse", "HEAD")
        before_hash = project_context_update.docs_content_hash(
            self.root,
            project_context_update.discover_docs(
                self.root, project_context_update.DEFAULT_DOC
            ),
        )

        result = project_context_update.record_metadata(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
            "update",
            True,
            before_hash,
        )

        self.assertTrue(result["review_only"])
        self.assertEqual(result["reviewed_commit"], current_head)

    def test_record_preserves_unresolvable_source_metadata(self):
        self.write_context()
        self.record()
        metadata_path = self.root / project_context_update.DEFAULT_METADATA
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        metadata["source_commit"] = "deadbeef"
        metadata["source_commit_short"] = "deadbeef"
        metadata_path.write_text(json.dumps(metadata), encoding="utf-8")
        original_metadata = metadata_path.read_bytes()
        before_hash = project_context_update.docs_content_hash(
            self.root,
            project_context_update.discover_docs(
                self.root, project_context_update.DEFAULT_DOC
            ),
        )

        with self.assertRaisesRegex(ValueError, "cannot resolve existing project context"):
            project_context_update.record_metadata(
                self.root,
                project_context_update.DEFAULT_DOC,
                project_context_update.DEFAULT_METADATA,
                "update",
                True,
                before_hash,
            )

        self.assertEqual(metadata_path.read_bytes(), original_metadata)

    def test_document_source_commit_requires_canonical_full_oid(self):
        context = self.write_context()
        original = context.read_text(encoding="utf-8")
        full_head = self.git("rev-parse", "HEAD")
        short_head = self.git("rev-parse", "--short", "HEAD")
        branch = self.git("branch", "--show-current")
        self.git("tag", "fixture-tag")

        for mutable_ref in ("HEAD", branch, "fixture-tag", short_head):
            with self.subTest(source_commit=mutable_ref):
                context.write_text(
                    original.replace(
                        f"source_commit: {full_head}",
                        f"source_commit: {mutable_ref}",
                    ),
                    encoding="utf-8",
                )
                errors, _ = validate_project_context.validate_doc(
                    self.root,
                    validate_project_context.DEFAULT_DOC,
                    require_metadata=True,
                )
                self.assertTrue(
                    any("canonical full commit ID" in error for error in errors),
                    errors,
                )

    def test_canonical_commit_supports_sha256_repositories(self):
        sha256_root = self.root.parent / "sha256-repo"
        completed = subprocess.run(
            ["git", "init", "--object-format=sha256", str(sha256_root)],
            check=False,
            capture_output=True,
            text=True,
        )
        if completed.returncode != 0:
            self.skipTest("installed Git does not support SHA-256 repositories")
        subprocess.run(
            ["git", "config", "user.name", "Codex"],
            cwd=sha256_root,
            check=True,
        )
        subprocess.run(
            ["git", "config", "user.email", "codex@example.invalid"],
            cwd=sha256_root,
            check=True,
        )
        (sha256_root / "README.md").write_text("# SHA-256\n", encoding="utf-8")
        subprocess.run(["git", "add", "README.md"], cwd=sha256_root, check=True)
        subprocess.run(
            ["git", "commit", "-m", "init sha256 fixture"],
            cwd=sha256_root,
            check=True,
            capture_output=True,
        )
        full_head = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=sha256_root,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()

        self.assertEqual(len(full_head), 64)
        self.assertEqual(
            project_context_update.canonical_commit_oid(sha256_root, full_head),
            full_head,
        )
        self.assertIsNone(
            project_context_update.canonical_commit_oid(sha256_root, full_head[:12])
        )

    def test_body_source_commit_is_not_a_document_baseline(self):
        context = self.write_context()
        full_head = self.git("rev-parse", "HEAD")
        context.write_text(
            context.read_text(encoding="utf-8").replace(
                f"source_commit: {full_head}\n", ""
            )
            + f"\n```yaml\nsource_commit: {full_head}\n```\n",
            encoding="utf-8",
        )
        self.git("add", "AGENTS.md", "docs")
        self.git("commit", "-m", "docs without baseline")

        plan = project_context_update.build_plan(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
        )
        errors, _ = validate_project_context.validate_doc(
            self.root,
            validate_project_context.DEFAULT_DOC,
            require_metadata=True,
        )

        self.assertIsNone(
            project_context_update.read_source_commit_from_doc(
                self.root, project_context_update.DEFAULT_DOC
            )
        )
        self.assertIn("review-recent-history", plan["required_actions"])
        self.assertTrue(any("missing metadata: source_commit" in error for error in errors))

    def test_metadata_commit_baselines_require_canonical_full_oids(self):
        self.write_context()
        self.record()
        metadata_path = self.root / project_context_update.DEFAULT_METADATA
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        metadata["source_commit"] = "HEAD"
        metadata["reviewed_commit"] = "HEAD"
        metadata_path.write_text(json.dumps(metadata), encoding="utf-8")

        code, messages, _ = validate_project_context.validate(
            self.root, validate_project_context.DEFAULT_DOC
        )

        self.assertEqual(code, 1)
        self.assertTrue(
            any("source_commit must be a canonical full commit ID" in message for message in messages)
        )
        self.assertTrue(
            any("reviewed_commit must be a canonical full commit ID" in message for message in messages)
        )

    def test_generator_version_mismatch_fails_validation(self):
        self.write_context()
        self.record()
        metadata_path = self.root / project_context_update.DEFAULT_METADATA
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        metadata["generator_version"] = str(
            int(project_context_update.GENERATOR_VERSION) - 1
        )
        metadata_path.write_text(json.dumps(metadata), encoding="utf-8")

        code, messages, _ = validate_project_context.validate(
            self.root, validate_project_context.DEFAULT_DOC
        )

        self.assertEqual(code, 1)
        self.assertTrue(
            any("generator_version must be" in message for message in messages)
        )

    def test_atomic_metadata_write_preserves_previous_file_on_replace_failure(self):
        metadata_path = self.root / project_context_update.DEFAULT_METADATA
        metadata_path.parent.mkdir(parents=True, exist_ok=True)
        metadata_path.write_text("old metadata\n", encoding="utf-8")
        safety_os = project_context_update.atomic_write_text.__globals__["os"]

        with mock.patch.object(safety_os, "replace", side_effect=OSError("failed")):
            with self.assertRaisesRegex(OSError, "failed"):
                project_context_update.atomic_write_text(
                    metadata_path, "new metadata\n"
                )

        self.assertEqual(metadata_path.read_text(encoding="utf-8"), "old metadata\n")
        self.assertEqual(list(metadata_path.parent.glob(".metadata.json.*.tmp")), [])

    def test_atomic_write_preserves_existing_mode_and_uses_readable_new_mode(self):
        existing = self.root / "existing.md"
        created = self.root / "created.md"
        existing.write_text("old\n", encoding="utf-8")
        existing.chmod(0o640)

        project_context_update.atomic_write_text(existing, "new\n")
        project_context_update.atomic_write_text(created, "created\n")

        self.assertEqual(existing.stat().st_mode & 0o777, 0o640)
        self.assertEqual(created.stat().st_mode & 0o777, 0o644)

    def test_only_v18_missing_reviewed_commit_is_a_legacy_warning(self):
        self.write_context()
        self.record()
        metadata_path = self.root / project_context_update.DEFAULT_METADATA

        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        metadata["generator_version"] = "18"
        metadata.pop("reviewed_commit")
        metadata_path.write_text(json.dumps(metadata), encoding="utf-8")
        legacy_code, legacy_messages, legacy_warnings = validate_project_context.validate(
            self.root, validate_project_context.DEFAULT_DOC
        )

        metadata["reviewed_commit"] = None
        metadata_path.write_text(json.dumps(metadata), encoding="utf-8")
        null_code, null_messages, _ = validate_project_context.validate(
            self.root, validate_project_context.DEFAULT_DOC
        )

        metadata.pop("reviewed_commit")
        metadata["generator_version"] = "21"
        metadata_path.write_text(json.dumps(metadata), encoding="utf-8")
        future_code, future_messages, _ = validate_project_context.validate(
            self.root, validate_project_context.DEFAULT_DOC
        )

        self.assertEqual(legacy_code, 1, legacy_messages)
        self.assertTrue(
            any("generator_version must be" in message for message in legacy_messages)
        )
        self.assertTrue(any("missing reviewed_commit" in warning for warning in legacy_warnings))
        self.assertEqual(null_code, 1)
        self.assertTrue(any("must be a non-empty string" in message for message in null_messages))
        self.assertEqual(future_code, 1)
        self.assertTrue(any("missing reviewed_commit" in message for message in future_messages))

    def test_agent_section_is_idempotent_and_backend_neutral(self):
        self.write_context()
        first = (self.root / "AGENTS.md").read_text(encoding="utf-8")

        status, changed = project_context_agents.ensure_file(
            self.root / "AGENTS.md", create_if_missing=True
        )

        self.assertEqual(status, "current")
        self.assertFalse(changed)
        self.assertEqual((self.root / "AGENTS.md").read_text(encoding="utf-8"), first)
        self.assertIn("일반적인 프로젝트 질문", first)
        self.assertIn("영역 인덱스", first)
        self.assertIn("모든 개념 문서를 미리 읽지 않는다", first)
        self.assertIn("read_when", first)
        self.assertIn("정확한 구현 확인", first)
        self.assertIn("현재 소스가 항상 우선", first)
        self.assertIn("저장소의 코드 탐색 지침", first)
        self.assertIn("생성이나 갱신을 명시적으로 요청", first)
        self.assertIn("문서가 없거나 오래됐다는 이유만으로 쓰기 권한이 생기지 않는다", first)

    def test_old_agent_section_is_replaced_by_context_first_guidance(self):
        stale_section = project_context_agents.SECTION.replace(
            "일반적인 프로젝트 질문", "일상적인 프로젝트 질문"
        )

        next_text, changed = project_context_agents.replace_marked_section(stale_section)

        self.assertTrue(changed)
        self.assertEqual(next_text, project_context_agents.SECTION)
        self.assertTrue(
            validate_project_context.is_semantically_current_agent_section(next_text)
        )

    def test_agent_section_without_write_authority_guard_is_replaced(self):
        stale_section = project_context_agents.SECTION.replace(
            "문서가 없거나 오래됐다는 이유만으로 쓰기 권한이 생기지 않는다",
            "오래된 문서는 자동으로 갱신한다",
        )

        next_text, changed = project_context_agents.replace_marked_section(stale_section)

        self.assertFalse(
            validate_project_context.is_semantically_current_agent_section(stale_section)
        )
        self.assertTrue(changed)
        self.assertEqual(next_text, project_context_agents.SECTION)

    def test_temp_plan_scaffolds_relationships_and_deferred_coverage(self):
        plan = project_context_update.format_temp_plan(
            {"recommended_action": "no-op", "docs": [project_context_update.DEFAULT_DOC]}
        )

        self.assertTrue(plan.startswith("# 프로젝트 컨텍스트 임시 계획\n"))
        self.assertIn("## 근거 기반 관계", plan)
        self.assertIn("소스 개념 -> 관계 의미 -> 대상 개념", plan)
        self.assertIn("## 보류한 범위", plan)
        self.assertIn("영역, 소스 근거, 사유", plan)
        self.assertIn(project_context_update.UNMAPPED_START_MARKER, plan)
        self.assertEqual(project_context_update.parse_unmapped_resolutions(plan), [])

    def test_init_plan_has_bounded_deterministic_repository_coverage(self):
        for path in (
            "src/customers/service.py",
            "src/orders/service.py",
            "src/payments/service.py",
            "tests/test_orders.py",
            "scripts/start.sh",
        ):
            target = self.root / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(f"# {path}\n", encoding="utf-8")
        self.git("add", "src", "tests", "scripts")
        self.git("commit", "-m", "add repository areas")

        first = project_context_update.build_plan(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
        )
        second = project_context_update.build_plan(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
        )
        candidate_ids = [candidate["id"] for candidate in first["coverage_candidates"]]

        self.assertEqual(first["coverage_candidates"], second["coverage_candidates"])
        self.assertEqual(candidate_ids, sorted(candidate_ids))
        self.assertLessEqual(len(candidate_ids), 64)
        self.assertTrue(first["coverage_review_required"])
        self.assertIn("review-repository-coverage", first["required_actions"])
        self.assertIn("tree:src/customers", candidate_ids)
        self.assertIn("tree:src/orders", candidate_ids)
        self.assertIn("tree:src/payments", candidate_ids)
        self.assertIn("tree:tests", candidate_ids)
        self.assertIn("tree:scripts", candidate_ids)

        rendered = project_context_update.format_temp_plan(first)
        self.assertEqual(rendered.count(project_context_update.COVERAGE_START_MARKER), 1)
        self.assertEqual(rendered.count(project_context_update.COVERAGE_END_MARKER), 1)
        resolutions = project_context_update.parse_coverage_resolutions(rendered)
        self.assertEqual(
            [entry["id"] for entry in resolutions],
            candidate_ids,
        )
        self.assertTrue(all(entry["resolution"] == "pending" for entry in resolutions))

    def test_finalize_rejects_unresolved_init_coverage_and_preserves_plan(self):
        source = self.root / "src" / "payments" / "service.py"
        source.parent.mkdir(parents=True)
        source.write_text("def charge():\n    return True\n", encoding="utf-8")
        self.git("add", "src/payments/service.py")
        self.git("commit", "-m", "add payments")
        source_commit = self.git("rev-parse", "HEAD")
        before_hash = project_context_update.docs_content_hash(
            self.root,
            project_context_update.discover_docs(
                self.root, project_context_update.DEFAULT_DOC
            ),
        )
        plan = project_context_update.build_plan(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
        )
        plan_path = project_context_update.write_temp_plan(
            self.root, project_context_update.DEFAULT_TEMP_PLAN, plan
        )
        self.write_context()

        with self.assertRaisesRegex(ValueError, "coverage candidate must be documented"):
            project_context_update.finalize_context(
                self.root,
                project_context_update.DEFAULT_DOC,
                project_context_update.DEFAULT_METADATA,
                "init",
                True,
                before_hash,
                source_commit=source_commit,
            )

        self.assertTrue(plan_path.exists())
        self.assertFalse(
            (self.root / project_context_update.DEFAULT_METADATA).exists()
        )

    def test_finalize_requires_plan_for_initial_repository_coverage(self):
        context = self.write_context()
        documented_commit = self.git("rev-parse", "HEAD")
        self.git("add", "AGENTS.md", "docs/project-context.md")
        self.git("commit", "-m", "docs: add initial project context")
        source_commit = self.git("rev-parse", "HEAD")
        context.write_text(
            context.read_text(encoding="utf-8").replace(
                f"source_commit: {documented_commit}",
                f"source_commit: {source_commit}",
            ),
            encoding="utf-8",
        )
        before_hash = project_context_update.docs_content_hash(
            self.root,
            project_context_update.discover_docs(
                self.root, project_context_update.DEFAULT_DOC
            ),
        )

        with self.assertRaisesRegex(
            ValueError, "coverage review requires the temporary plan"
        ):
            project_context_update.finalize_context(
                self.root,
                project_context_update.DEFAULT_DOC,
                project_context_update.DEFAULT_METADATA,
                "init",
                True,
                before_hash,
                source_commit=source_commit,
            )

        self.assertFalse(
            (self.root / project_context_update.DEFAULT_METADATA).exists()
        )

    def test_finalize_records_source_grounded_repository_coverage(self):
        source = self.root / "src" / "payments" / "service.py"
        source.parent.mkdir(parents=True)
        source.write_text("def charge():\n    return True\n", encoding="utf-8")
        self.git("add", "src/payments/service.py")
        self.git("commit", "-m", "add payments")
        source_commit = self.git("rev-parse", "HEAD")
        before_hash = project_context_update.docs_content_hash(
            self.root,
            project_context_update.discover_docs(
                self.root, project_context_update.DEFAULT_DOC
            ),
        )
        plan = project_context_update.build_plan(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
        )
        project_context_update.write_temp_plan(
            self.root, project_context_update.DEFAULT_TEMP_PLAN, plan
        )
        context = self.write_context()
        context.write_text(
            context.read_text(encoding="utf-8").replace(
                "- [Entrypoint](../app.py)",
                "- [Entrypoint](../app.py)\n- [Payment service](../src/payments/service.py)",
            ),
            encoding="utf-8",
        )

        result = project_context_update.finalize_context(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
            "init",
            True,
            before_hash,
            source_commit=source_commit,
        )
        metadata = json.loads(
            (self.root / project_context_update.DEFAULT_METADATA).read_text(
                encoding="utf-8"
            )
        )

        self.assertTrue(result["finalized"])
        self.assertEqual(
            metadata["coverage_version"], project_context_update.COVERAGE_VERSION
        )
        self.assertTrue(metadata["coverage_resolutions"])
        self.assertTrue(
            all(
                entry["resolution"] == "documented"
                for entry in metadata["coverage_resolutions"]
            )
        )

    def test_primary_change_decision_heading_satisfies_guidance_check(self):
        context = self.write_context()
        context.write_text(
            context.read_text(encoding="utf-8").replace(
                "## 작업 전 확인 지점", "## 변경 판단"
            ),
            encoding="utf-8",
        )
        self.record()

        code, messages, warnings = validate_project_context.validate(
            self.root, validate_project_context.DEFAULT_DOC
        )

        self.assertEqual(code, 0, messages)
        self.assertFalse(
            any("change guidance section" in warning for warning in warnings)
        )

    def test_finalize_removes_plan_after_valid_noop(self):
        self.write_context()
        self.record()
        before_hash = project_context_update.docs_content_hash(
            self.root,
            project_context_update.discover_docs(
                self.root, project_context_update.DEFAULT_DOC
            ),
        )
        plan = project_context_update.build_plan(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
        )
        project_context_update.write_temp_plan(
            self.root, project_context_update.DEFAULT_TEMP_PLAN, plan
        )

        result = project_context_update.finalize_context(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
            "update",
            True,
            before_hash,
            source_commit=self.git("rev-parse", "HEAD"),
        )

        self.assertTrue(result["finalized"])
        self.assertFalse(result["metadata_written"])
        self.assertFalse((self.root / project_context_update.DEFAULT_TEMP_PLAN).exists())
        self.assertFalse((self.root / project_context_update.DEFAULT_HISTORY).exists())

    def test_finalize_records_history_only_for_changed_documentation(self):
        context = self.write_context()
        self.record_and_commit_context("docs: add context")
        previous_metadata = json.loads(
            (self.root / project_context_update.DEFAULT_METADATA).read_text(
                encoding="utf-8"
            )
        )
        before_hash = project_context_update.docs_content_hash(
            self.root,
            project_context_update.discover_docs(
                self.root, project_context_update.DEFAULT_DOC
            ),
        )
        (self.root / "app.py").write_text("print('changed')\n", encoding="utf-8")
        self.git("add", "app.py")
        self.git("commit", "-m", "change app")
        current_head = self.git("rev-parse", "HEAD")
        plan = project_context_update.build_plan(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
        )
        project_context_update.write_temp_plan(
            self.root, project_context_update.DEFAULT_TEMP_PLAN, plan
        )
        context.write_text(
            project_context_update.set_frontmatter_field(
                context.read_text(encoding="utf-8"),
                "source_commit",
                current_head,
            ).replace(
                "- 초기 문서 생성.",
                "- 출력 동작 변경을 반영함.",
            ),
            encoding="utf-8",
        )

        result = project_context_update.finalize_context(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
            "update",
            True,
            before_hash,
            source_commit=current_head,
        )

        history_path = self.root / project_context_update.DEFAULT_HISTORY
        history = history_path.read_text(encoding="utf-8")
        metadata = json.loads(
            (self.root / project_context_update.DEFAULT_METADATA).read_text(
                encoding="utf-8"
            )
        )
        self.assertTrue(result["history_written"])
        self.assertIn("# 프로젝트 컨텍스트 변경 이력", history)
        self.assertIn("## ", history)
        self.assertIn(" · update", history)
        self.assertIn(previous_metadata["reviewed_commit"][:9], history)
        self.assertIn(current_head[:9], history)
        self.assertIn("`docs/project-context.md`", history)
        self.assertIn("`app.py`", history)
        self.assertEqual(
            metadata["history_hash"],
            project_context_history.history_content_hash(self.root),
        )
        self.assertNotIn(project_context_update.DEFAULT_HISTORY, metadata["pages"])
        self.assertNotIn(project_context_update.DEFAULT_HISTORY, metadata["indexes"])
        self.assertNotIn(
            project_context_update.DEFAULT_HISTORY,
            project_context_update.discover_docs(
                self.root, project_context_update.DEFAULT_DOC
            ),
        )

        history_before_noop = history_path.read_bytes()
        noop = project_context_update.finalize_context(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
            "update",
            True,
            project_context_update.docs_content_hash(
                self.root,
                project_context_update.discover_docs(
                    self.root, project_context_update.DEFAULT_DOC
                ),
            ),
            source_commit=current_head,
        )
        self.assertFalse(noop["history_written"])
        self.assertEqual(history_path.read_bytes(), history_before_noop)

        history_path.write_text(
            history + "\n## 임의 내용\n\n검증되지 않은 본문.\n",
            encoding="utf-8",
        )
        code, messages, _ = validate_project_context.validate(
            self.root, validate_project_context.DEFAULT_DOC
        )
        self.assertEqual(code, 1)
        self.assertTrue(
            any("history" in message.lower() for message in messages), messages
        )

        history_path.write_bytes(history_before_noop)
        history_path.unlink()
        code, messages, _ = validate_project_context.validate(
            self.root, validate_project_context.DEFAULT_DOC
        )
        self.assertEqual(code, 1)
        self.assertTrue(
            any("history" in message.lower() for message in messages), messages
        )

    def test_finalize_history_includes_deleted_context_paths(self):
        context = self.write_multi_context()
        project_context_update.sync_context_index(
            self.root, project_context_update.DEFAULT_DOC
        )
        self.record_and_commit_context("docs: add multi-page context")
        current_head = self.git("rev-parse", "HEAD")
        before_hash = project_context_update.docs_content_hash(
            self.root,
            project_context_update.discover_docs(
                self.root, project_context_update.DEFAULT_DOC
            ),
        )
        removed_paths = {
            "docs/project-context/workflows/index.md",
            "docs/project-context/workflows/overview.md",
        }
        for path in removed_paths:
            (self.root / path).unlink()
        plan_path = project_context_update.write_temp_plan(
            self.root,
            project_context_update.DEFAULT_TEMP_PLAN,
            project_context_update.build_plan(
                self.root,
                project_context_update.DEFAULT_DOC,
                project_context_update.DEFAULT_METADATA,
            ),
        )
        context.write_text(
            project_context_update.set_frontmatter_field(
                context.read_text(encoding="utf-8"),
                "source_commit",
                current_head,
            ),
            encoding="utf-8",
        )

        result = project_context_update.finalize_context(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
            "update",
            True,
            before_hash,
            source_commit=current_head,
        )

        history = (self.root / project_context_update.DEFAULT_HISTORY).read_text(
            encoding="utf-8"
        )
        self.assertTrue(result["history_written"])
        self.assertFalse(plan_path.exists())
        for path in removed_paths:
            self.assertIn(f"`{path}`", history)

    def test_finalize_rejects_history_loss_during_generator_upgrade(self):
        self.write_context()
        metadata = self.record()
        metadata_path = self.root / project_context_update.DEFAULT_METADATA
        history_path = self.root / project_context_update.DEFAULT_HISTORY
        history = project_context_history.render_history_update(
            None,
            updated_at="2026-07-26T00:00:00.000Z",
            run_mode="init",
            previous_reviewed_commit=None,
            reviewed_commit=metadata["reviewed_commit"],
            changed_docs=[project_context_update.DEFAULT_DOC],
            source_change_paths=[],
        )
        history_path.write_text(history, encoding="utf-8")
        metadata["generator_version"] = str(
            int(project_context_update.GENERATOR_VERSION) - 1
        )
        metadata["history_hash"] = project_context_history.history_markdown_hash(
            history
        )
        metadata_path.write_text(
            json.dumps(metadata, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        history_path.unlink()
        before_hash = project_context_update.docs_content_hash(
            self.root,
            project_context_update.discover_docs(
                self.root, project_context_update.DEFAULT_DOC
            ),
        )

        with self.assertRaisesRegex(
            ValueError, "history is missing or changed outside finalize"
        ):
            project_context_update.finalize_context(
                self.root,
                project_context_update.DEFAULT_DOC,
                project_context_update.DEFAULT_METADATA,
                "update",
                True,
                before_hash,
                source_commit=self.git("rev-parse", "HEAD"),
            )

    def test_finalize_rolls_back_history_after_final_validation_failure(self):
        context = self.write_context()
        self.record_and_commit_context("docs: add context")
        metadata_path = self.root / project_context_update.DEFAULT_METADATA
        original_metadata = metadata_path.read_bytes()
        before_hash = project_context_update.docs_content_hash(
            self.root,
            project_context_update.discover_docs(
                self.root, project_context_update.DEFAULT_DOC
            ),
        )
        (self.root / "app.py").write_text("print('changed')\n", encoding="utf-8")
        self.git("add", "app.py")
        self.git("commit", "-m", "change app")
        current_head = self.git("rev-parse", "HEAD")
        plan_path = project_context_update.write_temp_plan(
            self.root,
            project_context_update.DEFAULT_TEMP_PLAN,
            project_context_update.build_plan(
                self.root,
                project_context_update.DEFAULT_DOC,
                project_context_update.DEFAULT_METADATA,
            ),
        )
        original_plan = plan_path.read_bytes()
        context.write_text(
            project_context_update.set_frontmatter_field(
                context.read_text(encoding="utf-8"),
                "source_commit",
                current_head,
            ).replace("- 초기 문서 생성.", "- 출력 동작 변경을 반영함."),
            encoding="utf-8",
        )

        with mock.patch(
            "validate_project_context.validate",
            side_effect=[
                (0, ["candidate valid"], []),
                (1, ["forced final failure"], []),
            ],
        ):
            with self.assertRaisesRegex(ValueError, "forced final failure"):
                project_context_update.finalize_context(
                    self.root,
                    project_context_update.DEFAULT_DOC,
                    project_context_update.DEFAULT_METADATA,
                    "update",
                    True,
                    before_hash,
                    source_commit=current_head,
                )

        self.assertFalse((self.root / project_context_update.DEFAULT_HISTORY).exists())
        self.assertEqual(metadata_path.read_bytes(), original_metadata)
        self.assertEqual(plan_path.read_bytes(), original_plan)

    def test_validator_rejects_unmanaged_history_content(self):
        self.write_context()
        self.record()
        history_path = self.root / "docs" / "project-context" / "HISTORY.md"
        history_path.write_text("# My Notes\n", encoding="utf-8")

        code, messages, _ = validate_project_context.validate(
            self.root, validate_project_context.DEFAULT_DOC
        )

        self.assertEqual(code, 1)
        self.assertTrue(
            any("history marker" in message for message in messages), messages
        )

    def test_finalize_keeps_plan_and_metadata_when_candidate_is_invalid(self):
        context = self.write_context()
        self.record()
        metadata_path = self.root / project_context_update.DEFAULT_METADATA
        original_metadata = metadata_path.read_bytes()
        before_hash = project_context_update.docs_content_hash(
            self.root,
            project_context_update.discover_docs(
                self.root, project_context_update.DEFAULT_DOC
            ),
        )
        context.write_text(
            context.read_text(encoding="utf-8").replace(
                "[Entrypoint](../app.py)", "[Entrypoint](../missing.py)"
            ),
            encoding="utf-8",
        )
        plan = project_context_update.build_plan(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
        )
        plan_path = project_context_update.write_temp_plan(
            self.root, project_context_update.DEFAULT_TEMP_PLAN, plan
        )
        self.review_local_context_plan(plan_path)

        with self.assertRaisesRegex(ValueError, "candidate metadata validation failed"):
            project_context_update.finalize_context(
                self.root,
                project_context_update.DEFAULT_DOC,
                project_context_update.DEFAULT_METADATA,
                "update",
                True,
                before_hash,
                source_commit=self.git("rev-parse", "HEAD"),
            )

        self.assertEqual(metadata_path.read_bytes(), original_metadata)
        self.assertTrue(plan_path.exists())

    def test_finalize_rolls_back_metadata_and_plan_after_final_validation_failure(self):
        self.write_context()
        self.record_and_commit_context("docs: add context")
        (self.root / "app.py").write_text("print('changed')\n", encoding="utf-8")
        self.git("add", "app.py")
        self.git("commit", "-m", "change app")
        metadata_path = self.root / project_context_update.DEFAULT_METADATA
        original_metadata = metadata_path.read_bytes()
        before_hash = project_context_update.docs_content_hash(
            self.root,
            project_context_update.discover_docs(
                self.root, project_context_update.DEFAULT_DOC
            ),
        )
        plan = project_context_update.build_plan(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
        )
        plan_path = project_context_update.write_temp_plan(
            self.root, project_context_update.DEFAULT_TEMP_PLAN, plan
        )
        original_plan = plan_path.read_bytes()

        with mock.patch(
            "validate_project_context.validate",
            side_effect=[
                (0, ["candidate valid"], []),
                (1, ["forced final failure"], []),
            ],
        ):
            with self.assertRaisesRegex(ValueError, "forced final failure"):
                project_context_update.finalize_context(
                    self.root,
                    project_context_update.DEFAULT_DOC,
                    project_context_update.DEFAULT_METADATA,
                    "update",
                    True,
                    before_hash,
                    source_commit=self.git("rev-parse", "HEAD"),
                )

        self.assertEqual(metadata_path.read_bytes(), original_metadata)
        self.assertEqual(plan_path.read_bytes(), original_plan)

    def test_finalize_rolls_back_synced_indexes_after_final_validation_failure(self):
        context, architecture_index, before_hash = (
            self.prepare_committed_stale_architecture_index()
        )
        context.write_text(
            project_context_update.set_frontmatter_field(
                context.read_text(encoding="utf-8"),
                "source_commit",
                self.git("rev-parse", "HEAD"),
            ),
            encoding="utf-8",
        )
        plan = project_context_update.build_plan(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
        )
        plan_path = project_context_update.write_temp_plan(
            self.root, project_context_update.DEFAULT_TEMP_PLAN, plan
        )
        original_plan = plan_path.read_bytes()
        original_home = context.read_bytes()
        original_index = architecture_index.read_bytes()

        with mock.patch(
            "validate_project_context.validate",
            side_effect=[
                (0, ["candidate valid"], []),
                (1, ["forced final failure"], []),
            ],
        ):
            with self.assertRaisesRegex(ValueError, "forced final failure"):
                project_context_update.finalize_context(
                    self.root,
                    project_context_update.DEFAULT_DOC,
                    project_context_update.DEFAULT_METADATA,
                    "update",
                    True,
                    before_hash,
                    source_commit=self.git("rev-parse", "HEAD"),
                )

        self.assertEqual(context.read_bytes(), original_home)
        self.assertEqual(architecture_index.read_bytes(), original_index)
        self.assertEqual(plan_path.read_bytes(), original_plan)

    def test_finalize_syncs_stale_indexes_while_ignoring_dirty_source(self):
        context, architecture_index, before_hash = (
            self.prepare_committed_stale_architecture_index()
        )
        original_home = context.read_bytes()
        original_index = architecture_index.read_bytes()
        previous_source_commit = json.loads(
            (self.root / project_context_update.DEFAULT_METADATA).read_text(
                encoding="utf-8"
            )
        )["source_commit"]
        current_head = self.git("rev-parse", "HEAD")
        context.write_text(
            context.read_text(encoding="utf-8").replace(
                f"source_commit: {previous_source_commit}",
                f"source_commit: {current_head}",
            ),
            encoding="utf-8",
        )
        (self.root / "app.py").write_text("print('dirty')\n", encoding="utf-8")

        result = project_context_update.finalize_context(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
            "update",
            True,
            before_hash,
            source_commit=self.git("rev-parse", "HEAD"),
        )

        self.assertTrue(result["finalized"])
        self.assertNotEqual(context.read_bytes(), original_home)
        self.assertNotEqual(architecture_index.read_bytes(), original_index)
        self.assertEqual((self.root / "app.py").read_text(encoding="utf-8"), "print('dirty')\n")

    def test_finalize_requires_and_records_unmapped_ignore_reason(self):
        self.write_context()
        self.record_and_commit_context("docs: add context")
        (self.root / "notes.txt").write_text("not runtime input\n", encoding="utf-8")
        self.git("add", "notes.txt")
        self.git("commit", "-m", "add unrelated notes")
        before_hash = project_context_update.docs_content_hash(
            self.root,
            project_context_update.discover_docs(
                self.root, project_context_update.DEFAULT_DOC
            ),
        )
        plan = project_context_update.build_plan(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
        )
        plan_path = project_context_update.write_temp_plan(
            self.root, project_context_update.DEFAULT_TEMP_PLAN, plan
        )

        with self.assertRaisesRegex(ValueError, "must be documented.*or ignored"):
            project_context_update.finalize_context(
                self.root,
                project_context_update.DEFAULT_DOC,
                project_context_update.DEFAULT_METADATA,
                "update",
                True,
                before_hash,
                source_commit=self.git("rev-parse", "HEAD"),
            )

        plan_markdown = plan_path.read_text(encoding="utf-8")
        plan_markdown = plan_markdown.replace(
            '"resolution": "pending"', '"resolution": "ignored"', 1
        ).replace(
            '"reason": ""',
            '"reason": "프로젝트 실행과 무관한 테스트 메모"',
            1,
        )
        plan_path.write_text(plan_markdown, encoding="utf-8")
        result = project_context_update.finalize_context(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
            "update",
            True,
            before_hash,
            source_commit=self.git("rev-parse", "HEAD"),
        )
        metadata = json.loads(
            (self.root / project_context_update.DEFAULT_METADATA).read_text(
                encoding="utf-8"
            )
        )

        self.assertTrue(result["metadata_written"])
        self.assertFalse(plan_path.exists())
        self.assertEqual(
            metadata["unmapped_resolutions"],
            [
                {
                    "path": "notes.txt",
                    "resolution": "ignored",
                    "reason": "프로젝트 실행과 무관한 테스트 메모",
                }
            ],
        )

    def test_finalize_accepts_source_linked_backlog_resolution(self):
        context = self.write_context()
        self.record_and_commit_context("docs: add context")
        (self.root / "notes.txt").write_text("future documentation input\n", encoding="utf-8")
        self.git("add", "notes.txt")
        self.git("commit", "-m", "add future notes")
        before_hash = project_context_update.docs_content_hash(
            self.root,
            project_context_update.discover_docs(
                self.root, project_context_update.DEFAULT_DOC
            ),
        )
        plan = project_context_update.build_plan(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
        )
        plan_path = project_context_update.write_temp_plan(
            self.root, project_context_update.DEFAULT_TEMP_PLAN, plan
        )
        current_head = self.git("rev-parse", "HEAD")
        context_markdown = context.read_text(encoding="utf-8")
        old_source_commit = project_context_update.parse_frontmatter(
            context_markdown
        )["source_commit"]
        context_markdown = context_markdown.replace(
            f"source_commit: {old_source_commit}",
            f"source_commit: {current_head}",
        ).replace(
            "## 근거",
            "## 문서화 백로그\n\n"
            "- 메모 문서화 보류 — 근거: [notes](../notes.txt) — 사유: 후속 기능 확정 필요\n\n"
            "## 근거",
        )
        context.write_text(context_markdown, encoding="utf-8")
        plan_markdown = plan_path.read_text(encoding="utf-8").replace(
            '"resolution": "pending"', '"resolution": "backlog"', 1
        ).replace(
            '"reason": ""', '"reason": "후속 기능 확정 필요"', 1
        )
        plan_path.write_text(plan_markdown, encoding="utf-8")

        result = project_context_update.finalize_context(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
            "update",
            True,
            before_hash,
            source_commit=self.git("rev-parse", "HEAD"),
        )
        metadata = json.loads(
            (self.root / project_context_update.DEFAULT_METADATA).read_text(
                encoding="utf-8"
            )
        )

        self.assertTrue(result["metadata_written"])
        self.assertEqual(
            metadata["unmapped_resolutions"][0]["resolution"], "backlog"
        )

    def test_plan_renderers_surface_required_structure_review(self):
        plan = {
            "recommended_action": "update-affected-docs",
            "required_actions": [
                "update-affected-docs",
                "review-document-structure",
            ],
            "structure_issues": [
                {
                    "code": "single-page-primary-too-large",
                    "path": project_context_update.DEFAULT_DOC,
                    "message": "single-page primary body exceeds its limit",
                }
            ],
            "docs": [project_context_update.DEFAULT_DOC],
        }

        rendered_plan = project_context_update.format_plan(plan)
        rendered_temp_plan = project_context_update.format_temp_plan(plan)

        for rendered in (rendered_plan, rendered_temp_plan):
            self.assertIn(
                "required_actions: update-affected-docs, review-document-structure",
                rendered,
            )
            self.assertIn("## 문서 구조 문제", rendered)
            self.assertIn("[single-page-primary-too-large]", rendered)
            self.assertIn(project_context_update.DEFAULT_DOC, rendered)

    def test_three_subpages_warn_only_for_isolated_peer_relationships(self):
        context_dir = self.root / "docs" / "project-context"
        context_dir.mkdir(parents=True)
        docs = [
            validate_project_context.DEFAULT_DOC,
            "docs/project-context/domain/a.md",
            "docs/project-context/domain/b.md",
            "docs/project-context/domain/c.md",
        ]
        domain_dir = context_dir / "domain"
        domain_dir.mkdir()
        (domain_dir / "a.md").write_text(
            "A sends data to [B](b.md).\n",
            encoding="utf-8",
        )
        (domain_dir / "b.md").write_text("B\n", encoding="utf-8")
        (domain_dir / "c.md").write_text("C\n", encoding="utf-8")

        _, warnings = validate_project_context.validate_context_relationships(
            self.root, validate_project_context.DEFAULT_DOC, docs
        )
        _, two_page_warnings = validate_project_context.validate_context_relationships(
            self.root, validate_project_context.DEFAULT_DOC, docs[:3]
        )

        self.assertEqual(len(warnings), 1)
        self.assertIn("docs/project-context/domain/c.md", warnings[0])
        self.assertEqual(two_page_warnings, [])

    def test_semantic_relationships_require_meaningful_prose_links(self):
        self.write_multi_context()
        architecture = self.root / "docs" / "project-context" / "architecture" / "overview.md"
        workflows_rel = "docs/project-context/workflows/overview.md"
        architecture.write_text(
            architecture.read_text(encoding="utf-8").replace(
                "- [Entrypoint](../../../app.py)",
                "- [Entrypoint](../../../app.py)\n- [Workflow evidence](../workflows/overview.md)",
            ),
            encoding="utf-8",
        )
        concepts = [
            "docs/project-context/architecture/overview.md",
            workflows_rel,
        ]

        evidence_only = project_context_update.collect_semantic_relationships(
            self.root, concepts
        )
        architecture.write_text(
            architecture.read_text(encoding="utf-8").replace(
                "## 근거",
                "## 관련 문서\n\n"
                "- [Workflow overview](../workflows/overview.md), "
                "[Workflow details](../workflows/overview.md)\n\n"
                "## 근거",
            ),
            encoding="utf-8",
        )
        bare_list = project_context_update.collect_semantic_relationships(
            self.root, concepts
        )
        architecture.write_text(
            architecture.read_text(encoding="utf-8").replace(
                "- [Workflow overview](../workflows/overview.md), "
                "[Workflow details](../workflows/overview.md)",
                "- [Workflow overview](../workflows/overview.md)<br>"
                "[Workflow details](../workflows/overview.md)",
            ),
            encoding="utf-8",
        )
        html_bare_list = project_context_update.collect_semantic_relationships(
            self.root, concepts
        )
        architecture.write_text(
            architecture.read_text(encoding="utf-8").replace(
                "- [Workflow overview](../workflows/overview.md)<br>"
                "[Workflow details](../workflows/overview.md)",
                "[Workflow overview](../workflows/overview.md)은 구조 결정 뒤의 실행 흐름을 설명한다.",
            ),
            encoding="utf-8",
        )
        semantic = project_context_update.collect_semantic_relationships(
            self.root, concepts
        )

        self.assertEqual(evidence_only["neighbors"][concepts[0]], [])
        self.assertEqual(bare_list["neighbors"][concepts[0]], [])
        self.assertEqual(html_bare_list["neighbors"][concepts[0]], [])
        self.assertEqual(semantic["outgoing"][concepts[0]], [workflows_rel])
        self.assertEqual(semantic["incoming"][workflows_rel], [concepts[0]])

    def test_navigation_only_links_do_not_create_semantic_relationships(self):
        self.write_multi_context()
        architecture_rel = "docs/project-context/architecture/overview.md"
        workflows_rel = "docs/project-context/workflows/overview.md"
        architecture = self.root / architecture_rel
        baseline = architecture.read_text(encoding="utf-8")

        for navigation in (
            "관련 문서: [흐름](../workflows/overview.md), "
            "[상세](../workflows/overview.md)",
            "[흐름](../workflows/overview.md)&nbsp;"
            "[상세](../workflows/overview.md)",
            "[흐름](../workflows/overview.md)<!-- nav -->"
            "[상세](../workflows/overview.md)",
        ):
            with self.subTest(navigation=navigation):
                architecture.write_text(
                    baseline.replace(
                        "## 근거", f"## 관련 문서\n\n{navigation}\n\n## 근거"
                    ),
                    encoding="utf-8",
                )
                relationships = (
                    project_context_update.collect_semantic_relationships(
                        self.root, [architecture_rel, workflows_rel]
                    )
                )

                self.assertEqual(relationships["outgoing"][architecture_rel], [])

    def test_navigation_labels_are_language_independent(self):
        self.write_multi_context()
        architecture_rel = "docs/project-context/architecture/overview.md"
        workflows_rel = "docs/project-context/workflows/overview.md"
        architecture = self.root / architecture_rel
        baseline = architecture.read_text(encoding="utf-8")
        links = (
            "[흐름](../workflows/overview.md), "
            "[상세](../workflows/overview.md)"
        )

        for navigation in (
            f"Related docs: {links}",
            f"Related links {links}",
            f"Related pages: {links}",
            "Related pages: [흐름](../workflows/overview.md) and "
            "[상세](../workflows/overview.md)",
            "Related pages: [흐름](../workflows/overview.md) plus "
            "[상세](../workflows/overview.md)",
            "Pages connexes: [흐름](../workflows/overview.md) et "
            "[상세](../workflows/overview.md)",
            f"Links: {links}",
            "Links: [흐름](../workflows/overview.md) or "
            "[상세](../workflows/overview.md)",
            "Links: [흐름](../workflows/overview.md)",
            f"References {links}",
            f"See also {links}",
            f"Documentos relacionados: {links}",
            "Documentos relacionados: [흐름](../workflows/overview.md) y "
            "[상세](../workflows/overview.md)",
            "Documentos relacionados: [흐름](../workflows/overview.md) e "
            "[상세](../workflows/overview.md)",
            f"関連文書： {links}",
            "関連文書： [흐름](../workflows/overview.md) と "
            "[상세](../workflows/overview.md)",
            "関連文書： [흐름](../workflows/overview.md) および "
            "[상세](../workflows/overview.md)",
            "관련 문서: [흐름](../workflows/overview.md) 및 "
            "[상세](../workflows/overview.md)",
        ):
            with self.subTest(navigation=navigation):
                architecture.write_text(
                    baseline.replace(
                        "## 근거", f"## 관련 문서\n\n{navigation}\n\n## 근거"
                    ),
                    encoding="utf-8",
                )
                relationships = (
                    project_context_update.collect_semantic_relationships(
                        self.root, [architecture_rel, workflows_rel]
                    )
                )
                self.assertEqual(relationships["outgoing"][architecture_rel], [])

        for sentence in (
            "The flow depends on [Workflow](../workflows/overview.md).",
            "Dependency: [Workflow](../workflows/overview.md) controls recovery.",
            "Related pages: [Workflow](../workflows/overview.md) and "
            "the fallback handles recovery.",
            "Pages connexes: [Workflow](../workflows/overview.md) et "
            "[Details](../workflows/overview.md) remain synchronized.",
            "The service calls [Workflow](../workflows/overview.md) before "
            "[Fallback](../workflows/overview.md)",
        ):
            with self.subTest(sentence=sentence):
                architecture.write_text(
                    baseline.replace(
                        "## 근거", f"## 관련 문서\n\n{sentence}\n\n## 근거"
                    ),
                    encoding="utf-8",
                )
                relationships = (
                    project_context_update.collect_semantic_relationships(
                        self.root, [architecture_rel, workflows_rel]
                    )
                )
                self.assertEqual(
                    relationships["outgoing"][architecture_rel], [workflows_rel]
                )

    def test_semantic_relation_labels_without_trailing_prose_create_relationships(self):
        self.write_multi_context()
        architecture_rel = "docs/project-context/architecture/overview.md"
        workflows_rel = "docs/project-context/workflows/overview.md"
        architecture = self.root / architecture_rel
        baseline = architecture.read_text(encoding="utf-8")

        for sentence in (
            "Depends on: [Workflow](../workflows/overview.md)",
            "Depends on: [Workflow](../workflows/overview.md), "
            "[Fallback](../workflows/overview.md)",
            "Calls: [Payment service](../workflows/overview.md)",
            "**Depends on:** [Workflow](../workflows/overview.md)",
            "**Depends on:** [Workflow](../workflows/overview.md) and "
            "[Fallback](../workflows/overview.md)",
            "**Depends on:** [Workflow](../workflows/overview.md) plus "
            "[Fallback](../workflows/overview.md)",
            "__Calls:__ [Payment service](../workflows/overview.md)",
            "**Depends on**: [Workflow](../workflows/overview.md)",
            "__Calls__: [Payment service](../workflows/overview.md)",
        ):
            with self.subTest(sentence=sentence):
                architecture.write_text(
                    baseline.replace(
                        "## 근거", f"## 관련 문서\n\n{sentence}\n\n## 근거"
                    ),
                    encoding="utf-8",
                )
                relationships = (
                    project_context_update.collect_semantic_relationships(
                        self.root, [architecture_rel, workflows_rel]
                    )
                )
                self.assertEqual(
                    relationships["outgoing"][architecture_rel], [workflows_rel]
                )

    def test_source_affected_page_adds_semantic_one_hop_review_candidate(self):
        self.write_multi_context()
        architecture = self.root / "docs" / "project-context" / "architecture" / "overview.md"
        workflows = self.root / "docs" / "project-context" / "workflows" / "overview.md"
        architecture.write_text(
            architecture.read_text(encoding="utf-8").replace(
                "## 근거",
                "**Depends on:** [Workflow overview](../workflows/overview.md) and "
                "[Workflow details](../workflows/overview.md)\n\n## 근거",
            ),
            encoding="utf-8",
        )
        workflows.write_text(
            workflows.read_text(encoding="utf-8").replace(
                "- [Entrypoint](../../../app.py)", "- [README](../../../README.md)"
            ),
            encoding="utf-8",
        )
        project_context_update.sync_context_index(
            self.root, project_context_update.DEFAULT_DOC
        )
        self.record_and_commit_context("docs: add linked wiki")
        before_hash = project_context_update.docs_content_hash(
            self.root,
            project_context_update.discover_docs(
                self.root, project_context_update.DEFAULT_DOC
            ),
        )
        project_context_update.record_metadata(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
            "update",
            True,
            before_hash,
        )
        (self.root / "app.py").write_text("print('changed')\n", encoding="utf-8")
        self.git("add", "app.py")
        self.git("commit", "-m", "change committed source")

        plan = project_context_update.build_plan(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
        )

        architecture_rel = "docs/project-context/architecture/overview.md"
        workflows_rel = "docs/project-context/workflows/overview.md"
        self.assertIn(architecture_rel, plan["affected_docs"])
        self.assertEqual(
            plan["related_review_candidates"],
            {architecture_rel: [workflows_rel]},
        )

    def test_changed_page_hash_adds_incoming_semantic_review_candidate(self):
        self.write_multi_context()
        architecture = self.root / "docs" / "project-context" / "architecture" / "overview.md"
        workflows = self.root / "docs" / "project-context" / "workflows" / "overview.md"
        architecture.write_text(
            architecture.read_text(encoding="utf-8").replace(
                "## 근거",
                "[Workflow overview](../workflows/overview.md)은 구조의 실행 순서를 설명한다.\n\n## 근거",
            ),
            encoding="utf-8",
        )
        project_context_update.sync_context_index(
            self.root, project_context_update.DEFAULT_DOC
        )
        self.record()
        workflows.write_text(
            workflows.read_text(encoding="utf-8").replace(
                "# Workflow Overview", "# Workflow Overview\n\n검토할 규칙이 바뀌었다."
            ),
            encoding="utf-8",
        )

        plan = project_context_update.build_plan(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
        )

        architecture_rel = "docs/project-context/architecture/overview.md"
        workflows_rel = "docs/project-context/workflows/overview.md"
        self.assertIn(workflows_rel, plan["changed_context_pages"])
        self.assertEqual(
            plan["related_review_candidates"],
            {workflows_rel: [architecture_rel]},
        )

    def test_sync_index_is_deterministic_and_multi_page_validates(self):
        context = self.write_multi_context()

        first = project_context_update.sync_context_index(
            self.root, project_context_update.DEFAULT_DOC
        )
        first_markdown = context.read_text(encoding="utf-8")
        second = project_context_update.sync_context_index(
            self.root, project_context_update.DEFAULT_DOC
        )
        self.record()
        code, messages, warnings = validate_project_context.validate(
            self.root, validate_project_context.DEFAULT_DOC
        )

        self.assertTrue(first["changed"])
        self.assertFalse(second["changed"])
        self.assertLess(
            first_markdown.index("[Architecture]"),
            first_markdown.index("[Workflows]"),
        )
        self.assertIn("읽을 때: 모듈 소유권이나 시작 흐름 변경", first_markdown)
        self.assertEqual(code, 0, (messages, warnings))
        self.assertFalse(any("testing guidance" in warning for warning in warnings))
        self.assertFalse(any("workflow/domain guidance" in warning for warning in warnings))

    def test_sync_index_creates_missing_area_index(self):
        self.write_multi_context()
        missing_index = (
            self.root / "docs" / "project-context" / "architecture" / "index.md"
        )
        missing_index.unlink()

        result = project_context_update.sync_context_index(
            self.root, project_context_update.DEFAULT_DOC
        )
        created = missing_index.read_text(encoding="utf-8")
        self.record()
        code, messages, warnings = validate_project_context.validate(
            self.root, validate_project_context.DEFAULT_DOC
        )

        self.assertIn(
            "docs/project-context/architecture/index.md",
            result["created_indexes"],
        )
        self.assertIn("generated_by: project-context-index", created)
        self.assertIn("[Architecture Overview](overview.md)", created)
        self.assertEqual(code, 0, (messages, warnings))

    def test_generated_area_index_uses_one_area_suffix(self):
        singular = project_context_update.new_area_index_markdown("domain")
        custom = project_context_update.new_area_index_markdown("custom-area")

        self.assertIn("title: 도메인", singular)
        self.assertIn("description: 도메인 영역의 프로젝트 컨텍스트", singular)
        self.assertIn("description: custom area 영역의 프로젝트 컨텍스트", custom)
        self.assertNotIn("영역 영역", singular)
        self.assertNotIn("영역 영역", custom)

    def test_legacy_wiki_migration_is_read_only_until_applied(self):
        self.write_legacy_multi_context()
        before = {
            path.relative_to(self.root).as_posix(): path.read_bytes()
            for path in sorted((self.root / "docs").rglob("*"))
            if path.is_file()
        }

        plan = project_context_update.build_wiki_migration(
            self.root, project_context_update.DEFAULT_DOC
        )
        update_plan = project_context_update.build_plan(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
        )
        after = {
            path.relative_to(self.root).as_posix(): path.read_bytes()
            for path in sorted((self.root / "docs").rglob("*"))
            if path.is_file()
        }

        self.assertEqual(before, after)
        self.assertEqual(plan["from_schema_version"], 1)
        self.assertEqual(plan["to_schema_version"], 2)
        self.assertEqual(update_plan["recommended_action"], "migrate-wiki-schema")
        self.assertTrue(update_plan["migration_required"])
        self.assertEqual(
            plan["moves"]["docs/project-context/architecture.md"],
            "docs/project-context/architecture/overview.md",
        )
        self.assertEqual(len(plan["created_indexes"]), 2)

    def test_wiki_migration_ignores_dirty_source_and_preserves_it(self):
        self.write_legacy_multi_context()
        (self.root / "app.py").write_text("print('dirty')\n", encoding="utf-8")
        self.write_reviewed_local_context_plan()

        result = project_context_update.apply_wiki_migration(
            self.root, project_context_update.DEFAULT_DOC, "update"
        )

        self.assertTrue(result["applied"])
        self.assertTrue(
            (self.root / "docs/project-context/architecture/overview.md").is_file()
        )
        self.assertEqual((self.root / "app.py").read_text(encoding="utf-8"), "print('dirty')\n")

    def test_wiki_migration_requires_review_for_existing_local_drift(self):
        gitignore = self.root / ".gitignore"
        gitignore.write_text("docs/\n", encoding="utf-8")
        self.git("add", ".gitignore")
        self.git("commit", "-m", "ignore local docs")
        self.write_legacy_multi_context()
        docs = project_context_update.discover_docs(
            self.root, project_context_update.DEFAULT_DOC
        )
        inventory = project_context_update.wiki_inventory(
            docs,
            project_context_update.DEFAULT_DOC,
            require_indexes=False,
        )
        pages = [
            project_context_update.DEFAULT_DOC,
            *inventory["concepts"],
            *inventory["flat_pages"],
        ]
        source_commit = self.git("rev-parse", "HEAD")
        candidates = project_context_coverage.coverage_candidates_at_commit(
            self.root, source_commit
        )
        coverage = project_context_update.coverage_resolutions_for_plan(
            self.root, candidates, pages, None
        )
        metadata = {
            "generator": project_context_update.GENERATOR,
            "generator_version": "21",
            "schema_version": 1,
            "updated_at": "2026-07-20T00:00:00.000Z",
            "run_mode": "update",
            "source_commit": source_commit,
            "source_commit_short": source_commit[:7],
            "reviewed_commit": source_commit,
            "primary_doc": project_context_update.DEFAULT_DOC,
            "pages": pages,
            "indexes": [],
            "doc_sources": project_context_update.collect_doc_sources(
                self.root, pages
            ),
            "doc_hashes": project_context_update.page_content_hashes(
                self.root, pages
            ),
            "index_hashes": {},
            "unmapped_resolutions": [],
            "coverage_version": project_context_update.COVERAGE_VERSION,
            "coverage_resolutions": coverage,
            "content_hash": project_context_update.docs_content_hash(
                self.root, docs
            ),
        }
        metadata_path = self.root / project_context_update.DEFAULT_METADATA
        metadata_path.write_text(json.dumps(metadata), encoding="utf-8")
        legacy_rel = "docs/project-context/architecture.md"
        legacy = self.root / legacy_rel
        legacy.write_text(
            legacy.read_text(encoding="utf-8")
            + "\n이전 브랜치 정책을 의도적으로 보존한다.\n",
            encoding="utf-8",
        )

        plan = project_context_update.build_plan(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
        )

        self.assertIn(legacy_rel, plan["local_only_context_drift"])
        with self.assertRaisesRegex(
            ValueError, "local-only context page must be reviewed or removed"
        ):
            project_context_update.apply_wiki_migration(
                self.root, project_context_update.DEFAULT_DOC, "update"
            )

        plan_path = project_context_update.write_temp_plan(
            self.root, project_context_update.DEFAULT_TEMP_PLAN, plan
        )
        self.review_local_context_plan(plan_path)
        result = project_context_update.apply_wiki_migration(
            self.root, project_context_update.DEFAULT_DOC, "update"
        )
        migrated = self.root / "docs/project-context/architecture/overview.md"
        code, messages, warnings = validate_project_context.validate(
            self.root, validate_project_context.DEFAULT_DOC
        )

        self.assertTrue(result["plan_deleted"])
        self.assertFalse(plan_path.exists())
        self.assertIn(
            "이전 브랜치 정책을 의도적으로 보존한다.",
            migrated.read_text(encoding="utf-8"),
        )
        self.assertEqual(code, 0, (messages, warnings))

    def test_wiki_migration_defers_uncovered_candidate_to_coverage_plan(self):
        script = self.root / "scripts" / "deploy.sh"
        script.parent.mkdir()
        script.write_text("#!/bin/sh\n", encoding="utf-8")
        self.git("add", "scripts/deploy.sh")
        self.git("commit", "-m", "add deployment script")
        self.write_legacy_multi_context()
        self.write_reviewed_local_context_plan()

        result = project_context_update.apply_wiki_migration(
            self.root, project_context_update.DEFAULT_DOC, "update"
        )
        metadata_path = self.root / project_context_update.DEFAULT_METADATA
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))

        self.assertTrue(result["applied"])
        self.assertTrue(result["coverage_pending"])
        scripts_coverage = next(
            entry
            for entry in metadata["coverage_resolutions"]
            if entry["id"] == "tree:scripts"
        )
        self.assertEqual(scripts_coverage["resolution"], "pending")
        self.assertRegex(scripts_coverage["fingerprint"], r"^[0-9a-f]{64}$")

        plan = project_context_update.build_plan(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
        )
        plan_path = project_context_update.write_temp_plan(
            self.root, project_context_update.DEFAULT_TEMP_PLAN, plan
        )
        self.ignore_coverage_in_plan(plan_path, "tree:scripts")
        before_hash = project_context_update.docs_content_hash(
            self.root,
            project_context_update.discover_docs(
                self.root, project_context_update.DEFAULT_DOC
            ),
        )

        project_context_update.finalize_context(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
            "update",
            True,
            before_hash,
            source_commit=self.git("rev-parse", "HEAD"),
        )
        code, messages, warnings = validate_project_context.validate(
            self.root, validate_project_context.DEFAULT_DOC
        )

        self.assertEqual(code, 0, (messages, warnings))

    def test_migrate_cli_reports_pending_coverage_next_action(self):
        script = self.root / "scripts" / "deploy.sh"
        script.parent.mkdir()
        script.write_text("#!/bin/sh\n", encoding="utf-8")
        self.git("add", "scripts/deploy.sh")
        self.git("commit", "-m", "add deployment script")
        self.write_legacy_multi_context()
        self.write_reviewed_local_context_plan()

        completed = self.run_script(
            "project_context_update.py",
            "migrate",
            self.root,
            "--apply",
            "--mode",
            "update",
        )

        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertIn("coverage review pending", completed.stdout)

    def test_migrate_cli_reports_pending_spring_domain_next_action(self):
        spring_paths = {
            "build.gradle": "plugins { id 'org.springframework.boot' version '3.5.0' }\n",
            "src/main/java/com/example/ExampleApplication.java": (
                "package com.example;\n@SpringBootApplication class ExampleApplication {}\n"
            ),
            "src/main/java/com/example/vendor/VendorController.java": (
                "package com.example.vendor;\n@RestController class VendorController {}\n"
            ),
        }
        self.commit_files(spring_paths, "add Spring domain")
        self.write_legacy_multi_context()
        self.write_reviewed_local_context_plan()

        completed = self.run_script(
            "project_context_update.py",
            "migrate",
            self.root,
            "--apply",
            "--mode",
            "update",
        )

        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertIn("Spring domain review pending", completed.stdout)
        self.assertIn("write-plan", completed.stdout)
        self.assertIn("finalize", completed.stdout)
        code, messages, warnings = validate_project_context.validate(
            self.root, validate_project_context.DEFAULT_DOC
        )

        self.assertEqual(code, 1, (messages, warnings))
        self.assertTrue(
            any("invalid coverage resolution entry" in message for message in messages)
        )

    def test_wiki_migration_allows_ignored_local_only_docs(self):
        gitignore = self.root / ".gitignore"
        gitignore.write_text("docs/\n", encoding="utf-8")
        self.git("add", ".gitignore")
        self.git("commit", "-m", "ignore docs")
        self.write_legacy_multi_context()
        self.write_reviewed_local_context_plan()

        result = project_context_update.apply_wiki_migration(
            self.root, project_context_update.DEFAULT_DOC, "update"
        )
        code, messages, warnings = validate_project_context.validate(
            self.root, validate_project_context.DEFAULT_DOC
        )

        self.assertTrue(result["applied"])
        self.assertEqual(code, 0, messages)
        self.assertTrue(any("local-only" in warning for warning in warnings))
        self.assertEqual(gitignore.read_text(encoding="utf-8"), "docs/\n")

    def test_wiki_migration_rolls_back_partial_destination_write(self):
        self.write_legacy_multi_context()
        self.write_reviewed_local_context_plan()
        before = self.snapshot_docs_tree()
        failure_target = (
            self.root / "docs/project-context/workflows/overview.md"
        )
        atomic_write_text = project_context_update.atomic_write_text

        def fail_workflow_write(path, markdown):
            if path == failure_target:
                raise OSError("forced migration write failure")
            atomic_write_text(path, markdown)

        with mock.patch.object(
            project_context_update,
            "atomic_write_text",
            side_effect=fail_workflow_write,
        ):
            with self.assertRaisesRegex(OSError, "forced migration write failure"):
                project_context_update.apply_wiki_migration(
                    self.root, project_context_update.DEFAULT_DOC, "update"
                )

        self.assertEqual(self.snapshot_docs_tree(), before)
        result = project_context_update.apply_wiki_migration(
            self.root, project_context_update.DEFAULT_DOC, "update"
        )
        self.assertTrue(result["applied"])

    def test_wiki_migration_rolls_back_after_metadata_failure(self):
        self.write_legacy_multi_context()
        self.write_reviewed_local_context_plan()
        before = self.snapshot_docs_tree()

        with mock.patch.object(
            project_context_update,
            "record_metadata",
            side_effect=OSError("forced metadata failure"),
        ):
            with self.assertRaisesRegex(OSError, "forced metadata failure"):
                project_context_update.apply_wiki_migration(
                    self.root, project_context_update.DEFAULT_DOC, "update"
                )

        self.assertEqual(self.snapshot_docs_tree(), before)
        result = project_context_update.apply_wiki_migration(
            self.root, project_context_update.DEFAULT_DOC, "update"
        )
        self.assertTrue(result["applied"])

    def test_legacy_wiki_migration_preserves_content_and_rewrites_links(self):
        self.write_legacy_multi_context()
        self.write_reviewed_local_context_plan()

        result = project_context_update.apply_wiki_migration(
            self.root, project_context_update.DEFAULT_DOC, "update"
        )
        architecture = self.root / "docs" / "project-context" / "architecture" / "overview.md"
        workflows = self.root / "docs" / "project-context" / "workflows" / "overview.md"
        home = (self.root / "docs" / "project-context.md").read_text(encoding="utf-8")
        architecture_markdown = architecture.read_text(encoding="utf-8")
        workflows_markdown = workflows.read_text(encoding="utf-8")
        metadata = json.loads(
            (self.root / project_context_update.DEFAULT_METADATA).read_text(
                encoding="utf-8"
            )
        )
        code, messages, warnings = validate_project_context.validate(
            self.root, validate_project_context.DEFAULT_DOC
        )

        self.assertTrue(result["applied"])
        self.assertFalse((self.root / "docs" / "project-context" / "architecture.md").exists())
        self.assertIn("custom_field: preserve-me", architecture_markdown)
        self.assertIn("type: concept", architecture_markdown)
        self.assertIn("[Entrypoint](../../../app.py)", architecture_markdown)
        self.assertIn("[Project context](../../project-context.md)", architecture_markdown)
        self.assertIn("[Architecture](../architecture/overview.md)", workflows_markdown)
        self.assertIn("[아키텍처](project-context/architecture/index.md)", home)
        self.assertIn("custom_home: preserve-me", home)
        self.assertEqual(metadata["schema_version"], 2)
        self.assertEqual(metadata["pages"], result["pages"])
        self.assertEqual(metadata["indexes"], result["indexes"])
        self.assertEqual(code, 0, (messages, warnings))

    def test_legacy_wiki_migration_normalizes_v1_primary_metadata(self):
        context = self.write_legacy_multi_context()
        full_head = self.git("rev-parse", "HEAD")
        context.write_text(
            context.read_text(encoding="utf-8")
            .replace(f"source_commit: {full_head}", f"source_commit: {full_head[:7]}")
            .replace(
                "updated_at: 2026-07-20T00:00:00.000Z",
                "updated_at: 2026-07-20T09:00:00+09:00",
            ),
            encoding="utf-8",
        )
        self.write_reviewed_local_context_plan()

        result = project_context_update.apply_wiki_migration(
            self.root, project_context_update.DEFAULT_DOC, "update"
        )
        fields = project_context_update.parse_frontmatter(
            context.read_text(encoding="utf-8")
        )
        code, messages, warnings = validate_project_context.validate(
            self.root, validate_project_context.DEFAULT_DOC
        )

        self.assertTrue(result["applied"])
        self.assertEqual(fields["source_commit"], full_head)
        self.assertEqual(fields["updated_at"], "2026-07-20T00:00:00.000Z")
        self.assertEqual(code, 0, (messages, warnings))

    def test_wiki_migration_does_not_claim_unreviewed_source_commits(self):
        self.write_legacy_multi_context()
        documented_commit = self.git("rev-parse", "HEAD")
        (self.root / "app.py").write_text("print('unreviewed')\n", encoding="utf-8")
        self.git("add", "app.py")
        self.git("commit", "-m", "unreviewed source change")
        self.write_reviewed_local_context_plan()

        project_context_update.apply_wiki_migration(
            self.root, project_context_update.DEFAULT_DOC, "update"
        )
        metadata = json.loads(
            (self.root / project_context_update.DEFAULT_METADATA).read_text(
                encoding="utf-8"
            )
        )

        self.assertEqual(metadata["source_commit"], documented_commit)
        self.assertEqual(metadata["reviewed_commit"], documented_commit)

    def test_home_only_legacy_metadata_migrates_without_creating_empty_areas(self):
        self.write_context()
        metadata = self.record()
        metadata.pop("schema_version")
        metadata["docs"] = metadata.pop("pages")
        metadata.pop("indexes")
        metadata_path = self.root / project_context_update.DEFAULT_METADATA
        metadata_path.write_text(json.dumps(metadata), encoding="utf-8")

        result = project_context_update.apply_wiki_migration(
            self.root, project_context_update.DEFAULT_DOC, "update"
        )
        persisted = json.loads(metadata_path.read_text(encoding="utf-8"))
        code, messages, warnings = validate_project_context.validate(
            self.root, validate_project_context.DEFAULT_DOC
        )

        self.assertEqual(result["moves"], {})
        self.assertEqual(result["created_indexes"], [])
        self.assertEqual(persisted["schema_version"], 2)
        self.assertEqual(persisted["pages"], [project_context_update.DEFAULT_DOC])
        self.assertEqual(persisted["indexes"], [])
        self.assertFalse((self.root / "docs" / "project-context" / "index.md").exists())
        self.assertEqual(code, 0, (messages, warnings))

    def test_legacy_wiki_migration_rejects_destination_collision(self):
        self.write_legacy_multi_context()
        collision = self.root / "docs" / "project-context" / "architecture" / "overview.md"
        collision.parent.mkdir()
        collision.write_text("do not overwrite\n", encoding="utf-8")

        with self.assertRaisesRegex(ValueError, "migration destination already exists"):
            project_context_update.build_wiki_migration(
                self.root, project_context_update.DEFAULT_DOC
            )

        self.assertEqual(collision.read_text(encoding="utf-8"), "do not overwrite\n")

    def test_wiki_migration_rejects_unknown_future_schema(self):
        self.write_context()
        self.record()
        metadata_path = self.root / project_context_update.DEFAULT_METADATA
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        metadata["schema_version"] = 3
        metadata_path.write_text(json.dumps(metadata), encoding="utf-8")

        with self.assertRaisesRegex(ValueError, "unsupported.*schema_version: 3"):
            project_context_update.build_wiki_migration(
                self.root, project_context_update.DEFAULT_DOC
            )

    def test_sync_index_requires_complete_subpage_metadata(self):
        self.write_multi_context()
        workflow_path = self.root / "docs" / "project-context" / "workflows" / "overview.md"
        workflow_path.write_text(
            workflow_path.read_text(encoding="utf-8").replace(
                "read_when: 실행 흐름의 구현 근거 확인\n", ""
            ),
            encoding="utf-8",
        )

        with self.assertRaisesRegex(ValueError, "missing context metadata: read_when"):
            project_context_update.sync_context_index(
                self.root, project_context_update.DEFAULT_DOC
            )

    def test_sync_index_ignores_dirty_source_and_preserves_it(self):
        context = self.write_multi_context()
        project_context_update.sync_context_index(
            self.root, project_context_update.DEFAULT_DOC
        )
        architecture = (
            self.root
            / "docs"
            / "project-context"
            / "architecture"
            / "overview.md"
        )
        architecture.write_text(
            architecture.read_text(encoding="utf-8").replace(
                "description: 모듈 구조와 진입점 상세",
                "description: 모듈 경계와 애플리케이션 진입점 상세",
            ),
            encoding="utf-8",
        )
        architecture_index = (
            self.root / "docs/project-context/architecture/index.md"
        )
        original_home = context.read_bytes()
        original_index = architecture_index.read_bytes()
        (self.root / "app.py").write_text("print('dirty')\n", encoding="utf-8")

        result = project_context_update.sync_context_index(
            self.root, project_context_update.DEFAULT_DOC
        )

        self.assertEqual(context.read_bytes(), original_home)
        self.assertNotEqual(architecture_index.read_bytes(), original_index)
        self.assertTrue(result["changed"])
        self.assertEqual((self.root / "app.py").read_text(encoding="utf-8"), "print('dirty')\n")

    def test_sync_index_allows_ignored_local_only_docs(self):
        gitignore = self.root / ".gitignore"
        gitignore.write_text("docs/\n", encoding="utf-8")
        self.git("add", ".gitignore")
        self.git("commit", "-m", "ignore docs")
        self.write_multi_context()

        result = project_context_update.sync_context_index(
            self.root, project_context_update.DEFAULT_DOC
        )

        self.assertTrue(result["changed"])
        self.assertTrue(
            (self.root / "docs/project-context/architecture/index.md").is_file()
        )
        self.assertEqual(gitignore.read_text(encoding="utf-8"), "docs/\n")

    def test_sync_index_allows_dirty_source_when_nothing_would_change(self):
        self.write_multi_context()
        project_context_update.sync_context_index(
            self.root, project_context_update.DEFAULT_DOC
        )
        (self.root / "app.py").write_text("print('dirty')\n", encoding="utf-8")

        result = project_context_update.sync_context_index(
            self.root, project_context_update.DEFAULT_DOC
        )

        self.assertFalse(result["changed"])

    def test_sync_index_rolls_back_partial_index_writes(self):
        context = self.write_multi_context()
        project_context_update.sync_context_index(
            self.root, project_context_update.DEFAULT_DOC
        )
        architecture = (
            self.root
            / "docs"
            / "project-context"
            / "architecture"
            / "overview.md"
        )
        workflows = (
            self.root
            / "docs"
            / "project-context"
            / "workflows"
            / "overview.md"
        )
        architecture.write_text(
            architecture.read_text(encoding="utf-8").replace(
                "description: 모듈 구조와 진입점 상세",
                "description: 모듈 경계와 애플리케이션 진입점 상세",
            ),
            encoding="utf-8",
        )
        workflows.write_text(
            workflows.read_text(encoding="utf-8").replace(
                "description: 주요 실행 흐름 상세",
                "description: 주요 실행·복구 흐름 상세",
            ),
            encoding="utf-8",
        )
        index_paths = [
            context,
            self.root / "docs/project-context/architecture/index.md",
            self.root / "docs/project-context/workflows/index.md",
        ]
        originals = {path: path.read_bytes() for path in index_paths}
        atomic_write_text = project_context_update.atomic_write_text
        write_count = 0

        def fail_second_write(path, markdown):
            nonlocal write_count
            write_count += 1
            if write_count == 2:
                raise OSError("forced index write failure")
            atomic_write_text(path, markdown)

        with mock.patch.object(
            project_context_update,
            "atomic_write_text",
            side_effect=fail_second_write,
        ):
            with self.assertRaisesRegex(OSError, "forced index write failure"):
                project_context_update.sync_context_index(
                    self.root, project_context_update.DEFAULT_DOC
                )

        self.assertGreaterEqual(write_count, 2)
        for path, original in originals.items():
            self.assertEqual(path.read_bytes(), original)

    def test_validator_detects_stale_deterministic_index(self):
        self.write_multi_context()
        project_context_update.sync_context_index(
            self.root, project_context_update.DEFAULT_DOC
        )
        architecture_path = self.root / "docs" / "project-context" / "architecture" / "overview.md"
        architecture_path.write_text(
            architecture_path.read_text(encoding="utf-8").replace(
                "description: 모듈 구조와 진입점 상세",
                "description: 모듈 경계와 애플리케이션 진입점 상세",
            ),
            encoding="utf-8",
        )
        docs = validate_project_context.discover_docs(
            self.root, validate_project_context.DEFAULT_DOC
        )

        errors, _ = validate_project_context.validate_deterministic_context_index(
            self.root, validate_project_context.DEFAULT_DOC, docs
        )

        self.assertTrue(any("deterministic context index is stale" in error for error in errors))

    def test_validator_does_not_warn_for_tracked_context_matching_ignore_rule(self):
        self.write_context()
        self.record_and_commit_context("docs: add project context")
        (self.root / ".gitignore").write_text("docs/\n", encoding="utf-8")
        self.git("add", ".gitignore")
        self.git("commit", "-m", "ignore docs")

        code, messages, warnings = validate_project_context.validate(
            self.root, validate_project_context.DEFAULT_DOC
        )

        self.assertEqual(code, 0, messages)
        self.assertFalse(any("local-only" in warning for warning in warnings))

    def test_validator_does_not_warn_for_tracked_agent_matching_ignore_rule(self):
        self.write_context()
        self.record_and_commit_context("docs: add project context")
        (self.root / ".gitignore").write_text("AGENTS.md\n", encoding="utf-8")
        self.git("add", ".gitignore")
        self.git("commit", "-m", "ignore tracked agent entrypoint")

        code, messages, warnings = validate_project_context.validate(
            self.root, validate_project_context.DEFAULT_DOC
        )

        self.assertEqual(code, 0, messages)
        self.assertFalse(any("AGENTS.md" in warning for warning in warnings))

    def test_validator_warns_for_local_only_ignored_agent_entrypoint(self):
        (self.root / ".gitignore").write_text("AGENTS.md\n", encoding="utf-8")
        self.git("add", ".gitignore")
        self.git("commit", "-m", "ignore agent entrypoint")
        self.write_context()
        self.record()

        code, messages, warnings = validate_project_context.validate(
            self.root, validate_project_context.DEFAULT_DOC
        )

        self.assertEqual(code, 0, messages)
        self.assertTrue(any("AGENTS.md" in warning for warning in warnings))

    def test_plan_does_not_call_a_committed_stale_index_no_op(self):
        self.write_multi_context()
        project_context_update.sync_context_index(
            self.root, project_context_update.DEFAULT_DOC
        )
        self.record()
        self.git("add", "AGENTS.md", "docs")
        self.git("commit", "-m", "docs: add multi-page context")
        architecture = self.root / "docs" / "project-context" / "architecture" / "overview.md"
        architecture.write_text(
            architecture.read_text(encoding="utf-8").replace(
                "description: 모듈 구조와 진입점 상세",
                "description: 모듈 경계와 애플리케이션 진입점 상세",
            ),
            encoding="utf-8",
        )
        self.git("add", "docs/project-context/architecture/overview.md")
        self.git("commit", "-m", "docs: change context index metadata")

        plan = project_context_update.build_plan(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
        )

        self.assertEqual(plan["recommended_action"], "review-generated-doc-changes")
        self.assertTrue(plan["metadata_document_state_stale"])
        self.assertTrue(plan["context_index_stale"])
        self.assertIn(
            "docs/project-context/architecture/overview.md",
            plan["generated_context_doc_changes"],
        )
        self.assertIn(
            project_context_update.DEFAULT_DOC,
            plan["generated_context_doc_changes"],
        )

    def test_sync_index_requires_exact_marker_pair(self):
        context = self.write_multi_context()
        missing_index = (
            self.root / "docs" / "project-context" / "workflows" / "index.md"
        )
        missing_index.unlink()
        context.write_text(
            context.read_text(encoding="utf-8").replace(
                "<!-- project-context:index:end -->", ""
            ),
            encoding="utf-8",
        )

        with self.assertRaisesRegex(ValueError, "exactly one start and end marker"):
            project_context_update.sync_context_index(
                self.root, project_context_update.DEFAULT_DOC
            )

        self.assertFalse(missing_index.exists())

    def test_sync_index_inserts_missing_home_marker_for_multi_page_init(self):
        context = self.write_multi_context()
        for index_path in (
            self.root / "docs" / "project-context"
        ).glob("*/index.md"):
            index_path.unlink()
        context.write_text(
            context.read_text(encoding="utf-8")
            .replace("<!-- project-context:index:start -->\n", "")
            .replace("<!-- project-context:index:end -->\n", ""),
            encoding="utf-8",
        )

        result = project_context_update.sync_context_index(
            self.root, project_context_update.DEFAULT_DOC
        )

        home = context.read_text(encoding="utf-8")
        self.assertEqual(home.count("<!-- project-context:index:start -->"), 1)
        self.assertEqual(home.count("<!-- project-context:index:end -->"), 1)
        self.assertEqual(
            result["created_indexes"],
            [
                "docs/project-context/architecture/index.md",
                "docs/project-context/workflows/index.md",
            ],
        )
        self.assertTrue(
            (self.root / "docs/project-context/architecture/index.md").is_file()
        )
        self.assertTrue(
            (self.root / "docs/project-context/workflows/index.md").is_file()
        )
        architecture_index = (
            self.root / "docs/project-context/architecture/index.md"
        ).read_text(encoding="utf-8")
        workflows_index = (
            self.root / "docs/project-context/workflows/index.md"
        ).read_text(encoding="utf-8")
        self.assertIn("title: 아키텍처", architecture_index)
        self.assertIn("# 아키텍처", architecture_index)
        self.assertIn("title: 워크플로", workflows_index)
        self.assertIn("# 워크플로", workflows_index)

    def test_sync_index_removes_home_marker_after_last_concept_is_deleted(self):
        context = self.write_multi_context()
        project_context_update.sync_context_index(
            self.root, project_context_update.DEFAULT_DOC
        )
        shutil.rmtree(self.root / project_context_update.DEFAULT_DOC_DIR)
        context.write_text(
            context.read_text(encoding="utf-8").replace(
                "mode: multi-page", "mode: single-page"
            ),
            encoding="utf-8",
        )
        docs = validate_project_context.discover_docs(
            self.root, validate_project_context.DEFAULT_DOC
        )

        stale_errors, _ = (
            validate_project_context.validate_deterministic_context_index(
                self.root, validate_project_context.DEFAULT_DOC, docs
            )
        )
        result = project_context_update.sync_context_index(
            self.root, project_context_update.DEFAULT_DOC
        )

        markdown = context.read_text(encoding="utf-8")
        self.assertTrue(
            any("home-only wiki must not contain" in error for error in stale_errors)
        )
        self.assertTrue(result["changed"])
        self.assertFalse(result["skipped"])
        self.assertEqual(result["changed_docs"], [project_context_update.DEFAULT_DOC])
        self.assertNotIn("<!-- project-context:index:start -->", markdown)
        self.assertNotIn("<!-- project-context:index:end -->", markdown)

    def test_sync_index_rejects_duplicate_concept_titles_across_areas(self):
        self.write_multi_context()
        workflows = (
            self.root / "docs" / "project-context" / "workflows" / "overview.md"
        )
        workflows.write_text(
            workflows.read_text(encoding="utf-8").replace(
                "title: Workflow Overview", "title: Architecture Overview"
            ),
            encoding="utf-8",
        )

        with self.assertRaisesRegex(ValueError, "duplicate concept title"):
            project_context_update.sync_context_index(
                self.root, project_context_update.DEFAULT_DOC
            )

    def test_subpages_require_multi_page_mode(self):
        context = self.write_multi_context()
        context.write_text(
            context.read_text(encoding="utf-8").replace(
                "mode: multi-page", "mode: single-page"
            ),
            encoding="utf-8",
        )
        docs = validate_project_context.discover_docs(
            self.root, validate_project_context.DEFAULT_DOC
        )

        errors, warnings = validate_project_context.validate_primary_mode(
            self.root, validate_project_context.DEFAULT_DOC, docs
        )

        self.assertTrue(any("mode must be multi-page" in error for error in errors))
        self.assertEqual(warnings, [])

    def test_primary_size_budgets_split_large_context(self):
        context = self.write_context()
        context.write_text(
            context.read_text(encoding="utf-8") + ("상세 흐름을 반복한다. " * 1000),
            encoding="utf-8",
        )

        single_errors, single_warnings = validate_project_context.validate_primary_size(
            self.root, validate_project_context.DEFAULT_DOC
        )
        context.write_text(
            context.read_text(encoding="utf-8").replace(
                "mode: single-page", "mode: multi-page"
            ),
            encoding="utf-8",
        )
        multi_errors, multi_warnings = validate_project_context.validate_primary_size(
            self.root, validate_project_context.DEFAULT_DOC
        )

        self.assertTrue(
            any("split into indexed concept pages" in error for error in single_errors)
        )
        self.assertEqual(single_warnings, [])
        self.assertTrue(any("keep the router" in error for error in multi_errors))
        self.assertEqual(multi_warnings, [])

    def test_plan_requires_structure_review_for_oversized_single_page(self):
        context = self.write_context()
        context.write_text(
            context.read_text(encoding="utf-8") + ("상세 흐름을 반복한다. " * 1000),
            encoding="utf-8",
        )
        self.record_and_commit_context("docs: add oversized project context")

        plan = project_context_update.build_plan(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
        )

        self.assertEqual(plan["recommended_action"], "review-document-structure")
        self.assertEqual(plan["required_actions"], ["review-document-structure"])
        self.assertTrue(plan["structure_review_required"])
        self.assertEqual(
            [issue["code"] for issue in plan["structure_issues"]],
            ["single-page-primary-too-large"],
        )

    def test_plan_requires_structure_review_for_oversized_multi_page_router(self):
        context = self.write_multi_context()
        project_context_update.sync_context_index(
            self.root, project_context_update.DEFAULT_DOC
        )
        context.write_text(
            context.read_text(encoding="utf-8") + ("라우터 상세를 반복한다. " * 500),
            encoding="utf-8",
        )
        self.record_and_commit_context("docs: add oversized context router")

        plan = project_context_update.build_plan(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
        )

        self.assertEqual(plan["recommended_action"], "review-document-structure")
        self.assertEqual(
            [issue["code"] for issue in plan["structure_issues"]],
            ["multi-page-primary-too-large"],
        )

    def test_plan_requires_structure_review_for_mode_document_count_mismatch(self):
        context = self.write_multi_context()
        project_context_update.sync_context_index(
            self.root, project_context_update.DEFAULT_DOC
        )
        context.write_text(
            context.read_text(encoding="utf-8").replace(
                "mode: multi-page", "mode: single-page"
            ),
            encoding="utf-8",
        )
        self.record_and_commit_context("docs: add mismatched project context")

        plan = project_context_update.build_plan(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
        )

        self.assertEqual(plan["recommended_action"], "review-document-structure")
        self.assertEqual(
            [issue["code"] for issue in plan["structure_issues"]],
            ["primary-mode-mismatch"],
        )

    def test_plan_requires_structure_review_for_invalid_primary_mode(self):
        context = self.write_context()
        context.write_text(
            context.read_text(encoding="utf-8").replace(
                "mode: single-page", "mode: invalid"
            ),
            encoding="utf-8",
        )
        self.record_and_commit_context("docs: add invalid project context mode")

        plan = project_context_update.build_plan(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
        )

        self.assertEqual(plan["recommended_action"], "review-document-structure")
        self.assertEqual(
            [issue["code"] for issue in plan["structure_issues"]],
            ["invalid-primary-mode"],
        )

    def test_structure_review_is_required_alongside_source_update(self):
        context = self.write_context()
        context.write_text(
            context.read_text(encoding="utf-8") + ("상세 흐름을 반복한다. " * 1000),
            encoding="utf-8",
        )
        self.record_and_commit_context("docs: add oversized project context")
        (self.root / "app.py").write_text("print('changed')\n", encoding="utf-8")
        self.git("add", "app.py")
        self.git("commit", "-m", "change committed source")

        plan = project_context_update.build_plan(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
        )

        self.assertEqual(plan["recommended_action"], "update-affected-docs")
        self.assertEqual(
            plan["required_actions"],
            ["update-affected-docs", "review-document-structure"],
        )
        self.assertTrue(plan["structure_review_required"])

    def test_temp_plan_does_not_trigger_structure_review(self):
        self.write_context()
        self.record()
        project_context_update.write_temp_plan(
            self.root,
            project_context_update.DEFAULT_TEMP_PLAN,
            {"recommended_action": "update-affected-docs", "docs": []},
        )

        issues = project_context_update.document_structure_issues(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.discover_docs(
                self.root, project_context_update.DEFAULT_DOC
            ),
        )

        self.assertEqual(issues, [])

    def test_invalid_metadata_is_not_accepted_as_valid(self):
        self.write_context()
        self.record()
        metadata_path = self.root / project_context_update.DEFAULT_METADATA
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        metadata.pop("content_hash")
        metadata.pop("pages")
        metadata_path.write_text(json.dumps(metadata), encoding="utf-8")

        code, messages, warnings = validate_project_context.validate(
            self.root, validate_project_context.DEFAULT_DOC
        )

        self.assertEqual(code, 1)
        self.assertTrue(any("missing content_hash" in message for message in messages))
        self.assertTrue(any("pages must be a string list" in message for message in messages))

    def test_primary_updated_at_requires_utc_millisecond_timestamp(self):
        context = self.write_context()
        context.write_text(
            context.read_text(encoding="utf-8").replace(
                "updated_at: 2026-07-20T00:00:00.000Z",
                "updated_at: 2026-07-22Tgarbage",
            ),
            encoding="utf-8",
        )
        self.record()

        code, messages, _ = validate_project_context.validate(
            self.root, validate_project_context.DEFAULT_DOC
        )

        self.assertEqual(code, 1)
        self.assertTrue(
            any("updated_at must be a UTC millisecond timestamp" in message for message in messages)
        )

    def test_updated_at_requires_a_real_utc_datetime(self):
        context = self.write_context()
        context.write_text(
            context.read_text(encoding="utf-8").replace(
                "updated_at: 2026-07-20T00:00:00.000Z",
                "updated_at: 2026-99-99T99:99:99.999Z",
            ),
            encoding="utf-8",
        )
        self.record()
        metadata_path = self.root / project_context_update.DEFAULT_METADATA
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        metadata["updated_at"] = "2026-99-99T99:99:99.999Z"
        metadata_path.write_text(json.dumps(metadata), encoding="utf-8")

        code, messages, _ = validate_project_context.validate(
            self.root, validate_project_context.DEFAULT_DOC
        )

        self.assertEqual(code, 1)
        self.assertEqual(
            sum(
                "updated_at must be a UTC millisecond timestamp" in message
                for message in messages
            ),
            2,
        )

    def test_planner_rejects_invalid_metadata_baseline(self):
        self.write_context()
        self.record()
        metadata_path = self.root / project_context_update.DEFAULT_METADATA
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        metadata["updated_at"] = "not-a-timestamp"
        metadata["run_mode"] = "unexpected"
        metadata_path.write_text(json.dumps(metadata), encoding="utf-8")

        plan = project_context_update.build_plan(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
        )

        self.assertIsNone(plan["last_update_metadata"])
        self.assertEqual(plan["previous_commit_source"], "docs/project-context.md")
        self.assertEqual(plan["previous_commit"], self.git("rev-parse", "HEAD"))

    def test_metadata_and_document_source_commits_must_match(self):
        self.write_context()
        self.record()
        original_commit = self.git("rev-parse", "HEAD")
        (self.root / "app.py").write_text("print('next')\n", encoding="utf-8")
        self.git("add", "app.py")
        self.git("commit", "-m", "change fixture")
        next_commit = self.git("rev-parse", "HEAD")
        metadata_path = self.root / project_context_update.DEFAULT_METADATA
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        metadata["source_commit"] = next_commit
        metadata["source_commit_short"] = next_commit[:7]
        metadata_path.write_text(json.dumps(metadata), encoding="utf-8")

        code, messages, warnings = validate_project_context.validate(
            self.root, validate_project_context.DEFAULT_DOC
        )

        self.assertNotEqual(original_commit, next_commit)
        self.assertEqual(code, 1)
        self.assertTrue(any("source_commit does not match" in message for message in messages))

    def test_unmarked_agent_section_is_preserved(self):
        agent_path = self.root / "AGENTS.md"
        custom = "# Rules\n\n## Project Context\n\nKEEP-CUSTOM-RULE\n"
        agent_path.write_text(custom, encoding="utf-8")
        self.git("add", "AGENTS.md")
        self.git("commit", "-m", "docs: add custom agent rules")

        status, changed = project_context_agents.ensure_file(
            agent_path, create_if_missing=False
        )
        first = agent_path.read_text(encoding="utf-8")
        second, second_changed = project_context_agents.replace_marked_section(first)

        self.assertEqual(status, "updated")
        self.assertTrue(changed)
        self.assertIn(custom.rstrip(), first)
        self.assertIn("KEEP-CUSTOM-RULE", first)
        self.assertEqual(first.count(project_context_agents.START_MARKER), 1)
        self.assertFalse(second_changed)
        self.assertEqual(second, first)

        self.write_context()
        self.record()
        code, messages, warnings = validate_project_context.validate(
            self.root, validate_project_context.DEFAULT_DOC
        )
        self.assertEqual(code, 0, (messages, warnings))

    def test_validator_rejects_missing_and_symlinked_agent_marker(self):
        self.write_context()
        self.record()
        agent_path = self.root / "AGENTS.md"
        agent_path.write_text("# Missing marker\n", encoding="utf-8")

        missing_code, missing_messages, _ = validate_project_context.validate(
            self.root, validate_project_context.DEFAULT_DOC
        )

        agent_path.unlink()
        outside_agent = self.root.parent / "outside-agents.md"
        outside_agent.write_text(project_context_agents.SECTION, encoding="utf-8")
        agent_path.symlink_to(outside_agent)
        symlink_code, symlink_messages, _ = validate_project_context.validate(
            self.root, validate_project_context.DEFAULT_DOC
        )

        self.assertEqual(missing_code, 1)
        self.assertTrue(any("marked section" in message for message in missing_messages))
        self.assertEqual(symlink_code, 1)
        self.assertTrue(any("must not be a symlink" in message for message in symlink_messages))

    def test_validator_rejects_primary_mode_mismatch(self):
        context = self.write_context()
        context.write_text(
            context.read_text(encoding="utf-8").replace(
                "mode: single-page", "mode: multi-page"
            ),
            encoding="utf-8",
        )
        self.record()

        code, messages, warnings = validate_project_context.validate(
            self.root, validate_project_context.DEFAULT_DOC
        )

        self.assertEqual(code, 1, warnings)
        self.assertTrue(any("metadata mode must be single-page" in message for message in messages))

    def test_update_cli_rejects_non_git_directory(self):
        non_repo = self.root.parent / "not-a-repo"
        non_repo.mkdir()
        completed = subprocess.run(
            [
                sys.executable,
                str(SCRIPT_ROOT / "project_context_update.py"),
                "plan",
                str(non_repo),
                "--json",
            ],
            check=False,
            capture_output=True,
            text=True,
        )

        self.assertEqual(completed.returncode, 2)
        self.assertIn("git rev-parse --show-toplevel failed", completed.stderr)
        with self.assertRaises(ValueError):
            project_context_update.build_plan(
                non_repo,
                project_context_update.DEFAULT_DOC,
                project_context_update.DEFAULT_METADATA,
            )

    def test_cli_entrypoints_do_not_write_bytecode_into_skill_tree(self):
        copied_scripts = self.root.parent / "copied-scripts"
        shutil.copytree(
            SCRIPT_ROOT,
            copied_scripts,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
        )
        env = os.environ.copy()
        env.pop("PYTHONDONTWRITEBYTECODE", None)

        for script in (
            "project_context_update.py",
            "project_context_agents.py",
            "validate_project_context.py",
        ):
            source = (copied_scripts / script).read_text(encoding="utf-8")
            self.assertIn(
                "from __future__ import annotations",
                source.splitlines()[:3],
            )
            completed = subprocess.run(
                [sys.executable, str(copied_scripts / script), "--help"],
                cwd=self.root,
                env=env,
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertEqual(completed.returncode, 0, completed.stderr)

        self.assertEqual(list(copied_scripts.rglob("*.pyc")), [])
        self.assertEqual(list(copied_scripts.rglob("__pycache__")), [])

    def test_skill_router_delegates_commands_to_single_workflow_reference(self):
        skill_root = SCRIPT_ROOT.parent
        skill = (skill_root / "SKILL.md").read_text(encoding="utf-8")
        workflow = (skill_root / "references" / "update-workflow.md").read_text(
            encoding="utf-8"
        )
        authoring = (skill_root / "references" / "authoring.md").read_text(
            encoding="utf-8"
        )
        validation = (skill_root / "references" / "validation.md").read_text(
            encoding="utf-8"
        )

        self.assertNotIn("project_context_update.py", skill)
        self.assertNotIn("project_context_agents.py", skill)
        self.assertIn("project_context_update.py snapshot", workflow)
        self.assertIn("project_context_update.py finalize", workflow)
        self.assertIn(
            'PROJECT_CONTEXT_SOURCE_COMMIT="$(git rev-parse HEAD)"', workflow
        )
        self.assertIn(
            'git ls-tree -r --name-only "$PROJECT_CONTEXT_SOURCE_COMMIT"', workflow
        )
        self.assertIn('git show "$PROJECT_CONTEXT_SOURCE_COMMIT":<path>', workflow)
        self.assertIn(
            'git grep -n -e <pattern> "$PROJECT_CONTEXT_SOURCE_COMMIT" -- <paths>',
            workflow,
        )
        self.assertIn('--source-commit "$PROJECT_CONTEXT_SOURCE_COMMIT"', workflow)
        self.assertIn("이전 `reviewed_commit` 이후 HEAD까지의 모든 커밋", workflow)
        self.assertIn("현재 worktree의 project-context 문서", workflow)
        self.assertIn("반영하지 않은 워크트리 소스", workflow)
        self.assertNotIn("commit, stash 또는 복원", workflow)
        self.assertIn("`.gitignore`를 수정하지 않는다", workflow)
        self.assertIn("홈의 `source_commit`만", workflow)
        self.assertNotIn("홈·concept의 `source_commit`", workflow)
        self.assertIn("현재 worktree의 `docs/project-context*`", skill)
        self.assertIn("ignore 대상인 미추적 파일만 local-only", skill)
        self.assertIn("`pages`를 concept 수로 보고하지 않는다", skill)
        self.assertIn("source link는 홈 `source_commit` tree에 존재", validation)
        self.assertIn("`local-only` warning", validation)
        self.assertNotIn("agent 진입점이 Git ignore 대상이 아님", validation)
        for heading in (
            "## 프로젝트 요약",
            "## 변경 판단",
            "## 검증 방법",
            "## 주요 흐름",
        ):
            self.assertIn(f"`{heading}`", authoring)
        self.assertNotIn("정확한 표제어는 문맥에 맞게", authoring)

    def test_git_paths_are_lossless_for_unicode_arrow_and_rename(self):
        unicode_path = self.root / "한글.py"
        arrow_path = self.root / "literal -> arrow.py"
        unicode_path.write_text("value = 1\n", encoding="utf-8")
        arrow_path.write_text("value = 2\n", encoding="utf-8")
        self.git("add", "한글.py", "literal -> arrow.py")
        self.git("commit", "-m", "add unusual paths")
        context = self.write_context()
        context.write_text(
            context.read_text(encoding="utf-8").replace(
                "## 갱신 기록",
                "- [Unicode](../한글.py)\n"
                "- [Arrow](../literal%20-%3E%20arrow.py)\n\n"
                "## 갱신 기록",
            ),
            encoding="utf-8",
        )
        self.record()

        self.git("mv", "한글.py", "새 이름.py")
        arrow_path.write_text("value = 3\n", encoding="utf-8")
        self.git("add", "-A")
        self.git("commit", "-m", "rename unusual paths")
        plan = project_context_update.build_plan(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
        )

        self.assertIn("한글.py", plan["source_change_paths"])
        self.assertIn("새 이름.py", plan["source_change_paths"])
        self.assertIn("literal -> arrow.py", plan["source_change_paths"])
        self.assertIn(
            {"old_path": "한글.py", "path": "새 이름.py"},
            plan["renamed_paths"],
        )
        self.assertFalse(
            any(rename.get("old_path") == "literal" for rename in plan["renamed_paths"])
        )
        self.assertIn("docs/project-context.md", plan["affected_docs"])

    def test_non_utf8_git_path_is_safely_serialized(self):
        rows = project_context_update.parse_status_z(b"?? \xff.py\0")
        escaped_path = rows[0]["path"]
        plan = {
            "recommended_action": "review-unmapped-changes",
            "source_change_paths": [escaped_path],
            "unmapped_changes": [escaped_path],
        }
        rendered = project_context_update.safe_json_dumps(plan)
        plan_path = project_context_update.write_temp_plan(
            self.root, project_context_update.DEFAULT_TEMP_PLAN, plan
        )

        self.assertEqual(escaped_path, r"\xff.py")
        self.assertIn(r"\\xff.py", rendered)
        self.assertIn(r"\xff.py", plan_path.read_text(encoding="utf-8"))
        self.assertEqual(json.loads(rendered)["source_change_paths"], [r"\xff.py"])

    def test_parenthesized_markdown_link_is_valid_and_code_links_are_ignored(self):
        route = self.root / "app" / "(auth)" / "page.tsx"
        route.parent.mkdir(parents=True)
        route.write_text("export default function Page() {}\n", encoding="utf-8")
        self.git("add", "app/(auth)/page.tsx")
        self.git("commit", "-m", "add route group")
        context = self.write_context()
        context.write_text(
            context.read_text(encoding="utf-8").replace(
                "## 갱신 기록",
                "- [Route](../app/(auth)/page.tsx)\n\n## 갱신 기록",
            ),
            encoding="utf-8",
        )
        self.record()

        sample = (
            "[Route](../app/(auth)/page.tsx)\n"
            "`[Inline code](../missing.py)`\n"
            "<!-- [Comment](../missing.py) -->\n"
            "```md\n[Fence](../missing.py)\n```\n"
        )
        code, messages, warnings = validate_project_context.validate(
            self.root, validate_project_context.DEFAULT_DOC
        )

        self.assertEqual(
            list(project_context_update.iter_relative_links(sample)),
            ["../app/(auth)/page.tsx"],
        )
        self.assertEqual(
            list(validate_project_context.iter_relative_links(sample)),
            ["../app/(auth)/page.tsx"],
        )
        self.assertIs(
            project_context_update.iter_relative_links,
            validate_project_context.iter_relative_links,
        )
        self.assertEqual(
            validate_project_context.is_semantically_current_agent_section.__module__,
            "project_context_agents",
        )
        self.assertEqual(code, 0, (messages, warnings))

    def test_validator_rejects_stale_doc_sources_values(self):
        self.write_context()
        self.record()
        metadata_path = self.root / project_context_update.DEFAULT_METADATA
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        metadata["doc_sources"][project_context_update.DEFAULT_DOC] = [
            "does/not/exist.py"
        ]
        metadata_path.write_text(json.dumps(metadata), encoding="utf-8")

        code, messages, _ = validate_project_context.validate(
            self.root, validate_project_context.DEFAULT_DOC
        )

        self.assertEqual(code, 1)
        self.assertTrue(any("doc_sources do not match" in message for message in messages))

    def test_record_repairs_derived_metadata_without_trusting_invalid_hash(self):
        self.write_context()
        self.record()
        metadata_path = self.root / project_context_update.DEFAULT_METADATA
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        metadata.update(
            {
                "generator": "wrong",
                "generator_version": "0",
                "updated_at": "invalid",
                "run_mode": "invalid",
                "primary_doc": "docs/wrong.md",
                "schema_version": 1,
                "pages": [],
                "indexes": ["docs/wrong/index.md"],
                "doc_sources": {},
                "doc_hashes": {},
                "unmapped_resolutions": "invalid",
                "content_hash": "invalid",
            }
        )
        metadata_path.write_text(json.dumps(metadata), encoding="utf-8")
        before_hash = project_context_update.docs_content_hash(
            self.root,
            project_context_update.discover_docs(
                self.root, project_context_update.DEFAULT_DOC
            ),
        )

        result = project_context_update.record_metadata(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
            "update",
            True,
            before_hash,
            local_context_resolutions=[
                {
                    "path": project_context_update.DEFAULT_DOC,
                    "resolution": "reviewed",
                    "reason": "repair invalid derived metadata after reviewing the local page",
                }
            ],
        )
        persisted = json.loads(metadata_path.read_text(encoding="utf-8"))
        code, messages, warnings = validate_project_context.validate(
            self.root, validate_project_context.DEFAULT_DOC
        )

        self.assertFalse(result.get("review_only", False))
        self.assertEqual(persisted["generator"], project_context_update.GENERATOR)
        self.assertEqual(
            persisted["generator_version"], project_context_update.GENERATOR_VERSION
        )
        self.assertEqual(persisted["run_mode"], "update")
        self.assertEqual(persisted["schema_version"], 2)
        inventory = project_context_update.wiki_inventory(
            project_context_update.discover_docs(
                self.root, project_context_update.DEFAULT_DOC
            ),
            project_context_update.DEFAULT_DOC,
        )
        self.assertEqual(
            persisted["pages"],
            inventory["pages"],
        )
        self.assertEqual(persisted["indexes"], inventory["indexes"])
        self.assertEqual(
            persisted["doc_sources"],
            project_context_update.collect_doc_sources(
                self.root, persisted["pages"]
            ),
        )
        self.assertEqual(
            persisted["doc_hashes"],
            project_context_update.page_content_hashes(
                self.root, persisted["pages"]
            ),
        )
        self.assertEqual(
            persisted["index_hashes"],
            project_context_update.page_content_hashes(
                self.root, persisted["indexes"]
            ),
        )
        self.assertEqual(persisted["unmapped_resolutions"], [])
        self.assertEqual(persisted["content_hash"], before_hash)
        self.assertEqual(code, 0, (messages, warnings))

    def test_update_cli_rejects_managed_path_overrides_without_mutation(self):
        self.write_context()
        readme = self.root / "README.md"
        package_json = self.root / "package.json"
        package_json.write_text('{"private": true}\n', encoding="utf-8")
        original_readme = readme.read_text(encoding="utf-8")
        original_package_json = package_json.read_text(encoding="utf-8")

        cases = (
            ("write-plan", "--plan-path", "README.md"),
            ("delete-plan", "--plan-path", "README.md"),
            ("record", "--metadata", "package.json"),
            ("sync-index", "--doc", "README.md"),
        )
        for command, option, value in cases:
            with self.subTest(command=command, option=option):
                completed = self.run_script(
                    "project_context_update.py",
                    command,
                    self.root,
                    option,
                    value,
                )
                self.assertEqual(completed.returncode, 2, completed.stderr)

        self.assertEqual(readme.read_text(encoding="utf-8"), original_readme)
        self.assertEqual(
            package_json.read_text(encoding="utf-8"), original_package_json
        )

    def test_finalize_cli_validates_and_reports_noop(self):
        self.write_context()
        self.record()
        before_hash = project_context_update.docs_content_hash(
            self.root,
            project_context_update.discover_docs(
                self.root, project_context_update.DEFAULT_DOC
            ),
        )

        completed = self.run_script(
            "project_context_update.py",
            "finalize",
            self.root,
            "--mode",
            "update",
            "--if-changed",
            "--before-hash",
            before_hash,
            "--source-commit",
            self.git("rev-parse", "HEAD"),
        )

        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertIn(
            "project context finalized: metadata unchanged", completed.stdout
        )
        self.assertIn("history: unchanged", completed.stdout)

    def test_finalize_cli_requires_pinned_source_commit(self):
        self.write_context()
        before_hash = project_context_update.docs_content_hash(
            self.root,
            project_context_update.discover_docs(
                self.root, project_context_update.DEFAULT_DOC
            ),
        )

        completed = self.run_script(
            "project_context_update.py",
            "finalize",
            self.root,
            "--mode",
            "init",
            "--if-changed",
            "--before-hash",
            before_hash,
        )

        self.assertEqual(completed.returncode, 2)
        self.assertIn("--source-commit is required", completed.stderr)

    def test_finalize_cli_reports_home_concepts_and_indexes_separately(self):
        self.write_multi_context()
        plan_path = project_context_update.write_temp_plan(
            self.root,
            project_context_update.DEFAULT_TEMP_PLAN,
            project_context_update.build_plan(
                self.root,
                project_context_update.DEFAULT_DOC,
                project_context_update.DEFAULT_METADATA,
            ),
        )
        self.review_local_context_plan(plan_path)
        before_hash = project_context_update.docs_content_hash(
            self.root,
            project_context_update.discover_docs(
                self.root, project_context_update.DEFAULT_DOC
            ),
        )

        completed = self.run_script(
            "project_context_update.py",
            "finalize",
            self.root,
            "--mode",
            "init",
            "--if-changed",
            "--before-hash",
            before_hash,
            "--source-commit",
            self.git("rev-parse", "HEAD"),
        )

        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertIn("history: written", completed.stdout)
        self.assertIn("home: 1", completed.stdout)
        self.assertIn("concepts: 2", completed.stdout)
        self.assertIn("area indexes: 2", completed.stdout)
        self.assertIn("documents: 5", completed.stdout)

    def test_validator_cli_rejects_primary_doc_override(self):
        completed = self.run_script(
            "validate_project_context.py",
            self.root,
            "--doc",
            "README.md",
        )

        self.assertEqual(completed.returncode, 2, completed.stderr)

    def test_validator_rejects_nested_git_directory(self):
        nested = self.root / "nested"
        nested.mkdir()

        code, messages, _ = validate_project_context.validate(
            nested, validate_project_context.DEFAULT_DOC
        )

        self.assertEqual(code, 1)
        self.assertTrue(any("Git top-level" in message for message in messages))

    def test_managed_write_helpers_reject_non_contract_paths(self):
        self.write_context()

        with self.assertRaisesRegex(ValueError, "must be docs/project-context/_plan.md"):
            project_context_update.write_temp_plan(
                self.root, "README.md", {"docs": []}
            )
        with self.assertRaisesRegex(ValueError, "must be docs/project-context/_plan.md"):
            project_context_update.delete_temp_plan(self.root, "README.md")
        with self.assertRaisesRegex(
            ValueError, "must be docs/project-context/.metadata.json"
        ):
            project_context_update.record_metadata(
                self.root,
                project_context_update.DEFAULT_DOC,
                "package.json",
                "update",
                False,
                None,
            )

    def test_delete_plan_rejects_non_project_context_content(self):
        plan_path = self.root / project_context_update.DEFAULT_TEMP_PLAN
        plan_path.parent.mkdir(parents=True, exist_ok=True)
        plan_path.write_text("# User notes\n", encoding="utf-8")

        with self.assertRaisesRegex(ValueError, "non-project-context plan"):
            project_context_update.delete_temp_plan(
                self.root, project_context_update.DEFAULT_TEMP_PLAN
            )

        self.assertTrue(plan_path.is_file())
        self.assertEqual(plan_path.read_text(encoding="utf-8"), "# User notes\n")

    def test_write_plan_rejects_non_project_context_content(self):
        plan_path = self.root / project_context_update.DEFAULT_TEMP_PLAN
        plan_path.parent.mkdir(parents=True, exist_ok=True)
        plan_path.write_text("# User notes\n", encoding="utf-8")

        with self.assertRaisesRegex(ValueError, "non-project-context plan"):
            project_context_update.write_temp_plan(
                self.root,
                project_context_update.DEFAULT_TEMP_PLAN,
                {"docs": []},
            )

        self.assertEqual(plan_path.read_text(encoding="utf-8"), "# User notes\n")

    def test_write_plan_allows_ignored_local_only_context_paths(self):
        gitignore = self.root / ".gitignore"
        gitignore.write_text("docs/\n", encoding="utf-8")
        self.git("add", ".gitignore")
        self.git("commit", "-m", "ignore docs")
        plan_path = self.root / project_context_update.DEFAULT_TEMP_PLAN

        written = project_context_update.write_temp_plan(
            self.root,
            project_context_update.DEFAULT_TEMP_PLAN,
            {"recommended_action": "create-docs", "docs": []},
        )

        self.assertEqual(written, plan_path)
        self.assertTrue(plan_path.is_file())
        self.assertEqual(gitignore.read_text(encoding="utf-8"), "docs/\n")

    def test_write_and_delete_plan_accept_legacy_english_sentinel(self):
        plan_path = self.root / project_context_update.DEFAULT_TEMP_PLAN
        plan_path.parent.mkdir(parents=True, exist_ok=True)
        plan_path.write_text("# Project Context Draft Plan\nlegacy\n", encoding="utf-8")

        project_context_update.write_temp_plan(
            self.root,
            project_context_update.DEFAULT_TEMP_PLAN,
            {"recommended_action": "no-op", "docs": []},
        )

        self.assertTrue(
            plan_path.read_text(encoding="utf-8").startswith(
                "# 프로젝트 컨텍스트 임시 계획\n"
            )
        )
        _, deleted = project_context_update.delete_temp_plan(
            self.root, project_context_update.DEFAULT_TEMP_PLAN
        )
        self.assertTrue(deleted)
        self.assertFalse(plan_path.exists())

    def test_agent_helper_rejects_nested_git_directory_before_writing(self):
        nested = self.root / "nested"
        nested.mkdir()

        completed = self.run_script(
            "project_context_agents.py",
            nested,
            cwd=nested,
        )

        self.assertEqual(completed.returncode, 2, completed.stderr)
        self.assertIn("Git top-level", completed.stderr)
        self.assertFalse((nested / "AGENTS.md").exists())

    def test_agent_helper_creates_ignored_local_only_entrypoint(self):
        gitignore = self.root / ".gitignore"
        gitignore.write_text("AGENTS.md\n", encoding="utf-8")
        self.git("add", ".gitignore")
        self.git("commit", "-m", "ignore agent entrypoint")

        completed = self.run_script("project_context_agents.py", self.root)

        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertIn("AGENTS.md: created", completed.stdout)
        self.assertTrue((self.root / "AGENTS.md").is_file())
        self.assertEqual(gitignore.read_text(encoding="utf-8"), "AGENTS.md\n")

    def test_agent_helper_rejects_symlink_target_before_other_writes(self):
        outside = self.root.parent / "outside-agents.md"
        outside.write_text("outside\n", encoding="utf-8")
        (self.root / "CLAUDE.md").symlink_to(outside)

        with self.assertRaisesRegex(ValueError, "CLAUDE.md must not be a symlink"):
            project_context_agents.ensure_agent_files(self.root)

        self.assertFalse((self.root / "AGENTS.md").exists())
        self.assertEqual(outside.read_text(encoding="utf-8"), "outside\n")

    def test_supporting_doc_symlink_is_an_error(self):
        self.write_multi_context()
        outside = self.root.parent / "outside-context.md"
        outside.write_text("# Outside\n", encoding="utf-8")
        symlink = self.root / "docs" / "project-context" / "linked.md"
        symlink.symlink_to(outside)

        with self.assertRaisesRegex(ValueError, "must not contain symlinks"):
            project_context_update.discover_docs(
                self.root, project_context_update.DEFAULT_DOC
            )
        code, messages, _ = validate_project_context.validate(
            self.root, validate_project_context.DEFAULT_DOC
        )

        self.assertEqual(code, 1)
        self.assertTrue(any("must not be a symlink" in message for message in messages))

    def test_snapshot_ignores_metadata_and_temporary_plan(self):
        self.write_context()
        docs = project_context_update.discover_docs(
            self.root, project_context_update.DEFAULT_DOC
        )
        before = project_context_update.docs_content_hash(self.root, docs)
        metadata_path = self.root / project_context_update.DEFAULT_METADATA
        plan_path = self.root / project_context_update.DEFAULT_TEMP_PLAN
        metadata_path.parent.mkdir(parents=True, exist_ok=True)
        metadata_path.write_text('{"changed": true}\n', encoding="utf-8")
        plan_path.write_text("# Project Context Draft Plan\nchanged\n", encoding="utf-8")

        after = project_context_update.docs_content_hash(
            self.root,
            project_context_update.discover_docs(
                self.root, project_context_update.DEFAULT_DOC
            ),
        )

        self.assertEqual(after, before)

    def test_spring_profile_detects_gradle_capabilities_and_configuration_paths(self):
        files = {
            "build.gradle": """plugins { id 'org.springframework.boot' version '3.5.0' }
dependencies {
    implementation 'org.springframework.boot:spring-boot-starter-web'
    implementation 'org.springframework.boot:spring-boot-starter-security'
    implementation 'org.springframework.boot:spring-boot-starter-data-jpa'
}
""",
            "src/main/java/example/Application.java": """package example;
@SpringBootApplication
public class Application {}
""",
            "src/main/resources/application.yml": "spring:\n  application:\n    name: fixture\n",
            "src/main/resources/application-prod.yml": "private-url: https://private.invalid\n",
            "src/test/resources/application-test.yml": "password: should-not-leak\n",
            "src/main/java/example/web/OrderController.java": "package example.web;\n",
            "src/main/java/example/security/SecurityConfig.java": "package example.security;\n",
            "src/main/java/example/jobs/OrderScheduler.java": "@Scheduled void run() {}\n",
        }
        for rel_path, content in files.items():
            path = self.root / rel_path
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
        self.git("add", *files)
        self.git("commit", "-m", "add spring fixture")

        profile = project_context_profile.detect_project_profile(
            self.root, self.git("rev-parse", "HEAD")
        )
        rendered = json.dumps(profile, ensure_ascii=False)

        self.assertEqual(profile["id"], "spring")
        self.assertEqual(profile["languages"], ["java"])
        self.assertEqual(
            profile["entrypoints"],
            ["src/main/java/example/Application.java"],
        )
        self.assertEqual(
            profile["configuration_files"],
            [
                "src/main/resources/application-prod.yml",
                "src/main/resources/application.yml",
            ],
        )
        self.assertEqual(
            profile["test_configuration_files"],
            ["src/test/resources/application-test.yml"],
        )
        self.assertTrue(
            {"data-jpa", "scheduling", "security", "web"}
            <= set(profile["capabilities"])
        )
        self.assertNotIn("private.invalid", rendered)
        self.assertNotIn("should-not-leak", rendered)

    def test_spring_profile_resolves_gradle_version_catalog_aliases(self):
        source_commit = self.commit_files(
            {
                "gradle/libs.versions.toml": """[versions]
spring-boot = "3.5.0"

[plugins]
spring-boot = { id = "org.springframework.boot", version.ref = "spring-boot" }

[libraries]
spring-web = { module = "org.springframework.boot:spring-boot-starter-web", version.ref = "spring-boot" }
spring-batch = { module = "org.springframework.boot:spring-boot-starter-batch", version.ref = "spring-boot" }
flyway-core = { module = "org.flywaydb:flyway-core", version = "11.0.0" }
spring-security-test = { module = "org.springframework.security:spring-security-test", version = "6.5.0" }
""",
                "build.gradle.kts": """plugins {
    alias(libs.plugins.spring.boot)
}
dependencies {
    implementation(libs.spring.web.get())
    implementation(libs.spring.batch)
    runtimeOnly(libs.flyway.core)
    testImplementation(libs.spring.security.test)
}
""",
            },
            "add Gradle version catalog Spring fixture",
        )

        profile = project_context_profile.detect_project_profile(
            self.root, source_commit
        )

        self.assertEqual(profile["manifests"], ["build.gradle.kts"])
        self.assertTrue(
            {"batch", "flyway", "web"} <= set(profile["capabilities"])
        )
        self.assertNotIn("security", profile["capabilities"])

    def test_spring_profile_rejects_partially_malformed_version_catalog(self):
        plugins, libraries = project_context_profile._parse_version_catalog(
            """[plugins]
spring-boot = { id = "org.springframework.boot", version = "3.5.0" }
this is invalid

[libraries]
spring-web = "org.springframework.boot:spring-boot-starter-web:3.5.0"
"""
        )

        self.assertEqual(plugins, {})
        self.assertEqual(libraries, {})

        plugins, libraries = project_context_profile._parse_version_catalog(
            '''[versions]
spring = "3.5.0"
[versions.spring]
strictly = "[3.5,4.0["
[libraries]
spring-web = { module = "org.springframework.boot:spring-boot-starter-web", version.ref = "spring" }
'''
        )
        self.assertEqual(plugins, {})
        self.assertEqual(libraries, {})

        invalid_versions = (
            "spring = nope",
            "spring = [1,,2]",
            'spring = "\\q"',
            'spring = "3.5.0"\nspring = "3.5.1"',
            'spring = "3.5.0"\nspring.web = "3.5.1"',
        )
        for version in invalid_versions:
            with self.subTest(version=version):
                plugins, libraries = project_context_profile._parse_version_catalog(
                    f'''[versions]
{version}
[libraries]
spring-web = {{ module = "org.springframework.boot:spring-boot-starter-web", version.ref = "spring" }}
'''
                )
                self.assertEqual(plugins, {})
                self.assertEqual(libraries, {})

        plugins, libraries = project_context_profile._parse_version_catalog(
            '''[libraries]
duplicate = { module = "com.example:first" }
duplicate = { module = "com.example:second" }
spring-web = { module = "org.springframework.boot:spring-boot-starter-web" }
'''
        )
        self.assertEqual(plugins, {})
        self.assertEqual(libraries, {})

    def test_spring_profile_rejects_malformed_inline_catalog_values(self):
        for value in (
            '} { module = "org.springframework.boot:spring-boot-starter-web"',
            '{ module = "org.springframework.boot:spring-boot-starter-web" } trailing',
            '{ module = "org.springframework.boot:spring-boot-starter-web" broken }',
            '{ module = "org.springframework.boot:spring-boot-starter-web", broken }',
            '{ module = "org.springframework.boot:spring-boot-starter-web" name = "web" }',
            '{ module = "org.springframework.boot:spring-boot-starter-web", version = nope }',
            '{ module = "org.springframework.boot:spring-boot-starter-web", version = [1,,2] }',
            '{ module = "org.springframework.boot:spring-boot-starter-web", version = "\\q" }',
            '{ module = "org.springframework.boot:spring-boot-starter-web", version = { ref = "v" }, version.ref = "v" }',
        ):
            with self.subTest(value=value):
                plugins, libraries = project_context_profile._parse_version_catalog(
                    f"[libraries]\nspring-web = {value}\n"
                )

                self.assertEqual(plugins, {})
                self.assertEqual(libraries, {})

        plugins, libraries = project_context_profile._parse_version_catalog(
            '''[libraries]
spring-web = { module = "org.springframework.boot:spring-boot-starter-web" }
[libraries]
spring-batch = { module = "org.springframework.boot:spring-boot-starter-batch" }
'''
        )
        self.assertEqual(plugins, {})
        self.assertEqual(libraries, {})

    def test_gradle_catalog_aliases_expand_only_standalone_code_accessors(self):
        source = '''dependencies {
    implementation(foo.libs.spring.web.get())
    implementation("com.example:libs.spring.web.get():1.0")
    // implementation(libs.spring.web)
    def slashy = /libs.spring.web.get()/
    def dollarSlashy = $/libs.spring.web.get()/$
    implementation /libs.spring.web.get()/
    implementation(libs.spring.web.get ())
}
'''

        expanded = project_context_profile._expand_gradle_catalog_aliases(
            source,
            {},
            {"spring.web": "org.springframework.boot:spring-boot-starter-web"},
        )

        self.assertEqual(
            expanded,
            source.replace(
                "implementation(libs.spring.web.get ())",
                'implementation("org.springframework.boot:spring-boot-starter-web")',
            ),
        )

    def test_spring_profile_version_catalog_scans_quoted_markers_and_comments(self):
        _, libraries = project_context_profile._parse_version_catalog(
            """[libraries]
spring-web = {
    module = "org.springframework.boot:spring-boot-starter-web",
    version = "{3.5#stable}"
} # trailing comment }
spring-batch = { module = "org.springframework.boot:spring-boot-starter-batch", version = { rejectAll = true } }
"""
        )

        self.assertEqual(
            libraries,
            {
                "spring.batch": "org.springframework.boot:spring-boot-starter-batch",
                "spring.web": "org.springframework.boot:spring-boot-starter-web",
            },
        )

    def test_spring_profile_ignores_inactive_version_catalog_plugin(self):
        source_commit = self.commit_files(
            {
                "gradle/libs.versions.toml": """[plugins]
spring-boot = { id = "org.springframework.boot", version = "3.5.0" }

[libraries]
spring-security = { module = "org.springframework.boot:spring-boot-starter-security", version = "3.5.0" }
""",
                "build.gradle.kts": """plugins {
    alias(libs.plugins.spring.boot) apply false
}
dependencies {
    testImplementation(libs.spring.security)
}
""",
            },
            "add inactive Gradle version catalog fixture",
        )

        self.assertIsNone(
            project_context_profile.detect_project_profile(self.root, source_commit)
        )

    def test_spring_profile_detects_maven_and_kotlin_gradle_without_language_false_positive(self):
        pom = self.root / "service" / "pom.xml"
        pom.parent.mkdir()
        pom.write_text(
            """<project><parent><groupId>org.springframework.boot</groupId>
<artifactId>spring-boot-starter-parent</artifactId></parent></project>
""",
            encoding="utf-8",
        )
        gradle = self.root / "build.gradle.kts"
        gradle.write_text(
            'plugins { id("org.springframework.boot") version "3.5.0" }\n',
            encoding="utf-8",
        )
        java = self.root / "src/main/java/example/Application.java"
        java.parent.mkdir(parents=True)
        java.write_text("class Application {}\n", encoding="utf-8")
        self.git("add", "service/pom.xml", "build.gradle.kts", str(java.relative_to(self.root)))
        self.git("commit", "-m", "add spring manifests")

        profile = project_context_profile.detect_project_profile(
            self.root, self.git("rev-parse", "HEAD")
        )

        self.assertEqual(
            profile["manifests"], ["build.gradle.kts", "service/pom.xml"]
        )
        self.assertEqual(profile["languages"], ["java"])

    def test_spring_profile_uses_production_annotation_fallback_only(self):
        test_app = self.root / "src/test/java/example/TestApplication.java"
        test_app.parent.mkdir(parents=True)
        test_app.write_text("@SpringBootApplication class TestApplication {}\n", encoding="utf-8")
        self.git("add", str(test_app.relative_to(self.root)))
        self.git("commit", "-m", "add test spring annotation")

        self.assertIsNone(
            project_context_profile.detect_project_profile(
                self.root, self.git("rev-parse", "HEAD")
            )
        )

        main_app = self.root / "src/main/java/example/Application.java"
        main_app.parent.mkdir(parents=True)
        main_app.write_text("@SpringBootApplication class Application {}\n", encoding="utf-8")
        self.git("add", str(main_app.relative_to(self.root)))
        self.git("commit", "-m", "add production spring annotation")

        profile = project_context_profile.detect_project_profile(
            self.root, self.git("rev-parse", "HEAD")
        )
        self.assertEqual(profile["entrypoints"], [str(main_app.relative_to(self.root))])

    def test_spring_profile_ignores_manifest_comments_and_dirty_worktree(self):
        gradle = self.root / "build.gradle"
        gradle.write_text(
            "// implementation 'org.springframework.boot:spring-boot-starter-web'\n"
            "ext.marker = 'org.springframework.boot'\n",
            encoding="utf-8",
        )
        comment_app = self.root / "src/main/java/example/CommentApplication.java"
        comment_app.parent.mkdir(parents=True)
        comment_app.write_text(
            "// @SpringBootApplication\nclass CommentApplication {}\n",
            encoding="utf-8",
        )
        self.git("add", "build.gradle", str(comment_app.relative_to(self.root)))
        self.git("commit", "-m", "add generic gradle")
        source_commit = self.git("rev-parse", "HEAD")

        self.assertIsNone(
            project_context_profile.detect_project_profile(self.root, source_commit)
        )

        gradle.write_text(
            "plugins { id 'org.springframework.boot' version '3.5.0' }\n"
            "dependencies { testImplementation 'org.springframework.boot:spring-boot-starter-security' }\n",
            encoding="utf-8",
        )
        dirty_app = self.root / "src/main/java/example/Application.java"
        dirty_app.parent.mkdir(parents=True, exist_ok=True)
        dirty_app.write_text("@SpringBootApplication class Application {}\n", encoding="utf-8")

        self.assertIsNone(
            project_context_profile.detect_project_profile(self.root, source_commit)
        )

    def test_spring_profile_ignores_test_and_document_directory_capability_names(self):
        gradle = self.root / "build.gradle"
        gradle.write_text(
            "plugins { id 'org.springframework.boot' version '3.5.0' }\n",
            encoding="utf-8",
        )
        paths = {
            "docs/security/overview.md": "# Security docs\n",
            "src/test/java/example/batch/BatchTest.java": "class BatchTest {}\n",
            "src/main/java/example/security/SecurityNotes.java": (
                "// SecurityFilterChain is described elsewhere\nclass SecurityNotes {}\n"
            ),
            "src/main/java/example/controller/PlainController.java": (
                "class PlainController {\n"
                "  String type = \"SecurityFilterChain\";\n"
                "  String annotation = \"@Scheduled\";\n"
                "}\n"
            ),
        }
        for rel_path, content in paths.items():
            path = self.root / rel_path
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
        self.git("add", "build.gradle", *paths)
        self.git("commit", "-m", "add non-production names")

        profile = project_context_profile.detect_project_profile(
            self.root, self.git("rev-parse", "HEAD")
        )

        self.assertNotIn("security", profile["capabilities"])
        self.assertNotIn("batch", profile["capabilities"])
        self.assertNotIn("scheduling", profile["capabilities"])

    def test_spring_profile_handles_nested_modules_and_excludes_non_main_sources(self):
        paths = {
            "service/build.gradle": "plugins { id 'org.springframework.boot' version '3.5.0' }\n",
            "service/src/main/java/example/Application.java": (
                "@SpringBootApplication class Application {}\n"
            ),
            "service/src/main/resources/application-staging.yml": "token: never-report\n",
            "service/src/test/resources/application-test.yml": "password: never-report\n",
            "service/src/test/java/example/security/TestConfig.java": "class TestConfig {}\n",
            "service/src/testFixtures/java/example/FixtureApplication.java": (
                "@SpringBootApplication class FixtureApplication {}\n"
            ),
            "service/src/main/java/generated/FakeApplication.java": (
                "@SpringBootApplication class FakeApplication {}\n"
            ),
            "service/src/generated/src/main/java/example/AnotherFake.java": (
                "@SpringBootApplication class AnotherFake {}\n"
            ),
            "docs/examples/src/main/java/example/DocApplication.java": (
                "@SpringBootApplication class DocApplication {}\n"
            ),
            "service/build/resources/main/application-generated.yml": "generated: true\n",
            "service/frontend/application.yml": "frontend: true\n",
            "tooling/src/main/kotlin/security/Tool.kt": "val chain: SecurityFilterChain? = null\n",
            "tooling/application.yml": "tooling: true\n",
        }
        for rel_path, content in paths.items():
            path = self.root / rel_path
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
        self.git("add", *paths)
        self.git("commit", "-m", "add nested spring module")

        profile = project_context_profile.detect_project_profile(
            self.root, self.git("rev-parse", "HEAD")
        )
        rendered = json.dumps(profile, ensure_ascii=False)

        self.assertEqual(
            profile["entrypoints"],
            ["service/src/main/java/example/Application.java"],
        )
        self.assertEqual(profile["module_roots"], ["service"])
        self.assertEqual(profile["languages"], ["java"])
        self.assertEqual(
            profile["configuration_files"],
            ["service/src/main/resources/application-staging.yml"],
        )
        self.assertEqual(
            profile["test_configuration_files"],
            ["service/src/test/resources/application-test.yml"],
        )
        self.assertNotIn("security", profile["capabilities"])
        self.assertNotIn("never-report", rendered)

    def test_spring_profile_scopes_root_plugin_declaration_to_entrypoint_modules(self):
        paths = {
            "build.gradle": (
                "plugins { id 'org.springframework.boot' version '3.5.0' apply false }\n"
            ),
            "service/src/main/java/example/Application.java": (
                "@SpringBootApplication class Application {}\n"
            ),
            "service/src/main/resources/application.yml": "service: true\n",
            "tooling/src/main/kotlin/security/Tool.kt": (
                "val chain: SecurityFilterChain? = null\n"
            ),
            "tooling/src/main/resources/application.yml": "tooling: true\n",
        }
        for rel_path, content in paths.items():
            path = self.root / rel_path
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
        self.git("add", *paths)
        self.git("commit", "-m", "add spring aggregator")

        profile = project_context_profile.detect_project_profile(
            self.root, self.git("rev-parse", "HEAD")
        )

        self.assertEqual(profile["module_roots"], ["service"])
        self.assertEqual(profile["languages"], ["java"])
        self.assertEqual(
            profile["configuration_files"],
            ["service/src/main/resources/application.yml"],
        )
        self.assertNotIn("security", profile["capabilities"])

    def test_spring_profile_uses_nearest_module_owner_for_root_application(self):
        paths = {
            "build.gradle": (
                "plugins { id 'org.springframework.boot' version '3.5.0' }\n"
            ),
            "src/main/java/example/Application.java": (
                "@SpringBootApplication class Application {}\n"
            ),
            "src/main/resources/application.yml": "root: true\n",
            "tooling/src/main/kotlin/security/Tool.kt": (
                "val chain: SecurityFilterChain? = null\n"
            ),
            "tooling/src/main/resources/application.yml": "tooling: true\n",
        }
        for rel_path, content in paths.items():
            path = self.root / rel_path
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
        self.git("add", *paths)
        self.git("commit", "-m", "add root spring app and sibling")

        profile = project_context_profile.detect_project_profile(
            self.root, self.git("rev-parse", "HEAD")
        )

        self.assertEqual(profile["module_roots"], ["."])
        self.assertEqual(profile["languages"], ["java"])
        self.assertEqual(
            profile["configuration_files"],
            ["src/main/resources/application.yml"],
        )
        self.assertNotIn("security", profile["capabilities"])

    def test_spring_profile_isolates_non_root_aggregator_siblings(self):
        paths = {
            "backend/pom.xml": (
                "<project><parent><groupId>org.springframework.boot</groupId>"
                "<artifactId>spring-boot-starter-parent</artifactId></parent></project>\n"
            ),
            "backend/service/src/main/java/example/Application.java": (
                "@SpringBootApplication class Application {}\n"
            ),
            "backend/service/src/main/resources/application.yml": "service: true\n",
            "backend/tooling/src/main/kotlin/security/Tool.kt": (
                "val chain: SecurityFilterChain? = null\n"
            ),
            "backend/tooling/src/main/resources/application.yml": "tooling: true\n",
        }
        for rel_path, content in paths.items():
            path = self.root / rel_path
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
        self.git("add", *paths)
        self.git("commit", "-m", "add nested spring aggregator")

        profile = project_context_profile.detect_project_profile(
            self.root, self.git("rev-parse", "HEAD")
        )

        self.assertEqual(
            profile["module_roots"],
            ["backend", "backend/service"],
        )
        self.assertEqual(profile["languages"], ["java"])
        self.assertEqual(
            profile["configuration_files"],
            ["backend/service/src/main/resources/application.yml"],
        )
        self.assertNotIn("security", profile["capabilities"])

    def test_spring_profile_does_not_read_excluded_manifests_or_source_literals(self):
        paths = {
            "build.gradle": (
                "plugins {\n"
                "  id('org.springframework.boot') version '3.5.0'\n"
                "    apply false\n"
                "}\n"
                "def unused = 'org.springframework.boot:spring-boot-starter-web'\n"
                "dependencies {\n"
                "  testImplementation(\n"
                "    'org.springframework.boot:spring-boot-starter-security'\n"
                "  )\n"
                "}\n"
            ),
            "module/pom.xml": (
                "<project><build><pluginManagement><plugins><plugin>"
                "<groupId>org.springframework.boot</groupId>"
                "<artifactId>spring-boot-maven-plugin</artifactId>"
                "</plugin></plugins></pluginManagement></build></project>\n"
            ),
            "docs/demo/build.gradle": (
                "plugins { id 'org.springframework.boot' version '3.5.0' }\n"
            ),
            ".secrets/pom.xml": (
                "<project><parent><groupId>org.springframework.boot</groupId>"
                "<artifactId>spring-boot-starter-parent</artifactId></parent></project>\n"
            ),
            ".secrets/src/main/java/HiddenApplication.java": (
                "@SpringBootApplication class HiddenApplication {}\n"
            ),
            "credentials/build.gradle": (
                "plugins { id 'org.springframework.boot' version '3.5.0' }\n"
            ),
            "src/secrets/build.gradle": (
                "plugins { id 'org.springframework.boot' version '3.5.0' }\n"
            ),
            "src/main/java/example/Notes.java": (
                "class Notes {\n"
                "  String annotation = \"\"\"\n"
                "@SpringBootApplication\n"
                "\"\"\";\n"
                "  String security = \"SecurityFilterChain\";\n"
                "}\n"
            ),
        }
        for rel_path, content in paths.items():
            path = self.root / rel_path
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
        self.git("add", *paths)
        self.git("commit", "-m", "add excluded spring-like text")
        original_git_text = project_context_profile._git_text

        def guarded_git_text(root, commit, path):
            if path.startswith((".secrets/", "credentials/", "docs/", "src/secrets/")):
                raise AssertionError(f"excluded path was read: {path}")
            return original_git_text(root, commit, path)

        with mock.patch.object(
            project_context_profile,
            "_git_text",
            side_effect=guarded_git_text,
        ):
            profile = project_context_profile.detect_project_profile(
                self.root, self.git("rev-parse", "HEAD")
            )

        self.assertIsNone(profile)

    def test_plan_only_renders_spring_profile_for_spring_repository(self):
        generic = project_context_update.build_plan(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
        )
        self.assertNotIn("project_profile", generic)
        self.assertNotIn("## 프로젝트 프로필", project_context_update.format_plan(generic))

        gradle = self.root / "build.gradle"
        gradle.write_text(
            "plugins { id 'org.springframework.boot' version '3.5.0' }\n",
            encoding="utf-8",
        )
        self.git("add", "build.gradle")
        self.git("commit", "-m", "add spring")

        spring = project_context_update.build_plan(
            self.root,
            project_context_update.DEFAULT_DOC,
            project_context_update.DEFAULT_METADATA,
        )

        self.assertEqual(spring["project_profile"]["id"], "spring")
        self.assertIn("## 프로젝트 프로필", project_context_update.format_plan(spring))
        self.assertIn("## 프로젝트 프로필", project_context_update.format_temp_plan(spring))


if __name__ == "__main__":
    unittest.main()
