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

    def test_stop_hook_and_capture_candidates_deduplicates_without_mutating_hot_memory(self) -> None:
        import os
        from unittest.mock import patch
        from scripts.memory_capture import capture_session_candidates, handle_stop_hook
        from scripts.xp_contract import add_never, init_contract, record_dead_end

        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            mem = ws / ".agents" / "memory" / "PROJECT_MEMORY.md"
            mem.parent.mkdir(parents=True)
            original_mem = "# Project Memory\n\n## 4. LIÇÕES\n- `never` usar sleep em testes.\n\n## 5. DEAD-ENDS\n"
            mem.write_text(original_mem, encoding="utf-8")
            rt = ws / ".agents" / "runtime"
            with patch.dict(os.environ, {"KIT_RUNTIME_DIR": str(rt)}):
                init_contract(risk="L2", goal="Capturar candidatos", known={"db": "Usar SQLite WAL"})
                record_dead_end("sig_cache", "Prefixo quebrou ao editar memoria no meio do turno")
                add_never("usar sleep em testes")  # já presente em PROJECT_MEMORY.md -> deduplicar
                add_never("validar tamanho do payload no hook")

                res = capture_session_candidates(workspace=ws)
                self.assertGreaterEqual(res["count"], 2)
                cats = {c["category"] for c in res["candidates"]}
                self.assertIn("dead_end", cats)
                self.assertIn("never", cats)
                self.assertIn("decision", cats)
                self.assertFalse(any("usar sleep em testes" in c["text"] for c in res["candidates"]))
                self.assertTrue((rt / "memory_candidates.json").is_file())
                self.assertEqual(mem.read_text(encoding="utf-8"), original_mem)

                stop_out = handle_stop_hook({"transcriptPath": ""}, workspace=ws)
                self.assertIsInstance(stop_out, dict)

    def test_ac_02_stop_hook_reads_workspace_paths_list_and_cwd(self) -> None:
        """AC-02: handle_stop_hook deve aceitar workspacePaths (lista) e cwd do contrato agy."""
        import os
        from unittest.mock import patch
        from scripts.memory_capture import handle_stop_hook
        from scripts.xp_contract import add_never, init_contract

        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            mem = ws / ".agents" / "memory" / "PROJECT_MEMORY.md"
            mem.parent.mkdir(parents=True)
            mem.write_text("# Memory\n- `never` duplicar regra.\n", encoding="utf-8")
            rt = ws / ".agents" / "runtime"
            with patch.dict(os.environ, {"KIT_RUNTIME_DIR": str(rt)}):
                init_contract(risk="L1", goal="Test workspacePaths")
                add_never("duplicar regra")
                add_never("regra nova unica")

                handle_stop_hook({"workspacePaths": [str(ws)], "transcriptPath": ""})
                cand_file = rt / "memory_candidates.json"
                self.assertTrue(cand_file.is_file())
                data = json.loads(cand_file.read_text(encoding="utf-8"))
                texts = [c["text"] for c in data["candidates"]]
                self.assertIn("regra nova unica", texts)
                self.assertNotIn("duplicar regra", texts)

    def test_ac_04_handoff_timestamp_is_current_utc_iso(self) -> None:
        """AC-04: create_handoff_contract deve gerar timestamp UTC ISO atual (não mtime do script)."""
        import datetime

        contract = create_handoff_contract(task_id="task-ts")
        ts = contract["timestamp"]
        parsed = datetime.datetime.fromisoformat(ts.replace("Z", "+00:00"))
        now = datetime.datetime.now(datetime.timezone.utc)
        self.assertLess(abs((now - parsed).total_seconds()), 120)


if __name__ == "__main__":
    unittest.main()
