#!/usr/bin/env python3
"""tests/test_xp_session.py — Testes unitários para xp_session.py (AC-11)"""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from scripts.xp_session import compact_session_text, create_handoff_contract, flush_session_memory, resume_session


class TestXpSession(unittest.TestCase):
    def test_compact_session_text(self) -> None:
        short = "linha 1\nlinha 2\nlinha 3"
        self.assertEqual(compact_session_text(short), short)

        long_text = "\n".join(f"log line {i} with some content" for i in range(100))
        compacted = compact_session_text(long_text, max_chars=200)
        self.assertIn("linhas compactadas", compacted)
        self.assertLess(len(compacted), len(long_text))

    def test_resume_session(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tfile = Path(tmp) / "transcript.jsonl"
            tfile.write_text(
                json.dumps({"type": "USER_INPUT", "content": "Olá assistente"}) + "\n" +
                json.dumps({"type": "PLANNER_RESPONSE", "content": "Olá!"}) + "\n",
                encoding="utf-8"
            )
            res = resume_session(str(tfile))
            self.assertEqual(res["status"], "RESUMED")
            self.assertEqual(res["steps_count"], 2)
            self.assertIn("Olá assistente", res["latest_prompt"])

    def test_create_handoff_contract(self) -> None:
        contract = create_handoff_contract(
            task_id="task-01",
            risk_level="L2",
            spec_path=".agents/specs/SPEC-001.md",
            tests_status="RED",
            files_touched=["src/app.py"],
        )
        self.assertEqual(contract["task_id"], "task-01")
        self.assertEqual(contract["risk_level"], "L2")
        self.assertEqual(contract["tests"]["status"], "RED")
        self.assertIn("src/app.py", contract["files_touched"])

    def test_flush_session_memory_updates_hot_memory_only_at_close(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            mem = ws / ".agents" / "memory" / "PROJECT_MEMORY.md"
            mem.parent.mkdir(parents=True)
            mem.write_text(
                "# Project Memory\n\n## 1. FATOS\n- Stack: Python\n\n"
                "## 3. PROGRESSO\n- Entrega anterior.\n\n## 4. LIÇÕES\n- `never` quebrar cache.\n",
                encoding="utf-8",
            )
            ok = flush_session_memory("2026-12-03: Fase 1 concluída.", root_dir=ws)
            self.assertTrue(ok)
            updated = mem.read_text(encoding="utf-8")
            self.assertIn("Fase 1 concluída.", updated)
            self.assertLessEqual(mem.stat().st_size, 2000)

    def test_agents_md_protects_prefix_cache(self) -> None:
        agents_txt = (Path(__file__).resolve().parent.parent / "AGENTS.md").read_text(encoding="utf-8")
        self.assertNotIn("antes do `xp gate check`", agents_txt)
        self.assertIn("Prefix Cache", agents_txt)


if __name__ == "__main__":
    unittest.main()
