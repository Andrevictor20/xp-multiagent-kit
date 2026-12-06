#!/usr/bin/env python3
"""scripts/memory_store.py — Memória Multi-Repositório (user:/repo:/session:) + Second Brain Obsidian.
Auto-detecta ~/Documentos/dev/Projetos-dev/, suporta notas com [[wikilinks]], `locked: true`,
extração FTS5 recursiva e auditoria determinística `xp memory hygiene` (0 tokens).
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from scripts.memory_archiver import archive_memory
from scripts.xp_contract import load_contract

VAULT_FOLDERS = ("profile", "patterns", "gotchas", "decisions", "projects")
VAULT_SKIP_DIRS = {".obsidian", ".git", "archive", ".trash"}

USER_MEMORY_TEMPLATE = """# User Memory — XP Multi-Agent Kit (Cross-Repo)

## 1. PREFERÊNCIAS & PADRÕES GLOBAIS
- Respostas ao usuário em Português (PT-BR).

## 2. DECISÕES UNIVERSAIS

## 4. LIÇÕES & REGRAS 'NEVER'
"""

GLOBAL_DEAD_ENDS_TEMPLATE = """# Global Dead-Ends — XP Multi-Agent Kit (Cross-Repo)

## 5. TENTATIVAS QUE FALHARAM (DEAD-ENDS)
"""

CATEGORY_SECTION_PATTERNS: Dict[str, List[str]] = {
    "dead_end": [r"^##\s+\d+\.\s+[^\n]*(?:DEAD-END|FALHARAM)[^\n]*$", r"^##\s+5\.[^\n]*$"],
    "never": [r"^##\s+\d+\.\s+[^\n]*(?:NEVER|LIÇÕES|PROCEDURAL)[^\n]*$", r"^##\s+4\.[^\n]*$"],
    "lesson": [r"^##\s+\d+\.\s+[^\n]*(?:LIÇÕES|NEVER|PROCEDURAL)[^\n]*$", r"^##\s+4\.[^\n]*$"],
    "decision": [r"^##\s+\d+\.\s+[^\n]*(?:DECIS|ARCHITECTURAL)[^\n]*$", r"^##\s+2\.[^\n]*$"],
}


def get_user_memory_dir(override: Optional[Path] = None) -> Path:
    if override is not None:
        return Path(override).expanduser().resolve()
    env_dir = os.environ.get("XP_USER_MEMORY_DIR")
    if env_dir:
        return Path(env_dir).expanduser().resolve()
    default_vault = Path.home() / "Documentos" / "dev" / "Projetos-dev"
    if default_vault.is_dir():
        return default_vault.resolve()
    return (Path.home() / ".xp-kit" / "memory").resolve()


def normalize_git_remote(url: str) -> str:
    """Normaliza URL SSH/HTTPS de git remote para formato canônico host/owner/repo."""
    raw = (url or "").strip()
    if not raw:
        return ""
    scp = re.match(r"^(?:[^@]+@)?([^:/]+):(.+)$", raw)
    if scp and "://" not in raw:
        cleaned = f"{scp.group(1)}/{scp.group(2)}"
    else:
        cleaned = re.sub(r"^[a-z]+://(?:[^@/]+@)?", "", raw, flags=re.IGNORECASE)
    cleaned = cleaned.rstrip("/").removesuffix(".git").lower()
    return cleaned


def get_repo_remote_id(workspace: Optional[Path] = None) -> Tuple[str, str]:
    """Retorna (remote_canonico, sha256_12) do git remote origin ou ('', '')."""
    ws = str((workspace or Path.cwd()).resolve())
    try:
        out = subprocess.check_output(
            ["git", "-C", ws, "remote", "get-url", "origin"],
            stderr=subprocess.DEVNULL, text=True, timeout=2,
        ).strip()
    except Exception:
        return "", ""
    norm = normalize_git_remote(out)
    return (norm, hashlib.sha256(norm.encode("utf-8")).hexdigest()[:12]) if norm else ("", "")


def parse_frontmatter(text: str) -> Tuple[Dict[str, Any], str]:
    """Extrai frontmatter YAML simples (stdlib) e retorna (metadata, corpo)."""
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n?", text, re.DOTALL)
    if not m:
        return {}, text
    meta: Dict[str, Any] = {}
    cur_list_key: Optional[str] = None
    for raw in m.group(1).splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if cur_list_key and line.startswith("- "):
            meta.setdefault(cur_list_key, []).append(line[2:].strip().strip("'\""))
            continue
        if ":" in line:
            k, v = line.split(":", 1)
            key, val = k.strip(), v.strip()
            cur_list_key = None
            if not val:
                meta[key] = []
                cur_list_key = key
            elif val.startswith("[") and val.endswith("]"):
                meta[key] = [x.strip().strip("'\"") for x in val[1:-1].split(",") if x.strip()]
            elif val.lower() in ("true", "false"):
                meta[key] = val.lower() == "true"
            else:
                meta[key] = val.strip("'\"")
    return meta, text[m.end():]


def is_note_locked(note_path: Path) -> bool:
    if not note_path.is_file():
        return False
    meta, _ = parse_frontmatter(note_path.read_text(encoding="utf-8", errors="ignore"))
    return bool(meta.get("locked") is True)


def discover_vault_markdown_files(user_dir: Path) -> List[Path]:
    """Descobre recursivamente arquivos .md no Second Brain ignorando .obsidian/.git/archive."""
    if not user_dir.is_dir():
        return []
    found: List[Path] = []
    for root, dirs, files in os.walk(user_dir):
        dirs[:] = sorted(d for d in dirs if d not in VAULT_SKIP_DIRS and not d.startswith("."))
        for fname in sorted(files):
            if fname.endswith(".md"):
                found.append(Path(root) / fname)
    return found


def extract_vault_note_entries(file_path: Path, rel_path: str) -> List[Dict[str, Any]]:
    """Extrai entradas FTS5 de notas estruturadas do Second Brain (frontmatter + observações + corpo)."""
    if not file_path.is_file():
        return []
    raw = file_path.read_text(encoding="utf-8", errors="ignore")
    meta, body = parse_frontmatter(raw)
    folder = Path(rel_path).parts[0] if Path(rel_path).parts else ""
    folder_cat = {
        "gotchas": "dead_end",
        "decisions": "decision",
        "patterns": "lesson",
        "profile": "decision",
        "projects": "info",
    }.get(folder, "lesson")

    title = str(meta.get("title") or file_path.stem)
    tags = meta.get("tags") or []
    tags_str = " ".join(str(t) for t in tags) if isinstance(tags, list) else str(tags)
    repo_path = str(meta.get("repo_path") or "")
    repo_remote = str(meta.get("repo_remote") or "")
    entries: List[Dict[str, Any]] = []

    obs_map = {"pattern": "lesson", "gotcha": "dead_end", "decision": "decision", "preference": "decision"}
    for idx, line in enumerate(raw.splitlines(), 1):
        s = line.strip()
        om = re.search(r"\[(pattern|gotcha|decision|preference)\]\s*(.+)", s, re.IGNORECASE)
        if om:
            kind = om.group(1).lower()
            entries.append({
                "category": obs_map[kind],
                "identifier": f"{file_path.stem}-{kind}-L{idx}",
                "title": title,
                "content": f"[Nota: {rel_path} | {tags_str}] {om.group(2).strip()}",
                "source_file": rel_path,
                "line_number": idx,
            })

    compact_body = " ".join(l.strip() for l in body.splitlines() if l.strip())
    header_meta = f"tags={tags_str}" + (f" repo={repo_path}" if repo_path else "") + (f" remote={repo_remote}" if repo_remote else "")
    entries.insert(0, {
        "category": folder_cat,
        "identifier": file_path.stem,
        "title": title,
        "content": f"[Nota: {rel_path} | {header_meta}] {compact_body[:900]}",
        "source_file": rel_path,
        "line_number": 1,
    })
    return entries


def promote_vault_note(
    slug: str,
    folder: str = "patterns",
    title: str = "",
    body: str = "",
    tags: Optional[List[str]] = None,
    wikilinks: Optional[List[str]] = None,
    repo_path: str = "",
    repo_remote: str = "",
    user_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Cria ou atualiza nota estruturada no cofre respeitando `locked: true`."""
    if folder not in VAULT_FOLDERS:
        raise ValueError(f"Pasta inválida: {folder!r}. Use uma de {VAULT_FOLDERS}.")
    base = get_user_memory_dir(user_dir)
    target = base / folder / f"{slug.strip().replace('.md', '')}.md"
    if is_note_locked(target):
        return {"written": False, "locked": True, "file": str(target), "reason": "Nota protegida com locked: true"}

    if repo_path and not repo_remote:
        repo_remote, _ = get_repo_remote_id(Path(repo_path))

    target.parent.mkdir(parents=True, exist_ok=True)
    today = datetime.date.today().isoformat()
    note_type = folder[:-1] if folder.endswith("s") else folder
    fm_lines = [
        "---",
        f"title: {title or slug}",
        f"type: {note_type}",
        f"tags: [{', '.join(tags or [note_type])}]",
        f"last_verified: {today}",
    ]
    if repo_path:
        fm_lines.append(f"repo_path: {repo_path}")
    if repo_remote:
        fm_lines.append(f"repo_remote: {repo_remote}")
    fm_lines.append("---")

    sections = ["\n".join(fm_lines), f"# {title or slug}", "", body.strip()]
    links = [f"[[{lk.strip('[] ')}]]" for lk in (wikilinks or []) if lk.strip()]
    missing_links = [lk for lk in links if lk not in body]
    if missing_links:
        sections.extend(["", "## Referências", "- " + " · ".join(missing_links)])

    target.write_text("\n".join(sections).rstrip() + "\n", encoding="utf-8")
    return {"written": True, "locked": False, "file": str(target)}


