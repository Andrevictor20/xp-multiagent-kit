#!/usr/bin/env python3
import os
import tempfile
import unittest
from pathlib import Path

from scripts.apply_ignore_rules import (
    get_template_content,
    apply_ignore_to_directory,
    merge_ignore_content,
)


class TestApplyIgnoreRules(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.project_path = Path(self.temp_dir.name)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_get_template_content(self):
        content = get_template_content()
        self.assertTrue(len(content) > 100)
        self.assertIn("node_modules", content)
        self.assertIn("__pycache__", content)
        self.assertIn(".git", content)

    def test_apply_ignore_to_directory(self):
        template = "# Ignore Template Test\nnode_modules/\n"
        created = apply_ignore_to_directory(self.project_path, template)

        self.assertIn(".geminiignore", created)
        self.assertIn(".antigravityignore", created)

        gemini_ignore = self.project_path / ".geminiignore"
        antigravity_ignore = self.project_path / ".antigravityignore"

        self.assertTrue(gemini_ignore.is_file())
        self.assertTrue(antigravity_ignore.is_file())
        self.assertEqual(gemini_ignore.read_text(encoding="utf-8"), template)
        self.assertEqual(antigravity_ignore.read_text(encoding="utf-8"), template)

    def test_apply_ignore_handles_permission_error_gracefully(self):
        template = "# Ignore Template Test\n"
        # Test against non-existent or read-only directory
        non_existent = self.project_path / "does_not_exist"
        created = apply_ignore_to_directory(non_existent, template)
        self.assertEqual(created, [])

    def test_template_contains_kit_runtime_sqlite_and_lockfiles(self):
        content = get_template_content()
        for required in (
            ".agents/runtime/",
            ".agents/memory/.memory_index.db",
            ".agents/memory/.memory_index.db-*",
            ".agents/memory/archive/",
            "benchmark/results/",
            "*.sqlite",
            "*.sqlite3",
            "*.db",
            "*.lock",
            "package-lock.json",
            "pnpm-lock.yaml",
            "yarn.lock",
        ):
            self.assertIn(required, content, f"Padrão ausente no template: {required}")

    def test_merge_ignore_content_is_idempotent_and_preserves_custom_lines(self):
        existing = "# Custom\nmy_custom_dir/\nnode_modules/\n"
        template = "# Template\nnode_modules/\n.agents/runtime/\n*.sqlite\n"
        merged = merge_ignore_content(existing, template)
        self.assertIn("my_custom_dir/", merged)
        self.assertIn(".agents/runtime/", merged)
        self.assertIn("*.sqlite", merged)
        self.assertEqual(merged.count("node_modules/"), 1)
        # Segunda execução não altera nada
        merged2 = merge_ignore_content(merged, template)
        self.assertEqual(merged, merged2)


if __name__ == "__main__":
    unittest.main()
