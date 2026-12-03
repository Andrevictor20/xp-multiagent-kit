#!/usr/bin/env python3
"""benchmark/boot_cost.py — Medição de Boot Cost (Turno 1) do XP Multi-Agent Kit v4.1.
Combina medição estática determinística (via budget_doctor) com medição opcional `--live`
em sessão limpa do `agy` ("responda somente OK"). 100% Python stdlib.
"""
from __future__ import annotations

import argparse
import datetime
import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from scripts.budget_doctor import audit_budget

BOOT_TOKEN_TARGET = 5000


def measure_static_boot_cost(
    project_dir: Optional[Path] = None,
    home_dir: Optional[Path] = None,
    target_tokens: int = BOOT_TOKEN_TARGET,
) -> Dict[str, Any]:
    rep = audit_budget(project_dir=project_dir or ROOT_DIR, home_dir=home_dir)
    return {
        "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "project_dir": rep["project_dir"],
        "rules_bytes": rep["rules_total_bytes"],
        "rules_tokens": rep["rules_total_tokens"],
        "skills_count": rep["skills_count"],
        "skills_tokens": rep["skills_frontmatter_tokens"],
        "active_mcps": len(rep["active_mcps"]),
        "active_mcp_names": rep["active_mcps"],
        "active_plugins": rep["active_plugins"],
        "estimated_boot_tokens": rep["estimated_boot_tokens"],
        "target_tokens": target_tokens,
        "within_target": rep["ok"] and rep["estimated_boot_tokens"] < target_tokens,
        "warnings": rep["warnings"],
        "errors": rep["errors"],
    }


def _parse_tokens_from_output(output: str) -> Optional[int]:
    try:
        data = json.loads(output)
        if isinstance(data, dict):
            usage = data.get("usage") or data.get("stats") or {}
            for key in ("input_tokens", "prompt_tokens", "inputTokens", "total_tokens"):
                if isinstance(usage.get(key), int):
                    return int(usage[key])
    except Exception:
        pass
    m = re.search(r"(?:input[_\s-]?tokens|prompt[_\s-]?tokens)\D+(\d+)", output, re.I)
    return int(m.group(1)) if m else None


def measure_live_boot_cost(
    project_dir: Optional[Path] = None,
    prompt: str = "responda somente OK",
    timeout_s: int = 45,
) -> Dict[str, Any]:
    binary = shutil.which("agy-native") or shutil.which("agy")
    if not binary:
        return {"ok": False, "skipped": True, "reason": "Binário agy-native/agy não encontrado no PATH"}

    t0 = time.monotonic()
    cmd = [binary, "--print", "--output-format", "json", prompt]
    try:
        proc = subprocess.run(cmd, cwd=str(project_dir or ROOT_DIR), capture_output=True, text=True, timeout=timeout_s)
        elapsed = round(time.monotonic() - t0, 2)
        combined = (proc.stdout or "") + "\n" + (proc.stderr or "")
        tokens = _parse_tokens_from_output(proc.stdout or combined)
        return {
            "ok": proc.returncode == 0,
            "binary": binary,
            "exit_code": proc.returncode,
            "elapsed_s": elapsed,
            "input_tokens": tokens,
            "raw_preview": combined.strip()[:240],
        }
    except subprocess.TimeoutExpired:
        return {"ok": False, "binary": binary, "reason": f"Timeout após {timeout_s}s"}
    except Exception as exc:
        return {"ok": False, "binary": binary, "reason": str(exc)}


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Benchmark de Boot Cost (Turno 1) — XP Kit v4.1")
    parser.add_argument("--dir", default=str(ROOT_DIR), help="Diretório do projeto")
    parser.add_argument("--live", action="store_true", help="Executa também medição live via agy --print")
    parser.add_argument("--save", action="store_true", help="Salva resultado em benchmark/results/boot_cost_latest.json")
    parser.add_argument("--json", action="store_true", help="Imprime saída JSON")
    args = parser.parse_args(argv)

    result: Dict[str, Any] = {"static": measure_static_boot_cost(Path(args.dir))}
    if args.live:
        result["live"] = measure_live_boot_cost(Path(args.dir))

    if args.save:
        out = ROOT_DIR / "benchmark" / "results" / "boot_cost_latest.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        st = result["static"]
        print(f"🚀 Boot Cost (Estático): ~{st['estimated_boot_tokens']:,} tokens (meta < {st['target_tokens']:,})")
        print(f"   • Regras + Memória : {st['rules_bytes']} B (~{st['rules_tokens']} tokens)")
        print(f"   • Skills globais   : {st['skills_count']} (~{st['skills_tokens']} tokens frontmatter)")
        print(f"   • MCPs / Plugins   : {st['active_mcps']} MCPs | plugins={', '.join(st['active_plugins']) or 'nenhum'}")
        print(f"   • Meta atingida    : {'✅ SIM' if st['within_target'] else '❌ NÃO'}")
        if "live" in result:
            lv = result["live"]
            print(f"📡 Boot Cost (Live): ok={lv.get('ok')} | tokens={lv.get('input_tokens')} | {lv.get('elapsed_s', '?')}s")
    return 0 if result["static"]["within_target"] else 1


if __name__ == "__main__":
    sys.exit(main())