def audit_vault_hygiene(
    user_dir: Optional[Path] = None,
    stale_days: int = 180,
    workspace: Optional[Path] = None,
) -> Dict[str, Any]:
    """Auditoria 100% determinística do Second Brain (0 tokens): repo_path, repo_remote, wikilinks, stale e órfãos."""
    base = get_user_memory_dir(user_dir)
    active_remote, _ = get_repo_remote_id(workspace) if workspace else ("", "")
    files = discover_vault_markdown_files(base)
    stems: Set[str] = set()
    rel_map: Dict[Path, str] = {}
    for f in files:
        rel = str(f.relative_to(base)).replace("\\", "/")
        rel_map[f] = rel
        stems.add(f.stem.lower())
        stems.add(rel[:-3].lower())

    missing_repos: List[str] = []
    broken_links: List[str] = []
    stale_notes: List[str] = []
    outgoing: Dict[str, Set[str]] = {}
    incoming: Dict[str, Set[str]] = {f.stem.lower(): set() for f in files}
    cutoff = datetime.date.today() - datetime.timedelta(days=stale_days)

    for f in files:
        rel = rel_map[f]
        raw = f.read_text(encoding="utf-8", errors="ignore")
        meta, _ = parse_frontmatter(raw)
        rp = str(meta.get("repo_path") or "").strip()
        rr = normalize_git_remote(str(meta.get("repo_remote") or ""))
        if rp and not Path(rp).expanduser().exists():
            if not (rr and active_remote and rr == active_remote):
                missing_repos.append(rel)

        lv = str(meta.get("last_verified") or "").strip()
        if not lv:
            stale_notes.append(rel)
        else:
            try:
                if datetime.date.fromisoformat(lv[:10]) < cutoff:
                    stale_notes.append(rel)
            except ValueError:
                stale_notes.append(rel)

        out_valid: Set[str] = set()
        scan_text = re.sub(r"```.*?```|`[^`\n]+`", "", raw, flags=re.DOTALL)
        for m in re.finditer(r"\[\[([^\]]+)\]\]", scan_text):
            target = m.group(1).split("|", 1)[0].split("#", 1)[0].strip()
            if not target:
                continue
            t_low = target.lower()
            if t_low not in stems:
                broken_links.append(f"{rel} -> [[{target}]]")
            else:
                out_valid.add(t_low)
                t_stem = Path(t_low).name
                if t_stem in incoming and t_stem != f.stem.lower():
                    incoming[t_stem].add(rel)
        outgoing[rel] = out_valid

    orphans = [
        rel_map[f]
        for f in files
        if Path(rel_map[f]).parts[0] in VAULT_FOLDERS
        and not outgoing.get(rel_map[f])
        and not incoming.get(f.stem.lower())
    ]
    return {
        "vault": str(base),
        "total_notes": len(files),
        "missing_repo_paths": sorted(missing_repos),
        "broken_wikilinks": sorted(broken_links),
        "stale_notes": sorted(stale_notes),
        "orphans": sorted(orphans),
        "healthy": not (missing_repos or broken_links or orphans),
    }


