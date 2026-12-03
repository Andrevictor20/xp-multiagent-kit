#!/usr/bin/env python3
"""scripts/mcp_profiles.py — Gerenciador sob demanda de MCPs e plugins (xp mcp).
Preserva catálogo completo em ~/.gemini/config/mcp_catalog.json e mantém o perfil
diário `minimal` com 0 MCPs ativos para reduzir custo de tokens no boot.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

MCP_PROFILES: Dict[str, List[str]] = {
    "minimal": [],
    "web": ["playwright"],
    "chrome": ["chrome-devtools"],
    "mobile": ["mobile-mcp", "image-compare", "expo"],
    "all": [],
}

PROFILE_DESCRIPTIONS: Dict[str, str] = {
    "minimal": "0 MCPs ativos (padrão diário de baixo consumo; apenas plugin rtk)",
    "web": "Playwright MCP para testes e automação web",
    "chrome": "Chrome DevTools MCP para depuração/perfilamento",
    "mobile": "mobile-mcp + image-compare + expo para Android/Expo",
    "all": "Todos os servidores MCP salvos no catálogo",
}

RELOAD_NOTICE = "ℹ️  Alteração entra em vigor na próxima sessão do `agy` (ou após Refresh de MCPs na IDE)."
_IGNORED_DIRS = {".git", "node_modules", ".venv", "venv", "dist", "build", "__pycache__", ".next"}


def _paths(home_dir: Optional[Path] = None) -> Dict[str, Path]:
    home = Path(home_dir).expanduser().resolve() if home_dir else Path.home()
    cfg = home / ".gemini" / "config"
    return {
        "catalog": cfg / "mcp_catalog.json",
        "primary": cfg / "mcp_config.json",
        "plugins": cfg / "plugins",
        "plugins_disabled": cfg / "plugins_disabled",
    }


def _read_json(path: Path, default: Dict[str, Any]) -> Dict[str, Any]:
    if not path.is_file():
        return json.loads(json.dumps(default))
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else json.loads(json.dumps(default))
    except Exception:
        return json.loads(json.dumps(default))


def _write_json(path: Path, data: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _active_servers(p: Dict[str, Path]) -> Dict[str, Any]:
    raw = _read_json(p["primary"], {"mcpServers": {}}).get("mcpServers", {})
    return raw if isinstance(raw, dict) else {}


def _detect_profile(active_names: Set[str], all_names: Set[str]) -> str:
    if not active_names:
        return "minimal"
    for pname in ("web", "chrome", "mobile"):
        desired = set(MCP_PROFILES[pname]) & all_names
        if desired and active_names == desired:
            return pname
    return "all" if (all_names and active_names == all_names) else "custom"


def sync_catalog(home_dir: Optional[Path] = None) -> Dict[str, Any]:
    """Sincroniza de forma não-destrutiva todos os MCPs ativos para mcp_catalog.json."""
    p = _paths(home_dir)
    catalog = _read_json(p["catalog"], {"active_profile": None, "servers": {}})
    servers = catalog.setdefault("servers", {})
    active = _active_servers(p)
    for name, cfg in active.items():
        if isinstance(cfg, dict):
            servers[name] = cfg
    catalog["active_profile"] = _detect_profile(set(active.keys()), set(servers.keys()))
    _write_json(p["catalog"], catalog)
    return catalog


def _write_active(p: Dict[str, Path], catalog: Dict[str, Any], desired: Set[str]) -> List[str]:
    cfg_servers = {n: c for n, c in sorted(catalog.get("servers", {}).items()) if n in desired}
    _write_json(p["primary"], {"mcpServers": cfg_servers})
    return sorted(cfg_servers.keys())


def apply_profile(profile_name: str, home_dir: Optional[Path] = None) -> Dict[str, Any]:
    name = profile_name.strip().lower()
    if name not in MCP_PROFILES:
        raise ValueError(f"Perfil MCP inválido: {profile_name!r}. Opções: {list(MCP_PROFILES.keys())}")
    p = _paths(home_dir)
    catalog = sync_catalog(home_dir)
    all_names = set(catalog.get("servers", {}).keys())
    desired = all_names if name == "all" else (set(MCP_PROFILES[name]) & all_names)
    active = _write_active(p, catalog, desired)
    catalog["active_profile"] = name
    _write_json(p["catalog"], catalog)
    return {"ok": True, "profile": name, "active_mcps": active, "inactive_mcps": sorted(all_names - set(active)), "reload_notice": RELOAD_NOTICE}


def _toggle_plugin(name: str, enable: bool, p: Dict[str, Path]) -> Optional[Dict[str, Any]]:
    src_dir, dst_dir = (p["plugins_disabled"], p["plugins"]) if enable else (p["plugins"], p["plugins_disabled"])
    src, dst = src_dir / name, dst_dir / name
    if dst.exists() or dst.is_symlink():
        return {"ok": True, "kind": "plugin", "name": name, "enabled": enable, "reload_notice": RELOAD_NOTICE}
    if src.exists() or src.is_symlink():
        dst_dir.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src), str(dst))
        return {"ok": True, "kind": "plugin", "name": name, "enabled": enable, "reload_notice": RELOAD_NOTICE}
    return None


def _toggle_item(name: str, enable: bool, home_dir: Optional[Path] = None) -> Dict[str, Any]:
    p = _paths(home_dir)
    catalog = sync_catalog(home_dir)
    servers = catalog.get("servers", {})
    if name not in servers:
        plug = _toggle_plugin(name, enable, p)
        return plug if plug is not None else {"ok": False, "error": f"MCP ou plugin '{name}' não encontrado no catálogo."}
    current = set(_active_servers(p).keys())
    desired = (current | {name}) if enable else (current - {name})
    active = _write_active(p, catalog, desired)
    catalog["active_profile"] = _detect_profile(set(active), set(servers.keys()))
    _write_json(p["catalog"], catalog)
    return {"ok": True, "kind": "mcp", "name": name, "enabled": enable, "active_mcps": active, "reload_notice": RELOAD_NOTICE}


def enable_item(name: str, home_dir: Optional[Path] = None) -> Dict[str, Any]:
    return _toggle_item(name, True, home_dir=home_dir)


def disable_item(name: str, home_dir: Optional[Path] = None) -> Dict[str, Any]:
    return _toggle_item(name, False, home_dir=home_dir)


def _list_dirs(path: Path) -> List[str]:
    return sorted(d.name for d in path.iterdir() if (d.is_dir() or d.is_symlink()) and not d.name.startswith(".")) if path.is_dir() else []


def get_status(home_dir: Optional[Path] = None) -> Dict[str, Any]:
    p = _paths(home_dir)
    catalog = sync_catalog(home_dir)
    active = sorted(_active_servers(p).keys())
    all_names = set(catalog.get("servers", {}).keys())
    return {
        "profile": _detect_profile(set(active), all_names),
        "active_mcps": active,
        "inactive_mcps": sorted(all_names - set(active)),
        "active_plugins": _list_dirs(p["plugins"]),
        "disabled_plugins": _list_dirs(p["plugins_disabled"]),
        "catalog_path": str(p["catalog"]),
    }


def auto_detect_profile(project_dir: Path) -> str:
    root = Path(project_dir).resolve()
    candidates = [root] + ([c for c in root.iterdir() if c.is_dir() and c.name not in _IGNORED_DIRS and not c.name.startswith(".")] if root.is_dir() else [])
    has_web = False
    for d in candidates:
        if (d / "eas.json").is_file():
            return "mobile"
        app_json = d / "app.json"
        if app_json.is_file() and '"expo"' in app_json.read_text(encoding="utf-8", errors="ignore"):
            return "mobile"
        pkg = d / "package.json"
        if pkg.is_file():
            txt = pkg.read_text(encoding="utf-8", errors="ignore").lower()
            if '"expo"' in txt or '"react-native"' in txt:
                return "mobile"
            if "@playwright/test" in txt or '"playwright"' in txt:
                has_web = True
        if any(d.glob("playwright.config.*")):
            has_web = True
    return "web" if has_web else "minimal"


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="XP Kit — Gerenciador sob demanda de MCPs e plugins (xp mcp)")
    parser.add_argument("--home", default=None, help="Diretório home alternativo (testes/isolamento)")
    sub = parser.add_subparsers(dest="action")
    sub.add_parser("status", help="Mostra perfil atual, MCPs e plugins ativos/inativos")
    sub.add_parser("list", help="Lista perfis e servidores disponíveis no catálogo")
    sub.add_parser("profile", help="Aplica perfil pronto").add_argument("name", choices=list(MCP_PROFILES.keys()))
    sub.add_parser("enable", help="Ativa MCP ou plugin").add_argument("name")
    sub.add_parser("disable", help="Desativa MCP ou plugin").add_argument("name")
    p_auto = sub.add_parser("auto", help="Detecta perfil MCP adequado para o projeto")
    p_auto.add_argument("--dir", default=".")
    p_auto.add_argument("--apply", action="store_true")

    args = parser.parse_args(argv)
    home = Path(args.home) if args.home else None
    if args.action == "status":
        st = get_status(home_dir=home)
        print(f"Perfil MCP: {st['profile']}\n  • MCPs ativos   ({len(st['active_mcps'])}): {', '.join(st['active_mcps']) or 'nenhum'}")
        print(f"  • MCPs inativos ({len(st['inactive_mcps'])}): {', '.join(st['inactive_mcps']) or 'nenhum'}")
        print(f"  • Plugins ativos: {', '.join(st['active_plugins']) or 'nenhum'}")
        return 0
    if args.action == "list":
        catalog = sync_catalog(home_dir=home)
        for pname, desc in PROFILE_DESCRIPTIONS.items():
            members = ", ".join(MCP_PROFILES[pname]) if pname != "all" else "todos do catálogo"
            print(f"  • {pname:<8} — {desc} [{members or '0 MCPs'}]")
        print("Servidores no catálogo:", ", ".join(sorted(catalog.get("servers", {}).keys())) or "nenhum")
        return 0
    if args.action == "profile":
        res = apply_profile(args.name, home_dir=home)
        print(f"✅ Perfil MCP '{res['profile']}' aplicado ({len(res['active_mcps'])} ativo(s): {', '.join(res['active_mcps']) or 'nenhum'}).\n{res['reload_notice']}")
        return 0
    if args.action in ("enable", "disable"):
        res = enable_item(args.name, home_dir=home) if args.action == "enable" else disable_item(args.name, home_dir=home)
        if not res["ok"]:
            print(f"❌ {res['error']}", file=sys.stderr)
            return 1
        verb = "ativado" if args.action == "enable" else "desativado"
        print(f"✅ {res['kind'].upper()} '{args.name}' {verb}.\n{res['reload_notice']}")
        return 0
    if args.action == "auto":
        suggested = auto_detect_profile(Path(args.dir))
        print(f"Perfil MCP sugerido para {Path(args.dir).resolve().name}: {suggested}")
        if args.apply:
            res = apply_profile(suggested, home_dir=home)
            print(f"✅ Perfil '{res['profile']}' aplicado ({len(res['active_mcps'])} MCP(s)).\n{res['reload_notice']}")
        return 0
    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
