#!/usr/bin/env python3
"""scripts/budget_doctor.py — Auditoria de orçamento de contexto e boot (xp kit doctor --budget).
Mede regras globais/locais + memória quente, frontmatters de skills ativas, MCPs/plugins
e cobertura de .antigravityignore/.geminiignore. 100% Python stdlib.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from scripts.kit_constants import BASE_CONTEXT_MAX_BYTES, CHARS_PER_TOKEN

REQUIRED_IGNORE_PATTERNS = (
    ".agents/runtime/",
    ".agents/memory/.memory_index.db",
    "*.sqlite",
    "*.db",
    "*.lock",
    "package-lock.json",
)
MAX_RECOMMENDED_SKILLS = 12
ESTIMATED_TOKENS_PER_MCP = 1200


def _file_bytes(path: Path) -> int:
    return path.stat().st_size if path.is_file() else 0


def _est_tokens(num_bytes: int) -> int:
    return (num_bytes + CHARS_PER_TOKEN - 1) // CHARS_PER_TOKEN if num_bytes > 0 else 0


def _read_mcp_servers(path: Path) -> List[str]:
    if not path.is_file():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        servers = data.get("mcpServers", {})
        return sorted(servers.keys()) if isinstance(servers, dict) else []
    except Exception:
        return []


def _frontmatter_bytes(skill_md: Path) -> int:
    txt = skill_md.read_text(encoding="utf-8", errors="ignore")
    m = re.match(r"^---\s*\n(.*?)\n---", txt, re.DOTALL)
    return len(m.group(0).encode("utf-8")) if m else min(len(txt.encode("utf-8")), 256)


def _scan_skills_dir(skills_dir: Path) -> tuple[int, int]:
    if not skills_dir.is_dir():
        return 0, 0
    files = sorted(skills_dir.glob("*/SKILL.md"))
    return len(files), sum(_frontmatter_bytes(sf) for sf in files)


def audit_budget(project_dir: Optional[Path] = None, home_dir: Optional[Path] = None) -> Dict[str, Any]:
    proj = (project_dir or Path.cwd()).resolve()
    home = (home_dir or Path.home()).expanduser().resolve()
    cfg_dir = home / ".gemini" / "config"

    errors: List[str] = []
    warnings: List[str] = []

    # 1. Regras e Memória Quente
    global_agents = cfg_dir / "AGENTS.md"
    local_gemini = proj / "GEMINI.md"
    local_agents = proj / "AGENTS.md"
    proj_memory = proj / ".agents" / "memory" / "PROJECT_MEMORY.md"

    rule_items = [
        {"label": "~/.gemini/config/AGENTS.md", "bytes": _file_bytes(global_agents), "present": global_agents.is_file()},
        {"label": "./GEMINI.md", "bytes": _file_bytes(local_gemini), "present": local_gemini.is_file()},
        {"label": "./AGENTS.md", "bytes": _file_bytes(local_agents), "present": local_agents.is_file()},
        {"label": "./.agents/memory/PROJECT_MEMORY.md", "bytes": _file_bytes(proj_memory), "present": proj_memory.is_file()},
    ]
    for it in rule_items:
        it["tokens"] = _est_tokens(it["bytes"])

    rules_total_bytes = sum(it["bytes"] for it in rule_items)
    rules_total_tokens = _est_tokens(rules_total_bytes)

    if local_gemini.is_file() and local_agents.is_file():
        warnings.append("Duplicação local: ./GEMINI.md e ./AGENTS.md coexistem na raiz.")
    for dup in ("AGENTS.md", "GEMINI.md"):
        if (home / ".gemini" / dup).exists() or (home / ".gemini" / dup).is_symlink():
            warnings.append(f"Duplicação global em ~/.gemini/{dup}.")
    if rules_total_bytes > BASE_CONTEXT_MAX_BYTES:
        errors.append(f"Orçamento de regras+memória excedido: {rules_total_bytes} B > {BASE_CONTEXT_MAX_BYTES} B (teto 8.000 B).")

    # 2. Skills ativas em todos os escopos (global, workspace, ~/.agents/skills e plugins)
    skills_count, skills_fm_bytes = _scan_skills_dir(cfg_dir / "skills")
    skills_fm_tokens = _est_tokens(skills_fm_bytes)
    if skills_count > MAX_RECOMMENDED_SKILLS:
        warnings.append(f"Catálogo global com {skills_count} skills ativas (recomendado <= {MAX_RECOMMENDED_SKILLS}; use `xp skills-profile apply core`).")

    ws_skills_count, ws_skills_bytes = _scan_skills_dir(proj / ".agents" / "skills")
    ws_skills_tokens = _est_tokens(ws_skills_bytes)

    usr_skills_count, usr_skills_bytes = _scan_skills_dir(home / ".agents" / "skills")
    usr_skills_tokens = _est_tokens(usr_skills_bytes)

    # 3. MCPs e Plugins ativos (incluindo skills injetadas por plugins)
    active_mcps = sorted(set(_read_mcp_servers(cfg_dir / "mcp_config.json")) | set(_read_mcp_servers(home / ".gemini" / "mcp_config.json")))
    plugins_dir = cfg_dir / "plugins"
    active_plugins = sorted(p.name for p in plugins_dir.iterdir() if (p.is_dir() or p.is_symlink()) and not p.name.startswith(".")) if plugins_dir.is_dir() else []

    plugin_skills_count = 0
    plugin_skills_bytes = 0
    plugin_skills_breakdown: Dict[str, Dict[str, int]] = {}
    for pname in active_plugins:
        pc, pb = _scan_skills_dir(plugins_dir / pname / "skills")
        if pc > 0:
            plugin_skills_count += pc
            plugin_skills_bytes += pb
            plugin_skills_breakdown[pname] = {"count": pc, "bytes": pb, "tokens": _est_tokens(pb)}
    plugin_skills_tokens = _est_tokens(plugin_skills_bytes)

    total_skills_count = skills_count + ws_skills_count + usr_skills_count + plugin_skills_count
    total_skills_bytes = skills_fm_bytes + ws_skills_bytes + usr_skills_bytes + plugin_skills_bytes
    total_skills_tokens = skills_fm_tokens + ws_skills_tokens + usr_skills_tokens + plugin_skills_tokens

    if plugin_skills_count > 10:
        top_plugs = ", ".join(f"{k} ({v['count']} skills / ~{v['tokens']} tok)" for k, v in sorted(plugin_skills_breakdown.items()))
        warnings.append(f"Plugins injetando {plugin_skills_count} skills no boot (~{plugin_skills_tokens} tokens): {top_plugs}.")
    if ws_skills_count > MAX_RECOMMENDED_SKILLS:
        warnings.append(f"Workspace .agents/skills/ expõe {ws_skills_count} skills (~{ws_skills_tokens} tokens de frontmatter).")

    if "playwright" in active_mcps and "chrome-devtools" in active_mcps:
        warnings.append("Sobreposição MCP: 'playwright' e 'chrome-devtools' ativos simultaneamente.")
    if len(active_mcps) > 3:
        warnings.append(f"{len(active_mcps)} servidores MCP ativos no perfil global (use `xp mcp profile minimal`).")

    # 4. Cobertura de .antigravityignore / .geminiignore
    ignore_coverage: Dict[str, List[str]] = {}
    for ign_name in (".antigravityignore", ".geminiignore"):
        ign_path = proj / ign_name
        if not ign_path.is_file():
            ignore_coverage[ign_name] = list(REQUIRED_IGNORE_PATTERNS)
            warnings.append(f"Arquivo de ignore ausente: {ign_name}")
            continue
        lines = {l.strip() for l in ign_path.read_text(encoding="utf-8", errors="ignore").splitlines() if l.strip()}
        missing = [pat for pat in REQUIRED_IGNORE_PATTERNS if pat not in lines]
        ignore_coverage[ign_name] = missing
        if missing:
            warnings.append(f"Cobertura incompleta em {ign_name}: faltam {', '.join(missing[:4])}")

    mcp_est_tokens = len(active_mcps) * ESTIMATED_TOKENS_PER_MCP
    estimated_boot_tokens = rules_total_tokens + total_skills_tokens + mcp_est_tokens

    return {
        "ok": len(errors) == 0,
        "project_dir": str(proj),
        "rule_items": rule_items,
        "rules_total_bytes": rules_total_bytes,
        "rules_total_tokens": rules_total_tokens,
        "skills_count": skills_count,
        "skills_frontmatter_bytes": skills_fm_bytes,
        "skills_frontmatter_tokens": skills_fm_tokens,
        "workspace_skills_count": ws_skills_count,
        "workspace_skills_bytes": ws_skills_bytes,
        "workspace_skills_tokens": ws_skills_tokens,
        "user_skills_count": usr_skills_count,
        "user_skills_bytes": usr_skills_bytes,
        "user_skills_tokens": usr_skills_tokens,
        "plugin_skills_count": plugin_skills_count,
        "plugin_skills_bytes": plugin_skills_bytes,
        "plugin_skills_tokens": plugin_skills_tokens,
        "plugin_skills_breakdown": plugin_skills_breakdown,
        "total_skills_count": total_skills_count,
        "total_skills_bytes": total_skills_bytes,
        "total_skills_tokens": total_skills_tokens,
        "active_mcps": active_mcps,
        "active_plugins": active_plugins,
        "mcp_estimated_tokens": mcp_est_tokens,
        "ignore_missing": ignore_coverage,
        "estimated_boot_tokens": estimated_boot_tokens,
        "warnings": warnings,
        "errors": errors,
    }


def format_budget_report(rep: Dict[str, Any]) -> str:
    status = "PASS" if rep["ok"] and not rep["warnings"] else ("WARN" if rep["ok"] else "FAIL")
    lines = [
        "=" * 74,
        f" 📊 XP KIT BUDGET DOCTOR — {status} ({Path(rep['project_dir']).name})",
        "=" * 74,
        f"{'Camada / Artefato':<42} | {'Bytes':>8} | {'~Tokens':>8} | Status",
        "-" * 74,
    ]
    for it in rep["rule_items"]:
        st = "OK" if it["present"] else "ausente"
        lines.append(f"{it['label']:<42} | {it['bytes']:>8} | {it['tokens']:>8} | {st}")
    lines.append("-" * 74)
    lines.append(f"{'Subtotal Regras + Memória (teto 8.000 B)':<42} | {rep['rules_total_bytes']:>8} | {rep['rules_total_tokens']:>8} | {'OK' if rep['rules_total_bytes'] <= BASE_CONTEXT_MAX_BYTES else 'FAIL'}")
    lines.append(f"{'Skills globais ativas (' + str(rep['skills_count']) + ') frontmatters':<42} | {rep['skills_frontmatter_bytes']:>8} | {rep['skills_frontmatter_tokens']:>8} | {'OK' if rep['skills_count'] <= MAX_RECOMMENDED_SKILLS else 'WARN'}")
    if rep.get("workspace_skills_count"):
        ws_st = "OK" if rep["workspace_skills_count"] <= MAX_RECOMMENDED_SKILLS else "WARN"
        lines.append(f"{'Skills workspace .agents/skills (' + str(rep['workspace_skills_count']) + ')':<42} | {rep['workspace_skills_bytes']:>8} | {rep['workspace_skills_tokens']:>8} | {ws_st}")
    if rep.get("user_skills_count"):
        lines.append(f"{'Skills usuário ~/.agents/skills (' + str(rep['user_skills_count']) + ')':<42} | {rep['user_skills_bytes']:>8} | {rep['user_skills_tokens']:>8} | INFO")
    if rep.get("plugin_skills_count"):
        pl_st = "WARN" if rep["plugin_skills_count"] > 10 else "INFO"
        lines.append(f"{'Skills de plugins (' + str(rep['plugin_skills_count']) + ')':<42} | {rep['plugin_skills_bytes']:>8} | {rep['plugin_skills_tokens']:>8} | {pl_st}")
        for pname, pinfo in sorted((rep.get("plugin_skills_breakdown") or {}).items()):
            lbl = f"  └─ plugin {pname} ({pinfo['count']})"
            lines.append(f"{lbl[:42]:<42} | {pinfo['bytes']:>8} | {pinfo['tokens']:>8} | INFO")
    mcp_label = f"MCPs ativos ({len(rep['active_mcps'])}) + plugins ({len(rep['active_plugins'])})"
    lines.append(f"{mcp_label:<42} | {'-':>8} | {rep['mcp_estimated_tokens']:>8} | {'OK' if len(rep['active_mcps']) == 0 else 'INFO'}")
    ign_ok = all(len(v) == 0 for v in rep["ignore_missing"].values())
    lines.append(f"{'Cobertura .antigravityignore/.geminiignore':<42} | {'-':>8} | {'0':>8} | {'OK' if ign_ok else 'WARN'}")
    lines.append("=" * 74)
    lines.append(f" Estimativa total de boot (real): ~{rep['estimated_boot_tokens']:,} tokens | Plugins: {', '.join(rep['active_plugins']) or 'nenhum'}")
    for err in rep["errors"]:
        lines.append(f" ❌ {err}")
    for warn in rep["warnings"]:
        lines.append(f" ⚠️  {warn}")
    lines.append("=" * 74)
    return "\n".join(lines)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="XP Kit Budget Doctor (xp kit doctor --budget)")
    parser.add_argument("--dir", "-d", default=None, help="Diretório do projeto a auditar")
    parser.add_argument("--home", default=None, help="Diretório home alternativo")
    parser.add_argument("--json", action="store_true", help="Saída em JSON")
    args = parser.parse_args(argv)

    rep = audit_budget(
        project_dir=Path(args.dir) if args.dir else Path.cwd(),
        home_dir=Path(args.home) if args.home else None,
    )
    if args.json:
        print(json.dumps(rep, indent=2, ensure_ascii=False))
    else:
        print(format_budget_report(rep))
    return 0 if rep["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
