#!/usr/bin/env python3
"""tests/test_xp_cli.py — Testes unitários para o CLI scripts/xp"""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class TestXpCLI(unittest.TestCase):
    def setUp(self):
        self.test_dir = tempfile.mkdtemp()
        self.orig_env = os.environ.get("KIT_RUNTIME_DIR")
        os.environ["KIT_RUNTIME_DIR"] = self.test_dir

    def tearDown(self):
        if self.orig_env is not None:
            os.environ["KIT_RUNTIME_DIR"] = self.orig_env
        else:
            os.environ.pop("KIT_RUNTIME_DIR", None)
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_xp_cli_contract_init(self):
        cmd = [sys.executable, "scripts/xp", "contract", "init", "--risk", "L0", "--goal", "CLI test"]
        res = subprocess.run(cmd, capture_output=True, text=True)
        self.assertEqual(res.returncode, 0)
        self.assertIn("Contract initialized", res.stdout)

    def test_xp_cli_approve(self):
        cmd = [sys.executable, "scripts/xp", "approve", "migration_123"]
        res = subprocess.run(cmd, capture_output=True, text=True)
        self.assertEqual(res.returncode, 0)
        self.assertIn("Aprovação humana registrada", res.stdout)

    def test_xp_cli_kit_pack_list_and_enable(self):
        cmd = [sys.executable, "scripts/xp", "kit", "pack", "list"]
        res = subprocess.run(cmd, capture_output=True, text=True)
        self.assertEqual(res.returncode, 0)
        self.assertIn("design", res.stdout)

        cmd_enable = [sys.executable, "scripts/xp", "kit", "pack", "enable", "design"]
        res_enable = subprocess.run(cmd_enable, capture_output=True, text=True)
        self.assertEqual(res_enable.returncode, 0)
        self.assertIn("Pack 'design' ativado", res_enable.stdout)

    def test_xp_cli_policy_list_and_show(self):
        res_list = subprocess.run([sys.executable, "scripts/xp", "policy", "list"], capture_output=True, text=True)
        self.assertEqual(res_list.returncode, 0)
        self.assertIn("token-economy", res_list.stdout)

        res_show = subprocess.run([sys.executable, "scripts/xp", "policy", "show", "token-economy"], capture_output=True, text=True)
        self.assertEqual(res_show.returncode, 0)
        self.assertIn("Token Economy", res_show.stdout)

    def test_xp_cli_start_aggregates_contract_flow_and_jit_context(self):
        cmd = [
            sys.executable, "scripts/xp", "start",
            "--risk", "L1",
            "--goal", "Ajustar parser com segurança",
            "--scope", "scripts/xp",
            "--verify", "python3 -m unittest tests/test_xp_cli.py",
            "--query", "Thin Harness",
        ]
        res = subprocess.run(cmd, capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, msg=res.stderr + res.stdout)
        self.assertIn("[xp start]", res.stdout)
        self.assertTrue((Path(self.test_dir) / "run.json").is_file())
        self.assertIn("JIT", res.stdout)

    def test_agents_md_defines_l0_express_route_and_lean_output(self):
        txt = Path("AGENTS.md").read_text(encoding="utf-8")
        self.assertIn("Rota Expressa `L0`/`L1` simples", txt)
        self.assertIn("pula `xp contract`, `xp gate`", txt)
        self.assertIn("xp start", txt)
        self.assertIn("300 linhas", txt)

    def test_ac_03_kit_pack_enable_and_disable_links_skills_and_persists_state(self):
        """AC-03: xp kit pack enable/disable deve persistir estado e vincular skills do pack no destino."""
        target = Path(self.test_dir) / "sample_proj"
        target.mkdir(parents=True)

        res_en = subprocess.run(
            [sys.executable, "scripts/xp", "kit", "pack", "enable", "vito", "--dir", str(target)],
            capture_output=True,
            text=True,
        )
        self.assertEqual(res_en.returncode, 0, res_en.stderr + res_en.stdout)
        self.assertIn("Pack 'vito' ativado", res_en.stdout)
        linked_skill = target / ".agents" / "skills" / "vito-prototype-fidelity"
        self.assertTrue(linked_skill.exists(), "Pack skill should be linked into target project")
        state_file = Path(self.test_dir) / "packs_enabled.json"
        self.assertTrue(state_file.is_file())

        res_dis = subprocess.run(
            [sys.executable, "scripts/xp", "kit", "pack", "disable", "vito", "--dir", str(target)],
            capture_output=True,
            text=True,
        )
        self.assertEqual(res_dis.returncode, 0, res_dis.stderr + res_dis.stdout)
        self.assertFalse(linked_skill.exists(), "Pack skill link should be removed on disable")

    def test_ac_04_agy_wrapper_prioritizes_kit_root_and_dynamic_date_in_installer(self):
        """AC-04: agy-wrapper.sh prioriza KIT_ROOT e kit_installer não usa data fixa 2026-10-16."""
        wrapper = Path("scripts/global-token-optimizer/agy-wrapper.sh").read_text(encoding="utf-8")
        self.assertIn("KIT_ROOT", wrapper)
        installer = Path("scripts/kit_installer.py").read_text(encoding="utf-8")
        self.assertNotIn('"2026-10-16"', installer)


if __name__ == "__main__":
    unittest.main()
