import sys
import tempfile
import unittest
from pathlib import Path


SCRIPT_ROOT = (
    Path(__file__).resolve().parents[1]
    / "skills"
    / "project-context"
    / "scripts"
)
if str(SCRIPT_ROOT) not in sys.path:
    sys.path.insert(0, str(SCRIPT_ROOT))

import project_context_evidence
import project_context_coverage
import project_context_index
import project_context_markdown
import project_context_plan
import project_context_repository
import project_context_safety
import validate_project_context


def route_markdown(
    route_id: str,
    *,
    route_type: str = "guide",
    user_terms: str = '["주문 취소"]',
    canonical_terms: str = "[]",
    context_path: str = "",
    code_terms: str = "[]",
) -> str:
    context_line = f"context_path: {context_path}\n" if context_path else ""
    scope_heading = "근거" if route_type == "guide" else "시작 위치"
    return f"""---
id: {route_id}
type: {route_type}
title: 주문 취소
description: 주문 취소 코드를 찾고 검증하는 경로
read_when: 주문 취소 동작을 조사할 때
user_terms: {user_terms}
canonical_terms: {canonical_terms}
{context_line}code_terms: {code_terms}
---

# 주문 취소

## {scope_heading}

- [Order service](../../../src/orders/service.py)
"""


class RouteFrontmatterTest(unittest.TestCase):
    def test_korean_secret_and_host_path_labels_are_checked(self):
        for value in (
            "비밀번호: hunter2",
            "토큰: abc123xyz",
            "API 키: abc123xyz",
            "액세스 키: abc123xyz",
            "자격 증명: abc123xyz",
        ):
            with self.subTest(value=value):
                self.assertIn(
                    "secret-like assignment",
                    project_context_safety.unsafe_text_reasons(value),
                )
        for value in (
            "작업 디렉터리: /custom/acme/repo",
            "파일 경로: /custom/acme/repo",
            "절대 경로: /custom/acme/repo",
            "리포지토리 경로: /custom/acme/repo",
            "레포지토리 경로: /custom/acme/repo",
        ):
            with self.subTest(value=value):
                self.assertIn(
                    "host-local absolute path",
                    project_context_safety.unsafe_text_reasons(value),
                )
        for value in (
            "토큰: JWT",
            "비밀번호: <비밀번호>",
            "API 키: <API 키>",
            "API 경로: /users/{id}",
            "작업 디렉터리: ./repo",
        ):
            with self.subTest(value=value):
                self.assertEqual(
                    project_context_safety.unsafe_text_reasons(value), []
                )

    def test_generated_and_secret_paths_are_excluded_before_inventory(self):
        for path in (
            ".env.example",
            ".envfoo",
            ".envrc",
            ".envrc.local",
            "id_ecdsa",
            "config/id_ecdsa",
            "src/generated/Foo.java",
            "src/generated-sources/Foo.java",
            "src/foo/__pycache__/module.pyc",
            "src/.dart_tool/package_config.json",
            "src/.tox/py311/site.py",
            "build/reports/test.md",
            "app/build/tmp/generated.py",
            ".pytest_cache/v/cache/readme.md",
            ".mypy_cache/3.11/x.json",
            ".terraform/modules/foo/main.tf",
            "Pods/Foo/Sources/Foo.swift",
            "DerivedData/App/Foo.swift",
            "src/vendor/dependency.py",
            "src/third_party/dependency.py",
            "services/orders/vendor/github.com/acme/lib.go",
            "modules/foo/vendor/pkg/bar.js",
            "backend/vendor/acme/lib.py",
            "frontend/vendor/jquery.js",
            "server/vendor/acme/lib.py",
            "internal/foo/vendor/acme/lib.go",
            "backend/foo/vendor/acme/lib.py",
            "frontend/build/bundle.js",
            "frontend/build/assets/app.js",
            "backend/build/app.py",
            "apps/web/build/index.js",
            "services/api/out/index.js",
            "modules/core/target/checkstyle-result.xml",
            "packages/ui/coverage/index.html",
            "apps/web/public/vendor/react.js",
            "thirdparty/zlib/zlib.c",
            ".build/checkouts/pkg/src/a.swift",
            "src/Foo/obj/Debug/net8.0/Foo.AssemblyInfo.cs",
            "src/Foo/bin/Debug/net8.0/Foo.dll",
            "packages/foo/coverage/lcov-report/report.js",
            "services/foo/out/generated.js",
            "bin/main/application.yml",
            "bin/test/application-test.yml",
            ".git/config",
        ):
            with self.subTest(path=path):
                self.assertFalse(project_context_coverage.is_context_relevant_path(path))
        for path in (
            "src/build/engine.py",
            "app/build/page.tsx",
            "apps/shop/build/page.tsx",
            "app/vendor/page.tsx",
            "src/app/vendor/page.tsx",
            "backend/vendor/VendorService.ts",
            "server/src/vendor/VendorController.java",
            "frontend/src/vendor/VendorPage.tsx",
            "client/src/vendor/VendorPage.tsx",
            "src/main/java/com/build/orders/Order.java",
            "src/main/java/com/example/vendor/VendorService.java",
            "src/main/java/com/acme/web/vendor/VendorService.java",
            "src/main/java/com/acme/resources/vendor/VendorService.java",
            "src/main/java/com/acme/webapp/vendor/VendorService.java",
            "lib/resources/vendor/Vendor.rb",
            "bin/deploy.sh",
            "src/main/java/com/acme/bin/Tool.java",
        ):
            with self.subTest(path=path):
                self.assertTrue(project_context_coverage.is_context_relevant_path(path))

    def test_code_identifier_boundaries_are_unicode_aware(self):
        self.assertFalse(
            project_context_repository.code_identifier_present(
                "Order", {"source.py": "주문Order서비스 = 1"}
            )
        )
        self.assertTrue(
            project_context_repository.code_identifier_present(
                "Order", {"source.py": "Order()"}
            )
        )

    def test_private_non_http_urls_are_rejected(self):
        for value in (
            "postgresql://db.internal:5432/app",
            "redis://127.0.0.1:6379",
            "jdbc:postgresql://db.internal/app",
            "ssh://git@internal-host/repo",
            "http://orders.default.svc/",
            "http://api.service.consul/",
        ):
            with self.subTest(value=value):
                self.assertIn("private URL", project_context_safety.unsafe_text_reasons(value))

    def test_authorization_placeholders_and_curl_credentials_are_distinguished(self):
        for value in (
            "Authorization: Bearer <token>",
            "Authorization: Bearer $TOKEN",
            "Authorization: Bearer ${TOKEN}",
            "Authorization: Basic <credentials>",
            "Authorization: Bearer redacted",
            "curl -u $USER:$PASSWORD https://example.com",
            "curl --user <user>:<password> https://example.com",
            "mysql --password $PASSWORD",
            "tool --token=<token>",
            "Bearer 인증을 사용한다",
            "OAuth Bearer flow",
            "Bearer authentication is required",
            "Authorization 헤더에 Bearer 토큰을 넣는다",
            "The --password flag is optional",
            "--token 옵션을 사용한다",
            "Use --api-key to authenticate",
        ):
            with self.subTest(value=value):
                self.assertNotIn(
                    "secret-like assignment",
                    project_context_safety.unsafe_text_reasons(value),
                )
        for value in (
            "Authorization: Bearer abc.def.ghi",
            "Authorization: Basic dXNlcjpwYXNz",
            "curl -u alice:hunter2 https://example.com",
            "curl --user=alice:hunter2 https://example.com",
            "mysql --password hunter2",
            "tool --token abc123xyz",
        ):
            with self.subTest(value=value):
                self.assertIn(
                    "secret-like assignment",
                    project_context_safety.unsafe_text_reasons(value),
                )

    def test_extracted_urls_normalize_browser_ignored_whitespace(self):
        for markdown in (
            '<a href="http://\nlocalhost/private">x</a>',
            '<a href="http://&#10;localhost/private">x</a>',
            "[x](<http://\tlocalhost/private>)",
            "[x](<http://%09localhost/private>)",
        ):
            with self.subTest(markdown=markdown):
                targets = list(
                    project_context_markdown.markdown_link_targets(markdown)
                )
                self.assertEqual(len(targets), 1)
                self.assertTrue(
                    project_context_safety.is_private_url_target(targets[0])
                )

    def test_private_url_and_secret_detection_handles_common_forms(self):
        for value in (
            "http://127.1/admin",
            "http://0x7f.0.0.1/admin",
            "http://100.64.0.1/admin",
            "http://224.0.0.1/admin",
        ):
            with self.subTest(value=value):
                self.assertIn("private URL", project_context_safety.unsafe_text_reasons(value))
        for value in (
            "OPENAI_API_KEY=sk-proj-abcdefghijklmnop",
            "GITHUB_TOKEN=ghp_abcdefghijklmnop",
            "DB_PASSWORD=abcdefghijklmnop",
            "Authorization: Bearer abcdefghijklmnop",
            "password=Abc!defghijklmnop",
            "token=abc#defghijklmnop",
            "Authorization: Bearer abc!defghijklmnop",
            "password=P@ssw0rd!",
            "api_key=abc123xyz",
            "token=hunter2!",
            "Authorization: Bearer abc123xyz",
            "clientSecret=qwerty123",
            '"password":"abc123xyz"',
            "AWS_SECRET_ACCESS_KEY=abc123xyz",
            "CLIENT_SECRET_VALUE=abc123xyz",
            'password="string secret123"',
            'password=os.environ.get("PASSWORD", "hunter2")',
            "clientSecretKey=abc123xyz",
            "jwtSecretKey=abc123xyz",
            "SECRET_KEY_BASE=abc123xyz",
            "PASSWORD_2=abc123xyz",
            "PRIVATE_KEY=abc123xyz",
            "SIGNING_KEY=abc123xyz",
            "ACCESS_KEY=abc123xyz",
            "SERVICE_ACCOUNT_KEY=abc123xyz",
            '{"authorization":"Basic dXNlcjpwYXNz"}',
        ):
            with self.subTest(value=value):
                self.assertIn(
                    "secret-like assignment",
                    project_context_safety.unsafe_text_reasons(value),
                )
        self.assertIn(
            "secret material",
            project_context_safety.unsafe_text_reasons(
                "-----BEGIN PGP PRIVATE KEY BLOCK-----"
            ),
        )
        for value in (
            "ghp_abcdefghijklmnopqrstuvwxyz1234567890",
            "github_pat_abcdefghijklmnopqrstuvwxyz_1234567890",
            "sk-proj-abcdefghijklmnopqrstuvwxyz1234567890",
            "xoxb-" + "123456789012-123456789012-abcdefghijklmnopqrstuvwx",
        ):
            with self.subTest(value=value):
                self.assertIn("secret material", project_context_safety.unsafe_text_reasons(value))
        for value in (
            "/workspace/acme/repo",
            "/mnt/c/Users/alice/repo",
            "/usr/local/bin/tool",
            "/Library/Application Support/App",
            "path=/data/project/src",
            "cwd=/app/service",
            "read /proc/self/environ",
            "path=/dev/shm/key",
            "open /sys/kernel/debug",
            "file: /run/secrets/token",
            "/System/Library/Keychains",
            "/bin/sh",
            "/sbin/init",
            "/lib/systemd/system",
            "/lib64/security/module",
            "/boot/config",
            "/media/user/disk",
            "/Network/Servers/share",
            r"\\server\share\secret.txt",
        ):
            with self.subTest(value=value):
                self.assertIn(
                    "host-local absolute path",
                    project_context_safety.unsafe_text_reasons(value),
                )
        for value in (
            "GET /users/{id}",
            "POST /app/orders",
            "download from /data/export",
            "route: /usr/profile",
        ):
            with self.subTest(value=value):
                self.assertNotIn(
                    "host-local absolute path",
                    project_context_safety.unsafe_text_reasons(value),
                )
        for value in (
            "token: JWT",
            "password: string",
            "clientSecret: Optional[str]",
            "api_key: env.API_KEY",
            "credential: object",
            'password=os.environ.get("PASSWORD")',
            "TOKEN=${TOKEN:-$DEFAULT_TOKEN}",
            "TOKEN=${TOKEN:-${DEFAULT_TOKEN}}",
            "TOKEN=${TOKEN:-env.TOKEN}",
            "TOKEN=${TOKEN:-<token>}",
            "TOKEN=${TOKEN:?TOKEN is required}",
            "TOKEN=${TOKEN:+enabled}",
        ):
            with self.subTest(value=value):
                self.assertNotIn(
                    "secret-like assignment",
                    project_context_safety.unsafe_text_reasons(value),
                )
        for value in (
            "TOKEN=${TOKEN:-hunter2}",
            "PASSWORD=${PASSWORD:=correct-horse}",
        ):
            with self.subTest(value=value):
                self.assertIn(
                    "secret-like assignment",
                    project_context_safety.unsafe_text_reasons(value),
                )
        for host in (
            "192.0.2.1",
            "198.51.100.10",
            "203.0.113.5",
            "[2001:db8::1]",
        ):
            with self.subTest(host=host):
                self.assertNotIn(
                    "private URL",
                    project_context_safety.unsafe_text_reasons(
                        f"https://{host}/example"
                    ),
                )
        for value in ("data: 주문 데이터 구조", "file: source file", "idea: 검토할 아이디어"):
            with self.subTest(value=value):
                self.assertNotIn(
                    "unsafe URI scheme",
                    project_context_safety.unsafe_text_reasons(value),
                )
        self.assertEqual(project_context_safety.unsafe_text_reasons("https://cafe.babe"), [])
        for value in (
            "http://router.home.arpa/admin",
            "https://service.localdomain/api",
            "http://device.lan/status",
            "https://service.corp/api",
            '<a href="http://db.internal">db</a>',
            'url="http://127.0.0.1"',
            r"http:\\127.0.0.1/admin",
            "https:///127.0.0.1/admin",
            "http:/127.0.0.1/admin",
            r"https:\\db.internal\x",
            "http:////db.internal/x",
            r"http://127.0.0.1\public.example/path",
            "http:localhost",
            "http://①②⑦.⓪.⓪.①/",
            "http://１２７.０.０.１/",
            "jdbc:oracle:thin:@//db.internal:1521/service",
            "jdbc:oracle:thin:@db.internal:1521:ORCL",
        ):
            with self.subTest(value=value):
                self.assertIn(
                    "private URL",
                    project_context_safety.unsafe_text_reasons(value),
                )

    def test_sensitive_and_vendored_paths_are_excluded_before_inventory(self):
        for path in (
            "web/assets/vendor/jquery.min.js",
            "public/assets/vendor/bootstrap.min.css",
            "static/vendor/react.production.min.js",
            "src/main/resources/static/vendor/jquery.js",
            "src/main/resources/public/vendor/x.js",
            "src/main/webapp/assets/vendor/x.js",
            "password.txt",
            "passwords.yml",
            "config/password.yml",
            "config/passwd",
            "config/db-password.properties",
            "src/main/resources/passwords.yml",
            "auth/refresh-tokens.json",
            "terraform.tfstate",
            "terraform.tfstate.backup",
            "prod.tfvars",
            "kubeconfig",
            ".dockercfg",
            ".htpasswd",
            "cookies.txt",
            "cookies.sqlite",
            "data/app.db",
            "data/app.sqlite3",
            "dump.bin",
        ):
            with self.subTest(path=path):
                self.assertFalse(project_context_coverage.is_context_relevant_path(path))

    def test_parses_only_json_compatible_arrays(self):
        fields = project_context_index.parse_frontmatter(
            route_markdown(
                "orders.cancel",
                canonical_terms='["Cancellation"]',
                context_path="CONTEXT.md",
                code_terms='["CancelOrderCommand", "cancelOrder"]',
            )
        )

        self.assertEqual(fields["user_terms"], ["주문 취소"])
        self.assertEqual(fields["canonical_terms"], ["Cancellation"])
        self.assertEqual(
            fields["code_terms"], ["CancelOrderCommand", "cancelOrder"]
        )

        with self.assertRaisesRegex(ValueError, "JSON-compatible array"):
            project_context_index.parse_frontmatter(
                route_markdown("orders.cancel", user_terms="[주문 취소]")
            )

    def test_frontmatter_update_preserves_crlf_and_body_bytes(self):
        markdown = "---\r\ntitle: Old\r\n---\r\n\r\nBODY  \r\n"

        updated = project_context_index.set_frontmatter_field(
            markdown, "title", "New"
        )
        added = project_context_index.set_frontmatter_field(
            updated, "mode", "single-page"
        )

        self.assertIn("title: New\r\n", added)
        self.assertIn("mode: single-page\r\n---\r\n", added)
        self.assertTrue(added.endswith("\r\nBODY  \r\n"))

    def test_validates_route_type_terms_and_context_pair(self):
        fields = project_context_index.parse_frontmatter(
            route_markdown(
                "orders.cancel",
                canonical_terms='["Cancellation"]',
                context_path="CONTEXT.md",
            )
        )

        values, errors = project_context_index.validate_route_fields(
            "docs/project-context/orders/cancel.md", fields
        )

        self.assertEqual(errors, [])
        self.assertEqual(values["id"], "orders.cancel")

        underscore = dict(fields, id="orders_cancel")
        _, underscore_errors = project_context_index.validate_route_fields(
            "route.md", underscore
        )
        self.assertFalse(any("route id" in error for error in underscore_errors))

        invalid = dict(fields)
        invalid["type"] = "workflow"
        invalid["user_terms"] = []
        invalid["context_path"] = ""
        _, errors = project_context_index.validate_route_fields("route.md", invalid)

        self.assertTrue(any("type must be guide or search" in error for error in errors))
        self.assertTrue(any("user_terms must be a non-empty" in error for error in errors))
        self.assertTrue(any("canonical_terms requires context_path" in error for error in errors))

    def test_plain_text_fields_and_code_identifiers_are_enforced(self):
        for title in (
            "**주문**",
            "_주문_",
            "~~주문~~",
            "`주문`",
            "<script>alert(1)</script>",
            "title\x00suffix",
            "safe\u202Etxt",
        ):
            _, errors = project_context_index.validate_entry_fields(
                "route.md", {"title": title}, {"title": 80}
            )
            self.assertTrue(errors)
        base = project_context_index.parse_frontmatter(
            route_markdown("orders.cancel")
        )
        for terms in (["x" * 161], ["evil\x00term"], ["term"] * 33):
            with self.subTest(terms=terms[:1], count=len(terms)):
                _, errors = project_context_index.validate_route_fields(
                    "route.md", dict(base, user_terms=terms)
                )
                self.assertTrue(errors)
        _, errors = project_context_index.validate_route_fields(
            "route.md",
            dict(base, code_terms=[f"Term{index}" for index in range(33)]),
        )
        self.assertTrue(any("exceeds 32 terms" in error for error in errors))
        fields = project_context_index.parse_frontmatter(
            route_markdown("orders.cancel", code_terms='["return value"]')
        )
        _, errors = project_context_index.validate_route_fields("route.md", fields)
        self.assertTrue(any("code identifiers" in error for error in errors))
        for identifier in (
            "cancel-order",
            "cancel?",
            "save!",
            "#privateField",
            "Foo.bar",
            "Foo::bar",
            "`when`",
            "`should cancel order`",
            "*warn-on-reflection*",
            "operator<<",
            "[]=",
            "->>",
        ):
            fields = project_context_index.parse_frontmatter(
                route_markdown(
                    "orders.cancel", code_terms=f'["{identifier}"]'
                )
            )
            _, errors = project_context_index.validate_route_fields("route.md", fields)
            self.assertFalse(any("code identifiers" in error for error in errors))

        identifier_sources = {
            "`should cancel order`": "fun `should cancel order`() = Unit",
            "*warn-on-reflection*": "(set! *warn-on-reflection* true)",
            "operator<<": "Thing& operator<<(Thing&, int);",
            "[]=": "def []=(value)",
            "->>": "(->> values)",
        }
        for identifier, source in identifier_sources.items():
            with self.subTest(identifier=identifier):
                self.assertTrue(
                    project_context_repository.code_identifier_present(
                        identifier, {"source": source}
                    )
                )