def ensure_user_memory(user_dir: Optional[Path] = None) -> Path:
    base = get_user_memory_dir(user_dir)
    base.mkdir(parents=True, exist_ok=True)
    user_mem = base / "USER_MEMORY.md"
    if not user_mem.is_file():
        user_mem.write_text(USER_MEMORY_TEMPLATE, encoding="utf-8")
    dead_ends = base / "GLOBAL_DEAD_ENDS.md"
    if not dead_ends.is_file():
        dead_ends.write_text(GLOBAL_DEAD_ENDS_TEMPLATE, encoding="utf-8")
    return base


def _norm_fingerprint(text: str) -> str:
    cleaned = re.sub(r"\s+", " ", re.sub(r"[`*_#\[\]-]+", " ", text.lower())).strip()
    return hashlib.sha256(cleaned.encode("utf-8")).hexdigest()[:16]


def _already_present(doc: str, text: str) -> bool:
    target_fp = _norm_fingerprint(text)
    if text.strip().lower() in doc.lower():
        return True
    for line in doc.splitlines():
        s = line.strip()
        if s.startswith(("- ", "* ")):
            candidate = re.sub(r"^[-*]\s+(?:`never`\s+)?(?:\[\d{4}-\d{2}-\d{2}\]\s+)?", "", s)
            if _norm_fingerprint(candidate) == target_fp:
                return True
    return False


