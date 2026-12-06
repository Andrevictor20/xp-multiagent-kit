#!/usr/bin/env python3
"""scripts/memory_capture.py — Captura determinística de candidatos de memória no Stop/Handoff.
Lê run.json + git diff sem mutar PROJECT_MEMORY.md durante a sessão ativa (protege Prefix Cache).
"""
from __future__ import annotations

import argparse
import datetime
import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from scripts.memory_store import _already_present, _norm_fingerprint, get_repo_remote_id
from scripts.xp_contract import get_runtime_dir, load_contract


def _git_changed_files(workspace: Path) -> List[str]:
    try:
        out = subprocess.check_output(
            ["git", "-C", str(workspace), "diff", "--name-only"],
            stderr=subprocess.DEVNULL, text=True, timeout=2,
        )
        return [line.strip() for line in out.splitlines() if line.strip()][:20]
    except Exception:
        return []


def capture_session_candidates(
    workspace: Optional[Path] = None,
    transcript_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Extrai candidatos (dead_end, never, decision) de run.json com deduplicação contra PROJECT_MEMORY.md."""
    ws = (workspace or Path.cwd()).resolve()
    contract = load_contract() or {}
    proj_mem = ws / ".agents" / "memory" / "PROJECT_MEMORY.md"
    existing_doc = proj_mem.read_text(encoding="utf-8", errors="ignore") if proj_mem.is_file() else ""

    candidates: List[Dict[str, Any]] = []
    seen_fps: Set[str] = set()

    def _add(category: str, text: str) -> None:
        clean = " ".join(str(text).split()).strip()
        if not clean or (existing_doc and _already_present(existing_doc, clean)):
            return
        fp = _norm_fingerprint(clean)
        if fp in seen_fps:
            return
        seen_fps.add(fp)
        candidates.append({"category": category, "text": clean, "fingerprint": fp})

    for item in contract.get("tried", []):
        txt = f"`{item.get('signature', 'failure')}`: {item.get('reason', '')}".strip(": ") if isinstance(item, dict) else str(item)
        _add("dead_end", txt)

    for rule in contract.get("never", []):
        _add("never", str(rule))

    known = contract.get("known") or {}
    if isinstance(known, dict):
        for k, v in known.items():
            _add("decision", f"**{k}:** {v}")

    remote_slug, _ = get_repo_remote_id(ws)
    out_path = get_runtime_dir() / "memory_candidates.json"
    payload = {
        "updated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "repo_remote": remote_slug,
        "changed_files": _git_changed_files(ws),
        "transcript_path": transcript_path or "",
        "count": len(candidates),
        "candidates": candidates,
    }
    out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return {"count": len(candidates), "candidates": candidates, "file": str(out_path)}


def handle_stop_hook(payload: Dict[str, Any], workspace: Optional[Path] = None) -> Dict[str, Any]:
    """Handler seguro para o evento Stop do Antigravity CLI (nunca interrompe encerramento)."""
    try:
        tpath = str(payload.get("transcriptPath") or "")
        raw_ws = payload.get("workspacePath")
        if not raw_ws:
            ws_list = payload.get("workspacePaths")
            if isinstance(ws_list, list) and ws_list:
                raw_ws = ws_list[0]
            elif payload.get("cwd"):
                raw_ws = payload.get("cwd")
        ws = Path(raw_ws).resolve() if raw_ws else workspace
        capture_session_candidates(workspace=ws, transcript_path=tpath)
    except Exception:
        pass
    return {}


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Captura candidatos de memória no Stop/Handoff")
    parser.add_argument("--stop-hook", action="store_true", help="Executa em modo hook Stop (stdin/stdout JSON)")
    parser.add_argument("--workspace", default=".", help="Raiz do repositório")
    args = parser.parse_args(argv)

    if args.stop_hook:
        raw = sys.stdin.read() if not sys.stdin.isatty() else ""
        payload = json.loads(raw) if raw.strip() else {}
        sys.stdout.write(json.dumps(handle_stop_hook(payload, Path(args.workspace)), ensure_ascii=False) + "\n")
        sys.stdout.flush()
        return 0

    res = capture_session_candidates(workspace=Path(args.workspace))
    print(f"📝 Candidatos de memória capturados: {res['count']} ({res['file']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