class CanonicalSectionTest(unittest.TestCase):
    def test_container_and_html_links_cannot_hide_unsafe_targets(self):
        cases = {
            "multiline HTML attribute": (
                '<span title="\n<!--">x</span>\n[out](../../outside.md)',
                ["../../outside.md"],
            ),
            "escaped comment opener": (
                "\\<!-- literal\n[out](../../outside.md)",
                ["../../outside.md"],
            ),
            "fence info comment": (
                "```md <!--\n```\n[out](../../outside.md)",
                ["../../outside.md"],
            ),
            "blockquote fence": (
                "> ```md\n> <!--\n> ```\n[out](../../outside.md)",
                ["../../outside.md"],
            ),
            "code span cannot cross blockquote boundary": (
                "`open\n> [x](javascript:alert(1))\nclose`",
                ["javascript:alert(1)"],
            ),
            "heading inline code": (
                "## `[x](javascript:alert(1))`",
                [],
            ),
            "raw HTML URL attributes": (
                '<img srcset="../../outside.png 1x">'
                '<form action="javascript:alert(1)">'
                '<svg><a xlink:href="data:text/html,x">',
                ["../../outside.png", "javascript:alert(1)", "data:text/html,x"],
            ),
            "raw HTML block backticks": (
                '<div>\n`<a href="javascript:alert(1)">x</a>`\n</div>',
                ["javascript:alert(1)"],
            ),
        }
        for label, (markdown, expected) in cases.items():
            with self.subTest(label=label):
                self.assertEqual(
                    list(project_context_markdown.markdown_link_targets(markdown)),
                    expected,
                )

    def test_inline_code_respects_escapes_and_container_boundaries(self):
        cases = {
            "lazy quote": ("> `open\n[x](javascript:hidden)\nclose`", []),
            "lazy list": ("- `open\n[x](javascript:hidden)\nclose`", []),
            "sibling list": (
                "- `open\n- [x](javascript:active)\n- close`",
                ["javascript:active"],
            ),
            "nested list": (
                "- `open\n  - [x](javascript:active)\n- close`",
                ["javascript:active"],
            ),
            "deeper quote": (
                "> `open\n>> [x](javascript:active)\n> close`",
                ["javascript:active"],
            ),
            "quote list": (
                "> `open\n> - [x](javascript:active)\n> close`",
                ["javascript:active"],
            ),
            "escaped opener": (
                "\\`open\n[x](javascript:active)\n`",
                ["javascript:active"],
            ),
            "even escape opens": (
                "\\\\`open\n[x](javascript:hidden)\n`",
                [],
            ),
            "code before link": (
                "`code` [x](javascript:active)",
                ["javascript:active"],
            ),
        }
        for label, (markdown, expected) in cases.items():
            with self.subTest(label=label):
                self.assertEqual(
                    list(project_context_markdown.markdown_link_targets(markdown)),
                    expected,
                )

    def test_inline_scans_do_not_cross_leaf_block_boundaries(self):
        for markdown in (
            "[x\n\ny](javascript:hidden)",
            "[x\n- y](javascript:hidden)",
            "[x\n> y](javascript:hidden)",
            "[x\n## y](javascript:hidden)",
            "- [x\n- y](javascript:hidden)",
            "<a \n\nhref=\"javascript:hidden\">x",
            "<a \n- href=\"javascript:hidden\">x",
        ):
            with self.subTest(markdown=markdown):
                self.assertEqual(
                    list(project_context_markdown.markdown_link_targets(markdown)),
                    [],
                )
        for markdown in (
            "[x\ny](javascript:active)",
            "> [x\n> y](javascript:active)",
            "[foo\n`code`\nbar](javascript:active)",
            "> <a\nhref=\"javascript:active\">x</a>",
            "- <a\nhref=\"javascript:active\">x</a>",
        ):
            with self.subTest(markdown=markdown):
                self.assertEqual(
                    list(project_context_markdown.markdown_link_targets(markdown)),
                    ["javascript:active"],
                )

    def test_commonmark_raw_html_blocks_are_not_markdown(self):
        cases = {
            "comment boundary": "<!-- `open -->\n[x](javascript:active)\n`",
            "cdata boundary": "<![CDATA[`open]]>\n[x](javascript:active)\n`",
            "quote container ends": "> <!--\n[x](javascript:active)",
            "list container ends": "- <!--\n[x](javascript:active)",
            "type seven cannot interrupt paragraph": (
                "paragraph\n<custom>\n[x](javascript:active)"
            ),
        }
        for label, markdown in cases.items():
            with self.subTest(label=label):
                self.assertEqual(
                    list(project_context_markdown.markdown_link_targets(markdown)),
                    ["javascript:active"],
                )
        for opener, closer in (
            ("<!--", "-->"),
            ("<![CDATA[", "]]>"),
            ("<?xml", "?>"),
            ("<!DOCTYPE", ">"),
            ("<custom>", "</custom>"),
            ("<h2>", "</h2>"),
            ("<hgroup>", "</hgroup>"),
            ("<hr>", ""),
            ("<search>", "</search>"),
        ):
            markdown = f"{opener}\n[x](javascript:hidden)\n{closer}"
            with self.subTest(opener=opener):
                self.assertEqual(
                    list(project_context_markdown.markdown_link_targets(markdown)),
                    [],
                )

    def test_raw_html_blocks_cannot_supply_generated_markers(self):
        for opener, closer in (
            ("<!--", "-->"),
            ("<![CDATA[", "]]>"),
            ("<?xml", "?>"),
            ("<!DOCTYPE", ">"),
            ("<custom>", "</custom>"),
        ):
            markdown = f"{opener}\nSTART\nEND\n{closer}"
            with self.subTest(opener=opener):
                self.assertEqual(
                    project_context_markdown.visible_marker_spans(
                        markdown, "START", "END"
                    ),
                    ([], []),
                )

    def test_reference_destinations_unescape_punctuation(self):
        markdown = (
            "[x][one]\n[y][two]\n\n"
            "[one]: javascript\\:alert(1)\n"
            "[two]: <javascript\\:alert(2)>\n"
        )
        targets = list(project_context_markdown.markdown_link_targets(markdown))
        self.assertEqual(
            targets,
            ["javascript:alert(1)", "<javascript:alert(2)>"],
        )
        self.assertTrue(
            all(project_context_markdown.unsafe_link_scheme(value) for value in targets)
        )

    def test_deep_image_labels_do_not_recurse_unboundedly(self):
        markdown = "![" * 1200 + "x" + "](a)" * 1200
        list(project_context_markdown.markdown_link_targets(markdown))

    def test_container_reference_definitions_are_scanned(self):
        markdown = """- [list]:
    javascript:alert(1)

> [quote]:
>   javascript:alert(2)

[multi
 line]: javascript:alert(3)
"""
        self.assertEqual(
            list(project_context_markdown.markdown_link_targets(markdown)),
            [
                "javascript:alert(1)",
                "javascript:alert(2)",
                "javascript:alert(3)",
            ],
        )
        nested = """[x][foo]

- outer
  - inner
    - [foo]:
      javascript:alert(4)
"""
        self.assertEqual(
            list(project_context_markdown.markdown_link_targets(nested)),
            ["javascript:alert(4)"],
        )
        after_blank = """[x][foo]

- item

    [foo]: javascript:alert(5)
"""
        self.assertEqual(
            list(project_context_markdown.markdown_link_targets(after_blank)),
            ["javascript:alert(5)"],
        )

    def test_extracts_only_top_level_repo_relative_bullet_links(self):
        markdown = """# Route

## 근거

- [Service](../src/service.py)
- [Grouped route](../app/(auth)/page.tsx) — 실제 진입점

```md
- [Fake](../fake.py)
```
"""

        links, errors = project_context_markdown.canonical_section_links(
            markdown, "근거"
        )

        self.assertEqual(
            links, ["../src/service.py", "../app/(auth)/page.tsx"]
        )
        self.assertEqual(errors, [])

    def test_canonical_link_description_parentheses_do_not_change_target(self):
        markdown = """## 근거

- [Source](../src) — rationale (generated)
"""

        links, errors = project_context_markdown.canonical_section_links(
            markdown, "근거"
        )

        self.assertEqual(links, ["../src"])
        self.assertEqual(errors, [])

    def test_rejects_nested_inline_and_external_scope_links(self):
        markdown = """# Route

## 근거

  - [Nested](../nested.py)
설명 [Inline](../inline.py)
- [External](https://example.com/source)
"""

        links, errors = project_context_markdown.canonical_section_links(
            markdown, "근거"
        )

        self.assertEqual(links, [])
        self.assertEqual(len(errors), 3)

    def test_ignores_fake_heading_inside_fence(self):
        markdown = """```md
## 근거
- [Fake](../fake.py)
```

## 근거

- [Real](../real.py)
"""

        links, errors = project_context_markdown.canonical_section_links(
            markdown, "근거"
        )

        self.assertEqual(links, ["../real.py"])
        self.assertEqual(errors, [])

    def test_comment_text_is_removed_without_hiding_visible_or_html_links(self):
        markdown = """[Outside](../../outside.md) <!-- comment -->
<!-- comment --> [Also outside](../../../also.md)
<a href="../../html.md">Outside</a>
<!-- [Hidden](../../hidden.md) -->
"""

        self.assertEqual(
            list(project_context_markdown.markdown_link_targets(markdown)),
            ["../../outside.md", "../../html.md"],
        )

    def test_html_examples_inside_inline_code_are_not_links(self):
        markdown = """Use `<a href=\"/admin\">link</a>`.
Use ``<img src=\"../../outside.png\">``.
<a href="../../real.md">Real</a>
"""

        self.assertEqual(
            list(project_context_markdown.markdown_link_targets(markdown)),
            ["../../real.md"],
        )

    def test_html_form_feed_attribute_whitespace_is_scanned(self):
        markdown = '<a href\f=\f"javascript:alert(1)">x</a>'

        self.assertEqual(
            list(project_context_markdown.markdown_link_targets(markdown)),
            ["javascript:alert(1)"],
        )

    def test_multiline_markdown_link_destinations_are_extracted(self):
        markdown = """[outside](
../../outside.md
)
[angle](
<../../../angle.md>
)
[title](../../titled.md
 "Title")
"""

        self.assertEqual(
            list(project_context_markdown.markdown_link_targets(markdown)),
            ["../../outside.md", "<../../../angle.md>", "../../titled.md"],
        )

    def test_reference_definition_allows_one_destination_line_break(self):
        markdown = """[outside][path]

[path]:
  ../../outside.md
[script]:
  javascript:alert(1)
[foo\\]]: javascript:alert(2)
"""

        self.assertEqual(
            list(project_context_markdown.markdown_link_targets(markdown)),
            [
                "../../outside.md",
                "javascript:alert(1)",
                "javascript:alert(2)",
            ],
        )

    def test_unmatched_code_span_cannot_hide_a_later_block_link(self):
        markdown = """`open

## Heading

[outside](../../outside.md)

`close
"""

        self.assertEqual(
            list(project_context_markdown.markdown_link_targets(markdown)),
            ["../../outside.md"],
        )

    def test_markdown_syntax_inside_raw_html_block_is_not_a_link(self):
        markdown = """<div>
[example](../../outside.md)
</div>

[real](../real.md)
"""

        self.assertEqual(
            list(project_context_markdown.markdown_link_targets(markdown)),
            ["../real.md"],
        )

    def test_indented_paragraph_continuation_and_nested_labels_are_scanned(self):
        markdown = """Paragraph continuation
    [outside](../../outside.md)

[![alt](image.png)](../../../outer.md)
[text ![alt](nested.png)](../../second.md)
"""

        self.assertEqual(
            list(project_context_markdown.markdown_link_targets(markdown)),
            [
                "../../outside.md",
                "image.png",
                "../../../outer.md",
                "nested.png",
                "../../second.md",
            ],
        )

    def test_encoded_html_and_unsafe_schemes_cannot_hide_escape(self):
        self.assertEqual(
            project_context_markdown.clean_link_target(
                "..&#47;..&#x2F;outside.md"
            ),
            "../../outside.md",
        )
        self.assertEqual(
            project_context_markdown.repo_relative_link_path(
                "docs/project-context.md", "../../../../foo://bar"
            ),
            None,
        )
        for target in ("file:///etc/passwd", "javascript:alert(1)", "data:text/html,x"):
            self.assertIsNotNone(project_context_markdown.unsafe_link_scheme(target))
        for target in (
            "java&#x09;script:alert(1)",
            "java%0Ascript:alert(1)",
            "jav&#x0D;ascript:alert(1)",
        ):
            self.assertEqual(
                project_context_markdown.unsafe_link_scheme(target),
                "javascript",
            )
            self.assertIsNone(project_context_markdown.relative_link_target(target))
        self.assertEqual(
            list(
                project_context_markdown.markdown_link_targets(
                    "<javascript:alert(1)>"
                )
            ),
            ["javascript:alert(1)"],
        )

    def test_h1_ends_canonical_h2_section(self):
        links, errors = project_context_markdown.canonical_section_links(
            "## 근거\n설명만\n# 별도 문서\n- [Source](../src.py)\n",
            "근거",
        )
        self.assertEqual(links, [])
        self.assertTrue(errors)

    def test_generated_index_markers_must_be_outside_fences(self):
        hidden_cases = ("""```md
<!-- project-context:index:start -->
<!-- project-context:index:end -->
```
""", """<pre>
<!-- project-context:index:start -->
<!-- project-context:index:end -->
</pre>
""", """    <!-- project-context:index:start -->
    <!-- project-context:index:end -->
""")
        for markdown in hidden_cases:
            with self.subTest(markdown=markdown):
                extracted, errors = project_context_index.extract_context_index(markdown)
                self.assertIsNone(extracted)
                self.assertTrue(errors)

    def test_hidden_index_marker_example_does_not_block_insert_or_remove(self):
        hidden = """# Guide

```md
<!-- project-context:index:start -->
<!-- project-context:index:end -->
```
"""
        rendered = """<!-- project-context:index:start -->
## Routes
<!-- project-context:index:end -->"""

        updated, changed = project_context_index.replace_or_insert_home_context_index(
            hidden, rendered
        )
        removed, removed_changed = project_context_index.remove_context_index(updated)

        self.assertTrue(changed)
        self.assertTrue(removed_changed)
        self.assertEqual(removed, hidden)

    def test_home_index_inserts_before_visible_evidence_heading(self):
        markdown = """# Home

```md
## 근거
```

## 근거

- [Source](../src.py)
"""
        rendered = """<!-- project-context:index:start -->
## Routes
<!-- project-context:index:end -->"""

        updated, changed = project_context_index.replace_or_insert_home_context_index(
            markdown, rendered
        )

        self.assertTrue(changed)
        self.assertGreater(updated.index(rendered), updated.index("```md"))
        self.assertLess(updated.index(rendered), updated.rindex("## 근거"))

    def test_home_index_removes_only_an_adjacent_duplicate_heading(self):
        rendered = """<!-- project-context:index:start -->
## 컨텍스트 인덱스
<!-- project-context:index:end -->"""
        markdown = f"""# Home

## 컨텍스트 인덱스

{rendered}
"""

        updated, changed = project_context_index.replace_or_insert_home_context_index(
            markdown, rendered
        )
        repeated, repeated_changed = (
            project_context_index.replace_or_insert_home_context_index(updated, rendered)
        )

        self.assertTrue(changed)
        self.assertEqual(updated.count("## 컨텍스트 인덱스"), 1)
        self.assertEqual(repeated, updated)
        self.assertFalse(repeated_changed)


