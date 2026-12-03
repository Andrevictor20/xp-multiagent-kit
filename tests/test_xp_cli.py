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
        self.assertIn("Rota Expressa", txt)
        self.assertIn("xp start", txt)
        self.assertIn("300 linhas", txt)


if __name__ == "__main__":
    unittest.main()
