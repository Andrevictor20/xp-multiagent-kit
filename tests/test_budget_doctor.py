#!/usr/bin/env python3
"""tests/test_budget_doctor.py — Testes TDD para xp kit doctor --budget e benchmark/boot_cost.py (F9)."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))


class TestBudgetDoctorAndBootCost(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.home = self.root / "home"
        self.proj = self.root / "proj"
        (self.home / ".gemini" / "config" / "skills").mkdir(parents=True)
        (self.home / ".gemini" / "config" / "plugins" / "rtk").mkdir(parents=True)
        (self.proj / ".agents" / "memory").mkdir(parents=True)

        (self.home / ".gemini" / "config" / "AGENTS.md").write_text("# Global\n1. PT-BR\n", encoding="utf-8")
        (self.home / ".gemini" / "config" / "mcp_config.json").write_text('{"mcpServers": {}}\n', encoding="utf-8")
        (self.proj / "AGENTS.md").write_text("# Local\nThin Harness\n", encoding="utf-8")
        (self.proj / ".agents" / "memory" / "PROJECT_MEMORY.md").write_text("# Memory\nOK\n", encoding="utf-8")

        ignores = ".agents/runtime/\n.agents/memory/.memory_index.db\n*.sqlite\n*.db\n*.lock\npackage-lock.json\n"
        (self.proj / ".antigravityignore").write_text(ignores, encoding="utf-8")
        (self.proj / ".geminiignore").write_text(ignores, encoding="utf-8")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_audit_budget_healthy_workspace_passes(self) -> None:
        from scripts.budget_doctor import audit_budget, format_budget_report

        rep = audit_budget(self.proj, home_dir=self.home)
        self.assertTrue(rep["ok"])
        self.assertEqual(rep["errors"], [])
        self.assertEqual(rep["warnings"], [])
        self.assertLessEqual(rep["rules_total_bytes"], 8000)
        rendered = format_budget_report(rep)
        self.assertIn("BUDGET DOCTOR", rendered)

    def test_audit_budget_fails_over_8000_bytes_and_flags_mcp_overlap_and_skills_bloat(self) -> None:
        from scripts.budget_doctor import audit_budget

        (self.proj / "AGENTS.md").write_text("x" * 8200, encoding="utf-8")
        (self.home / ".gemini" / "config" / "mcp_config.json").write_text(
            json.dumps({"mcpServers": {"playwright": {}, "chrome-devtools": {}}}),
            encoding="utf-8",
        )
        for i in range(14):
            sdir = self.home / ".gemini" / "config" / "skills" / f"skill-{i:02d}"
            sdir.mkdir()
            (sdir / "SKILL.md").write_text(f"---\nname: skill-{i:02d}\ndescription: Desc {i}\n---\n", encoding="utf-8")
        (self.proj / ".geminiignore").write_text("node_modules/\n", encoding="utf-8")

        rep = audit_budget(self.proj, home_dir=self.home)
        self.assertFalse(rep["ok"])
        self.assertTrue(any("8.000" in e or "8000" in e for e in rep["errors"]))
        self.assertTrue(any("playwright" in w and "chrome-devtools" in w for w in rep["warnings"]))
        self.assertTrue(any("skills" in w.lower() for w in rep["warnings"]))
        self.assertTrue(any("ignore" in w.lower() for w in rep["warnings"]))

    def test_xp_cli_kit_doctor_budget_runs_cleanly_on_real_repo(self) -> None:
        res = subprocess.run(
            [sys.executable, str(ROOT_DIR / "scripts" / "xp"), "kit", "doctor", "--budget"],
            cwd=str(ROOT_DIR),
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, msg=res.stderr + res.stdout)
        self.assertIn("BUDGET DOCTOR", res.stdout)
        self.assertIn("AGENTS.md", res.stdout)

    def test_boot_cost_benchmark_static_measurement(self) -> None:
        from benchmark.boot_cost import measure_static_boot_cost

        res = measure_static_boot_cost(self.proj, home_dir=self.home)
        self.assertTrue(res["within_target"])
        self.assertEqual(res["active_mcps"], 0)
        self.assertLess(res["estimated_boot_tokens"], 5000)

    def test_ac_01_audit_budget_counts_plugin_workspace_and_user_skills(self) -> None:
        """AC-01: budget_doctor deve contabilizar skills de plugins, workspace e ~/.agents/skills."""
        from scripts.budget_doctor import audit_budget, format_budget_report

        # Plugin pesado com 12 skills longas
        plugin_skills = self.home / ".gemini" / "config" / "plugins" / "heavy-plugin" / "skills"
        for i in range(12):
            sdir = plugin_skills / f"plug-skill-{i:02d}"
            sdir.mkdir(parents=True)
            (sdir / "SKILL.md").write_text(
                f"---\nname: plug-skill-{i:02d}\ndescription: {'D' * 400}\n---\n# Body\n",
                encoding="utf-8",
            )
        # Skill no workspace (.agents/skills)
        ws_skill = self.proj / ".agents" / "skills" / "local-skill"
        ws_skill.mkdir(parents=True)
        (ws_skill / "SKILL.md").write_text("---\nname: local-skill\ndescription: Local skill desc\n---\n", encoding="utf-8")
        # Skill em ~/.agents/skills
        usr_skill = self.home / ".agents" / "skills" / "user-skill"
        usr_skill.mkdir(parents=True)
        (usr_skill / "SKILL.md").write_text("---\nname: user-skill\ndescription: User skill desc\n---\n", encoding="utf-8")

        rep = audit_budget(self.proj, home_dir=self.home)
        self.assertEqual(rep["plugin_skills_count"], 12)
        self.assertEqual(rep["workspace_skills_count"], 1)
        self.assertEqual(rep["user_skills_count"], 1)
        self.assertEqual(rep["total_skills_count"], 14)
        self.assertGreater(rep["plugin_skills_tokens"], 1000)
        self.assertGreater(rep["estimated_boot_tokens"], rep["rules_total_tokens"] + rep["skills_frontmatter_tokens"] + 1000)
        self.assertTrue(any("plugin" in w.lower() or "skills" in w.lower() for w in rep["warnings"]))
        rendered = format_budget_report(rep)
        self.assertIn("heavy-plugin", rendered)


if __name__ == "__main__":
    unittest.main()
