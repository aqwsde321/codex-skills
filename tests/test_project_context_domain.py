from __future__ import annotations

import sys
from pathlib import Path
from unittest import mock

if __package__:
    from .project_context_test_case import ProjectContextGitTestCase
else:
    from project_context_test_case import ProjectContextGitTestCase


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_ROOT = REPOSITORY_ROOT / "skills" / "project-context" / "scripts"
if str(SCRIPT_ROOT) not in sys.path:
    sys.path.insert(0, str(SCRIPT_ROOT))

import project_context_domain  # noqa: E402
import project_context_profile  # noqa: E402


class ProjectContextDomainTest(ProjectContextGitTestCase):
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

    def test_spring_domain_inventory_prioritizes_boundaries_inside_persistence(self):
        entrypoint = "src/main/java/com/acme/AppApplication.java"
        paths_and_types = {
            entrypoint: ("AppApplication",),
            "src/main/java/com/acme/batch/persistence/InvoiceJobConfiguration.java": (
                "InvoiceJobConfiguration",
            ),
            "src/main/java/com/acme/security/persistence/TokenAuthenticationConverter.java": (
                "TokenAuthenticationConverter",
            ),
            "src/main/java/com/acme/persistence/PayoutConfiguration.java": (
                "PayoutConfiguration",
            ),
        }

        candidates = project_context_domain.build_spring_domain_candidates(
            list(paths_and_types),
            [entrypoint],
            declared_types=paths_and_types,
            module_capabilities={"": frozenset({"batch"})},
        )

        self.assertEqual(
            {candidate["id"] for candidate in candidates},
            {
                "spring-domain:batch:invoice",
                "spring-domain:batch:payout",
                "spring-domain:security:token",
            },
        )

    def test_spring_domain_inventory_keeps_nested_boundaries_out_of_business(self):
        entrypoint = "src/main/java/com/acme/AppApplication.java"
        paths_and_types = {
            entrypoint: ("AppApplication",),
            "src/main/java/com/acme/persistence/InvoiceEntity.java": (
                "InvoiceEntity",
            ),
            "src/main/java/com/acme/persistence/OrderEntity.java": ("OrderEntity",),
            "src/main/java/com/acme/batch/invoice/persistence/InvoiceConfiguration.java": (
                "InvoiceConfiguration",
            ),
            "src/main/java/com/acme/invoice/batch/persistence/InvoiceBatchConfiguration.java": (
                "InvoiceBatchConfiguration",
            ),
            "src/main/java/com/acme/security/order/persistence/OrderConverter.java": (
                "OrderConverter",
            ),
            "src/main/java/com/acme/order/security/persistence/OrderAuthenticationConverter.java": (
                "OrderAuthenticationConverter",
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
                "spring-domain:batch:invoice": (
                    "src/main/java/com/acme/batch/invoice/persistence/InvoiceConfiguration.java",
                    "src/main/java/com/acme/invoice/batch/persistence/InvoiceBatchConfiguration.java",
                ),
                "spring-domain:business:invoice": (
                    "src/main/java/com/acme/persistence/InvoiceEntity.java",
                ),
                "spring-domain:business:order": (
                    "src/main/java/com/acme/persistence/OrderEntity.java",
                ),
                "spring-domain:security:order": (
                    "src/main/java/com/acme/order/security/persistence/OrderAuthenticationConverter.java",
                    "src/main/java/com/acme/security/order/persistence/OrderConverter.java",
                ),
            },
        )

    def test_spring_domain_inventory_uses_full_package_for_library_helpers(self):
        paths_and_types = {
            "src/main/java/com/acme/persistence/order/OrderMapper.java": (
                "OrderMapper",
            ),
            "src/main/java/com/acme/persistence/customer/CustomerUtils.java": (
                "CustomerUtils",
            ),
        }

        candidates = project_context_domain.build_spring_domain_candidates(
            list(paths_and_types),
            [],
            declared_types=paths_and_types,
        )

        self.assertEqual(candidates, [])

    def test_spring_domain_inventory_preserves_entrypointless_library_boundaries(self):
        source_commit = self.commit_files(
            {
                "settings.gradle": "include 'app', 'batch-lib', 'security-lib'\n",
                "app/build.gradle": (
                    "plugins { id 'org.springframework.boot' version '3.5.0' }\n"
                    "dependencies {\n"
                    "    implementation project(':batch-lib')\n"
                    "    implementation project(':security-lib')\n"
                    "}\n"
                ),
                "app/src/main/java/com/acme/AppApplication.java": (
                    "package com.acme;\n"
                    "@org.springframework.boot.autoconfigure.SpringBootApplication\n"
                    "class AppApplication {}\n"
                ),
                "batch-lib/build.gradle": "plugins { id 'java-library' }\n",
                "batch-lib/src/main/java/com/acme/batch/persistence/InvoiceJobConfiguration.java": (
                    "package com.acme.batch.persistence;\n"
                    "class InvoiceJobConfiguration {}\n"
                ),
                "security-lib/build.gradle": "plugins { id 'java-library' }\n",
                "security-lib/src/main/java/com/acme/security/persistence/TokenAuthenticationConverter.java": (
                    "package com.acme.security.persistence;\n"
                    "class TokenAuthenticationConverter {}\n"
                ),
            },
            "add entrypointless boundary libraries",
        )

        candidates = project_context_domain.spring_domain_candidates_at_commit(
            self.root, source_commit
        )

        self.assertEqual(
            {
                (candidate["module_root"], candidate["category"], candidate["key"])
                for candidate in candidates
            },
            {
                ("batch-lib", "batch", "invoice"),
                ("security-lib", "security", "token"),
            },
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