def _format_entry(text: str, category: str) -> str:
    clean = " ".join(text.strip().split())
    if category == "never":
        return f"- {clean}" if clean.lower().startswith(("`never`", "never ")) else f"- `never` {clean}"
    if category == "dead_end":
        return f"- [{datetime.date.today().isoformat()}] {clean}"
    return f"- {clean}"


def _insert_into_section(doc: str, entry_line: str, category: str) -> str:
    for pat in CATEGORY_SECTION_PATTERNS.get(category, CATEGORY_SECTION_PATTERNS["lesson"]):
        match = re.search(pat, doc, re.IGNORECASE | re.MULTILINE)
        if match:
            after = doc[match.end():]
            placeholder = re.search(r"^\s*-\s*Nenhum dead-end registrado[^\n]*\n?", after, re.IGNORECASE | re.MULTILINE)
            if category == "dead_end" and placeholder and placeholder.start() < 120:
                after = after[: placeholder.start()] + after[placeholder.end():]
            return doc[: match.end()] + "\n" + entry_line + after
    return f"{doc}{'' if doc.endswith(chr(10)) else chr(10)}\n{entry_line}\n"


def promote_memory(
    text: str,
    scope: str = "repo",
    category: str = "lesson",
    workspace: Optional[Path] = None,
    user_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    if scope not in ("repo", "user"):
        raise ValueError(f"Escopo inválido: {scope!r}. Use 'repo' ou 'user'.")
    if category not in ("lesson", "decision", "never", "dead_end"):
        raise ValueError(f"Categoria inválida: {category!r}.")

    if scope == "user":
        u_dir = ensure_user_memory(user_dir)
        target_file = (u_dir / "GLOBAL_DEAD_ENDS.md") if category == "dead_end" else (u_dir / "USER_MEMORY.md")
    else:
        ws = (workspace or Path.cwd()).resolve()
        target_file = ws / ".agents" / "memory" / "PROJECT_MEMORY.md"
        if not target_file.is_file():
            target_file.parent.mkdir(parents=True, exist_ok=True)
            target_file.write_text(
                "# Project Memory\n\n## 2. DECISÕES\n\n## 3. PROGRESSO\n\n"
                "## 4. LIÇÕES & REGRAS 'NEVER'\n\n## 5. TENTATIVAS QUE FALHARAM (DEAD-ENDS)\n",
                encoding="utf-8",
            )

    if is_note_locked(target_file):
        return {"added": False, "locked": True, "duplicate": False, "scope": scope, "category": category, "file": str(target_file)}

    content = target_file.read_text(encoding="utf-8")
    if _already_present(content, text):
        return {"added": False, "duplicate": True, "scope": scope, "category": category, "file": str(target_file)}

    entry = _format_entry(text, category)
    target_file.write_text(_insert_into_section(content, entry, category), encoding="utf-8")
    return {"added": True, "duplicate": False, "scope": scope, "category": category, "file": str(target_file), "entry": entry}


def consolidate_session_memory(
    workspace: Optional[Path] = None,
    user_dir: Optional[Path] = None,
    promote_global: bool = False,
) -> Dict[str, Any]:
    ws = (workspace or Path.cwd()).resolve()
    contract = load_contract()
    scope = "user" if promote_global else "repo"
    dead_ends_added = never_added = 0

    for item in contract.get("tried", []):
        text = f"`{item.get('signature', 'failure')}`: {item.get('reason', '')}".strip(": ") if isinstance(item, dict) else str(item)
        if text and promote_memory(text, scope=scope, category="dead_end", workspace=ws, user_dir=user_dir)["added"]:
            dead_ends_added += 1

    for rule in contract.get("never", []):
        if str(rule).strip() and promote_memory(str(rule), scope=scope, category="never", workspace=ws, user_dir=user_dir)["added"]:
            never_added += 1

    proj_mem = ws / ".agents" / "memory" / "PROJECT_MEMORY.md"
    if scope == "repo" and proj_mem.is_file():
        archive_memory(proj_mem, max_entries=5, max_bytes=2000)

    return {"scope": scope, "dead_ends_added": dead_ends_added, "never_added": never_added}


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="XP Multi-Repo Scoped Memory & Second Brain Store")
    sub = parser.add_subparsers(dest="action")

    p_prom = sub.add_parser("promote", help="Promove lição ou nota estruturada para repo: ou Second Brain")
    p_prom.add_argument("text", help="Texto/corpo da lição ou nota")
    p_prom.add_argument("--scope", choices=["repo", "user"], default="repo")
    p_prom.add_argument("--category", choices=["lesson", "decision", "never", "dead_end"], default="lesson")
    p_prom.add_argument("--workspace", default=".")
    p_prom.add_argument("--note", default="", help="Slug para criar nota estruturada no cofre Obsidian")
    p_prom.add_argument("--folder", choices=list(VAULT_FOLDERS), default="patterns")
    p_prom.add_argument("--title", default="")
    p_prom.add_argument("--tags", default="", help="Tags separadas por vírgula")
    p_prom.add_argument("--links", default="", help="Wikilinks separados por vírgula")

    p_cons = sub.add_parser("consolidate", help="Consolida run.json (tried[]/never[]) na memória durável")
    p_cons.add_argument("--global", dest="promote_global", action="store_true")
    p_cons.add_argument("--workspace", default=".")

    p_hyg = sub.add_parser("hygiene", help="Auditoria determinística do Second Brain (0 tokens)")
    p_hyg.add_argument("--dir", default=None, help="Diretório alternativo do cofre")
    p_hyg.add_argument("--stale-days", type=int, default=180)

    args = parser.parse_args(argv)
    if args.action == "promote":
        if args.note:
            tags = [t.strip() for t in args.tags.split(",") if t.strip()]
            links = [l.strip() for l in args.links.split(",") if l.strip()]
            res = promote_vault_note(args.note, folder=args.folder, title=args.title or args.note, body=args.text, tags=tags, wikilinks=links)
            if res.get("locked"):
                print(f"🔒 Bloqueado (locked: true): {res['file']}", file=sys.stderr)
                return 2
            print(f"✅ [VAULT|{args.folder}] Nota atualizada: {res['file']}")
            return 0
        res = promote_memory(args.text, scope=args.scope, category=args.category, workspace=Path(args.workspace))
        status = "Promovido" if res["added"] else "Já existente (deduplicado)"
        print(f"✅ [{res['scope'].upper()}|{res['category']}] {status}: {res['file']}")
        return 0
    if args.action == "consolidate":
        res = consolidate_session_memory(workspace=Path(args.workspace), promote_global=args.promote_global)
        print(f"✅ Consolidação ({res['scope']}): +{res['dead_ends_added']} dead-end(s), +{res['never_added']} regra(s) never.")
        return 0
    if args.action == "hygiene":
        rep = audit_vault_hygiene(Path(args.dir) if args.dir else None, stale_days=args.stale_days)
        print(f"🧹 Second Brain Hygiene — {rep['vault']} ({rep['total_notes']} notas)")
        print(f"  • repo_path ausentes: {len(rep['missing_repo_paths'])}" + (f" ({', '.join(rep['missing_repo_paths'][:5])})" if rep["missing_repo_paths"] else ""))
        print(f"  • [[wikilinks]] quebrados: {len(rep['broken_wikilinks'])}" + (f" ({', '.join(rep['broken_wikilinks'][:5])})" if rep["broken_wikilinks"] else ""))
        print(f"  • Notas desatualizadas: {len(rep['stale_notes'])}")
        print(f"  • Notas órfãs: {len(rep['orphans'])}" + (f" ({', '.join(rep['orphans'][:5])})" if rep["orphans"] else ""))
        return 0 if rep["healthy"] else 1

    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