class RouteEvidenceTest(unittest.TestCase):
    def test_guide_and_search_use_different_scope_sections(self):
        guide = route_markdown("orders.guide") + "\n## 시작 위치\n\n- [Wrong](../../../src/wrong.py)\n"
        search = route_markdown("orders.search", route_type="search") + "\n## 근거\n\n- [Wrong](../../../src/wrong.py)\n"

        guide_sources, guide_errors = project_context_evidence.route_source_links(
            "docs/project-context/orders/guide.md", guide
        )
        search_sources, search_errors = project_context_evidence.route_source_links(
            "docs/project-context/orders/search.md", search
        )

        self.assertEqual(guide_sources, {"src/orders/service.py"})
        self.assertEqual(search_sources, {"src/orders/service.py"})
        self.assertEqual(guide_errors, [])
        self.assertEqual(search_errors, [])

    def test_collects_route_sources_by_page(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            route = root / "docs/project-context/orders/guide.md"
            route.parent.mkdir(parents=True)
            route.write_text(route_markdown("orders.guide"), encoding="utf-8")

            sources = project_context_evidence.collect_route_sources_by_page(
                root, ["docs/project-context/orders/guide.md"]
            )

            self.assertEqual(
                sources,
                {
                    "docs/project-context/orders/guide.md": {
                        "src/orders/service.py"
                    }
                },
            )


class RouteIndexTest(unittest.TestCase):
    def test_builds_index_for_guide_and_search_without_copying_terms_to_markdown(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            home = root / "docs/project-context.md"
            area = root / "docs/project-context/orders/index.md"
            guide = root / "docs/project-context/orders/guide.md"
            search = root / "docs/project-context/orders/search.md"
            area.parent.mkdir(parents=True)
            home.write_text(
                """---
generated_by: project-context
source_commit: deadbeef
updated_at: 2026-08-02T00:00:00.000Z
mode: multi-page
title: 주문 프로젝트
description: 주문 영역의 시작점을 안내한다
read_when: 주문 관련 질문의 영역을 고를 때
---

# Project Context

<!-- project-context:index:start -->
<!-- project-context:index:end -->
""",
                encoding="utf-8",
            )
            area.write_text(
                """---
title: 주문
description: 주문 영역
read_when: 주문 기능을 조사할 때
generated_by: project-context-index
---

# 주문

<!-- project-context:index:start -->
<!-- project-context:index:end -->
""",
                encoding="utf-8",
            )
            guide.write_text(route_markdown("orders.guide"), encoding="utf-8")
            search.write_text(
                route_markdown(
                    "orders.search",
                    route_type="search",
                    user_terms='["주문 찾기"]',
                    code_terms='["OrderQuery"]',
                ).replace("title: 주문 취소", "title: 주문 검색"),
                encoding="utf-8",
            )
            docs = [
                "docs/project-context.md",
                "docs/project-context/orders/index.md",
                "docs/project-context/orders/guide.md",
                "docs/project-context/orders/search.md",
            ]

            route_index, route_errors = project_context_index.build_route_index(
                root, "docs/project-context.md", docs
            )
            rendered, render_errors = project_context_index.render_context_indexes(
                root, "docs/project-context.md", docs
            )

            self.assertEqual(route_errors, [])
            self.assertEqual(
                [entry["route_id"] for entry in route_index],
                ["orders.guide", "orders.search"],
            )
            self.assertEqual(route_index[1]["type"], "search")
            self.assertEqual(
                route_index[1]["description"],
                "주문 취소 코드를 찾고 검증하는 경로",
            )
            self.assertEqual(
                route_index[1]["area_path"],
                "docs/project-context/orders/index.md",
            )
            self.assertEqual(render_errors, [])
            generated = "\n".join(rendered.values())
            self.assertNotIn("주문 찾기", generated)
            self.assertNotIn("OrderQuery", generated)

    def test_single_page_home_is_an_explicit_guide_route(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            home = root / "docs/project-context.md"
            home.parent.mkdir(parents=True)
            home.write_text(
                route_markdown("home").replace(
                    "---\n\n# 주문 취소",
                    "mode: single-page\n---\n\n# 주문 취소",
                    1,
                ),
                encoding="utf-8",
            )

            route_index, errors = project_context_index.build_route_index(
                root, "docs/project-context.md", ["docs/project-context.md"]
            )

            self.assertEqual(errors, [])
            self.assertEqual(route_index[0]["route_id"], "home")
            self.assertIsNone(route_index[0]["area_path"])

    def test_single_page_home_rejects_a_stale_generated_index(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            home = root / "docs/project-context.md"
            home.parent.mkdir(parents=True)
            markdown = route_markdown("home").replace(
                "---\n\n# 주문 취소",
                "mode: single-page\n---\n\n# 주문 취소",
                1,
            )
            home.write_text(
                markdown
                + "\n<!-- project-context:index:start -->\n"
                + "<!-- project-context:index:end -->\n",
                encoding="utf-8",
            )

            errors = validate_project_context._validate_indexes(
                root, ["docs/project-context.md"]
            )

            self.assertTrue(any("must not contain" in error for error in errors))

    def test_multi_page_home_rejects_duplicate_context_index_heading(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            home = root / "docs/project-context.md"
            area = root / "docs/project-context/orders/index.md"
            route = root / "docs/project-context/orders/cancel.md"
            route.parent.mkdir(parents=True)
            home_text = """---
title: 프로젝트 지도
description: 프로젝트 영역과 route를 찾는 홈
read_when: 관련 영역을 처음 선택할 때
mode: multi-page
---

# 프로젝트 지도
"""
            home.write_text(home_text, encoding="utf-8")
            area.write_text(
                project_context_index.new_area_index_markdown("orders"),
                encoding="utf-8",
            )
            route.write_text(route_markdown("orders.cancel"), encoding="utf-8")
            docs = [
                "docs/project-context.md",
                "docs/project-context/orders/cancel.md",
                "docs/project-context/orders/index.md",
            ]
            rendered, render_errors = project_context_index.render_context_indexes(
                root, "docs/project-context.md", docs
            )
            self.assertEqual(render_errors, [])
            self.assertIsNotNone(rendered)
            home.write_text(
                home_text
                + "\n## 컨텍스트 인덱스\n\n"
                + rendered["docs/project-context.md"]
                + "\n",
                encoding="utf-8",
            )
            area_text, _ = project_context_index.replace_context_index(
                area.read_text(encoding="utf-8"),
                rendered["docs/project-context/orders/index.md"],
            )
            area.write_text(area_text, encoding="utf-8")

            errors = validate_project_context._validate_indexes(root, docs)

            self.assertTrue(any("exactly one" in error for error in errors))

    def test_mode_and_route_count_must_agree(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            home = root / "docs/project-context.md"
            route = root / "docs/project-context/orders/guide.md"
            route.parent.mkdir(parents=True)
            home.write_text("---\nmode: multi-page\n---\n", encoding="utf-8")

            _, empty_errors = project_context_index.build_route_index(
                root, "docs/project-context.md", ["docs/project-context.md"]
            )
            self.assertTrue(any("requires at least one route" in error for error in empty_errors))

            home.write_text(
                route_markdown("home").replace(
                    "---\n\n# 주문 취소",
                    "mode: single-page\n---\n\n# 주문 취소",
                    1,
                ),
                encoding="utf-8",
            )
            route.write_text(route_markdown("orders.guide"), encoding="utf-8")
            _, mixed_errors = project_context_index.build_route_index(
                root,
                "docs/project-context.md",
                ["docs/project-context.md", "docs/project-context/orders/guide.md"],
            )
            self.assertTrue(any("must not have separate route" in error for error in mixed_errors))


class RouteLookupTest(unittest.TestCase):
    def entry(self, route_id, *, user=(), canonical=(), code=(), read_when=""):
        return {
            "route_id": route_id,
            "type": "guide",
            "title": route_id,
            "description": route_id,
            "read_when": read_when,
            "route_path": f"docs/project-context/routes/{route_id}.md",
            "area_path": "docs/project-context/routes/index.md",
            "user_terms": list(user),
            "canonical_terms": list(canonical),
            "context_path": None,
            "code_terms": list(code),
        }

    def test_routes_korean_query_and_does_not_search_read_when(self):
        routes = [
            self.entry(
                "orders.cancel",
                user=("주문 취소",),
                read_when="환불 처리 위치를 조사할 때",
            )
        ]

        selected = project_context_index.lookup_routes(routes, "주문 취소 구현 어디야")
        missed = project_context_index.lookup_routes(routes, "환불 처리 위치")

        self.assertEqual(
            selected["selected_routes"]["primary"]["route_id"],
            "orders.cancel",
        )
        self.assertFalse(selected["ambiguous"])
        self.assertNotIn("fallback", selected)
        self.assertFalse(missed["matched"])
        self.assertEqual(missed["fallback"], {"kind": "home-area-summary"})

    def test_uses_field_priority_then_distinct_match_count(self):
        routes = [
            self.entry("z-user", user=("cancelorder",)),
            self.entry("a-code", code=("cancelorder",)),
        ]

        result = project_context_index.lookup_routes(routes, "CancelOrder")

        self.assertEqual(
            result["selected_routes"]["primary"]["route_id"], "z-user"
        )

        routes = [
            self.entry("one", user=("주문", "취소")),
            self.entry("two", user=("주문",)),
        ]
        result = project_context_index.lookup_routes(routes, "주문 취소")
        self.assertEqual(result["selected_routes"]["primary"]["route_id"], "one")

    def test_prefers_longer_term_before_field_and_bounds_code_identifiers(self):
        routes = [
            self.entry("short-user", user=("Order",)),
            self.entry("long-code", code=("CancelOrderCommand",)),
        ]

        result = project_context_index.lookup_routes(
            routes, "Order CancelOrderCommand 구현"
        )
        partial = project_context_index.lookup_routes(
            [self.entry("code", code=("Order",))], "PreOrder"
        )

        self.assertEqual(
            result["selected_routes"]["primary"]["route_id"], "long-code"
        )
        self.assertFalse(partial["matched"])

    def test_returns_ambiguity_without_lexical_selection_and_caps_payload(self):
        routes = [self.entry(route_id, user=("주문",)) for route_id in "dcba"]

        result = project_context_index.lookup_routes(routes, "주문")

        self.assertTrue(result["ambiguous"])
        self.assertIsNone(result["selected_routes"]["primary"])
        self.assertEqual(result["tie_count"], 4)
        self.assertTrue(result["overflow"])
        self.assertTrue(result["preview_only"])
        self.assertEqual(result["selected_routes"]["supplemental"], [])
        self.assertEqual(result["candidates"], [])
        self.assertEqual(
            [route["route_id"] for route in result["preview"]],
            ["a", "b", "c"],
        )
        self.assertEqual(result["fallback"]["kind"], "area-index")

    def test_can_limit_lookup_to_one_area(self):
        routes = [
            self.entry("orders", user=("조회",)),
            self.entry("billing", user=("조회",)),
        ]
        routes[0]["area_path"] = "docs/project-context/orders/index.md"
        routes[1]["area_path"] = "docs/project-context/billing/index.md"

        result = project_context_index.lookup_routes(routes, "조회", area="billing")

        self.assertEqual(
            result["selected_routes"]["primary"]["route_id"], "billing"
        )

    def test_first_user_term_must_route_uniquely_to_its_owner(self):
        routes = [
            self.entry("orders", user=("조회", "주문 조회")),
            self.entry("billing", user=("조회", "결제 조회")),
        ]

        errors = project_context_index.validate_primary_route_terms(routes)

        self.assertEqual(len(errors), 2)
        self.assertTrue(all("first user_term" in error for error in errors))


class ResolutionContractTest(unittest.TestCase):
    def route(self, route_id, route_path, *, route_type="guide", code=()):
        return {
            "route_id": route_id,
            "route_path": route_path,
            "type": route_type,
            "code_terms": list(code),
        }

    def candidate(self, candidate_id, member, code_term):
        return {
            "id": candidate_id,
            "fingerprint": "a" * 64,
            "candidate_kind": "spring",
            "member_paths": [member],
            "candidate_code_terms": [code_term],
        }

    def resolution(self, candidate_id, route_path, route_type="guide"):
        return {
            "id": candidate_id,
            "fingerprint": "a" * 64,
            "resolution": route_type,
            "target_path": route_path,
            "reason_code": "",
            "reason": "",
        }

    def test_same_workflow_spring_fragments_can_share_one_route(self):
        route_path = "docs/project-context/security/auth.md"
        candidates = [
            self.candidate("spring:auth", "src/AuthService.java", "AuthService"),
            self.candidate("spring:login", "src/LoginController.java", "LoginController"),
        ]
        routes = [
            self.route(
                "security.auth",
                route_path,
                code=("AuthService", "LoginController"),
            )
        ]
        dependencies = {
            route_path: {
                "source_paths": ["src/AuthService.java", "src/LoginController.java"],
                "member_paths": ["src/AuthService.java", "src/LoginController.java"],
            }
        }
        entries = [
            self.resolution(candidate["id"], route_path)
            for candidate in candidates
        ]

        normalized = project_context_plan.validate_resolutions(
            candidates, routes, dependencies, entries
        )

        self.assertEqual([entry["target_path"] for entry in normalized], [route_path] * 2)

        seeded, _ = project_context_plan.seed_resolutions(
            candidates,
            routes,
            dependencies,
            {
                "inventory_version": project_context_plan.INVENTORY_VERSION,
                "resolutions": entries,
            },
        )
        self.assertEqual([entry["target_path"] for entry in seeded], [route_path] * 2)

    def test_each_spring_fragment_requires_one_of_its_code_terms(self):
        route_path = "docs/project-context/security/auth.md"
        candidates = [
            self.candidate("spring:auth", "src/AuthService.java", "AuthService"),
            self.candidate("spring:login", "src/LoginController.java", "LoginController"),
        ]
        routes = [self.route("security.auth", route_path, code=("AuthService",))]
        dependencies = {
            route_path: {
                "source_paths": ["src/AuthService.java", "src/LoginController.java"],
                "member_paths": ["src/AuthService.java", "src/LoginController.java"],
            }
        }
        entries = [
            self.resolution(candidate["id"], route_path)
            for candidate in candidates
        ]

        with self.assertRaisesRegex(ValueError, "LoginController"):
            project_context_plan.validate_resolutions(
                candidates, routes, dependencies, entries
            )

if __name__ == "__main__":
    unittest.main()
