from __future__ import annotations

import sys
import unittest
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

import project_context_profile  # noqa: E402


class ProjectContextProfileTomllibTest(unittest.TestCase):
    def test_parse_version_catalog_delegates_toml_syntax_to_tomllib(self):
        catalog = '''[versions]
spring = "3.5.0"

[plugins]
spring-boot = { id = "org.springframework.boot", version.ref = "spring" }

[libraries]
spring.web = { group = "org.springframework.boot", name = "spring-boot-starter-web" }
'''

        with mock.patch.object(
            project_context_profile.tomllib,
            "loads",
            wraps=project_context_profile.tomllib.loads,
        ) as loads:
            plugins, libraries = project_context_profile._parse_version_catalog(
                catalog
            )

        loads.assert_called_once()
        self.assertEqual(
            plugins,
            {"spring.boot": "org.springframework.boot"},
        )
        self.assertEqual(
            libraries,
            {"spring.web": "org.springframework.boot:spring-boot-starter-web"},
        )

    def test_parse_version_catalog_keeps_accessor_collisions_unresolved(self):
        plugins, libraries = project_context_profile._parse_version_catalog(
            '''[libraries]
spring-web = "org.springframework.boot:spring-boot-starter-web:3.5.0"
spring.web = "org.springframework.boot:spring-boot-starter-webflux:3.5.0"
'''
        )

        self.assertEqual(plugins, {})
        self.assertEqual(libraries, {})

    def test_parse_version_catalog_discards_partially_malformed_input(self):
        parsed = project_context_profile._parse_version_catalog(
            '''[plugins]
spring-boot = { id = "org.springframework.boot", version = "3.5.0" }
this is invalid

[libraries]
spring-web = "org.springframework.boot:spring-boot-starter-web:3.5.0"
'''
        )

        self.assertEqual(parsed, ({}, {}))

    def test_parse_version_catalog_preserves_multiline_inline_table_support(self):
        _, libraries = project_context_profile._parse_version_catalog(
            '''[libraries]
spring-web = {
    module = "org.springframework.boot:spring-boot-starter-web",
    version = "{3.5#stable}"
} # trailing comment }
'''
        )

        self.assertEqual(
            libraries,
            {"spring.web": "org.springframework.boot:spring-boot-starter-web"},
        )

    def test_parse_version_catalog_preserves_gradle_value_validation(self):
        valid = project_context_profile._parse_version_catalog(
            '''[versions]
spring = { strictly = "[3.5,4.0[", rejectAll = true }

[bundles]
web = ["spring-web"]

[libraries]
spring-web = { module = "org.springframework.boot:spring-boot-starter-web", version.ref = "spring" }
'''
        )
        invalid = project_context_profile._parse_version_catalog(
            '''[versions]
spring = ["3.5.0"]

[libraries]
spring-web = { module = "org.springframework.boot:spring-boot-starter-web" }
'''
        )

        self.assertEqual(
            valid[1],
            {"spring.web": "org.springframework.boot:spring-boot-starter-web"},
        )
        self.assertEqual(invalid, ({}, {}))

    def test_handwritten_toml_parser_helpers_are_removed(self):
        for name in (
            "_scan_toml",
            "_without_toml_comment",
            "_toml_collection_balance",
            "_toml_string",
            "_toml_value_end",
            "_toml_inline_table",
            "_toml_string_array",
            "_toml_assignment",
            "_valid_catalog_value",
        ):
            with self.subTest(name=name):
                self.assertFalse(hasattr(project_context_profile, name))


class ProjectContextProfileTomllibIntegrationTest(ProjectContextGitTestCase):
    def test_profile_detection_expands_tomllib_catalog_aliases(self):
        commit = self.commit_files(
            {
                "gradle/libs.versions.toml": '''[plugins]
spring-boot = { id = "org.springframework.boot", version = "3.5.0" }

[libraries]
spring-web = { module = "org.springframework.boot:spring-boot-starter-web" }
''',
                "build.gradle.kts": '''plugins {
    alias(libs.plugins.spring.boot)
}
dependencies {
    implementation(libs.spring.web)
}
''',
            },
            "add tomllib version catalog fixture",
        )

        profile = project_context_profile.detect_project_profile(self.root, commit)

        self.assertEqual(profile["id"], "spring")
        self.assertIn("web", profile["capabilities"])


if __name__ == "__main__":
    unittest.main()
