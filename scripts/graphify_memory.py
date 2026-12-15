#!/usr/bin/env python3
"""Graphify como fonte padrão de memória/documentação (baixo token).

Uso: graphify_memory.py [--semantic] [--vault DIR] REPO [REPO...]

Por repo:
  1. escreve bloco gerenciado em .graphifyignore (só documentos importantes entram);
  2. reconstrói o grafo (AST + estrutura dos .md, sem LLM; padrão) ou, com --semantic (requer chave LLM com saldo), extrai docs importantes via LLM;
  3. gera .agents/memory/details/GRAPH_SUMMARY.md (memória longa, derivada do grafo);
  4. atualiza a seção gerenciada "Graphify" em .agents/memory/PROJECT_MEMORY.md (≤ 5 linhas);
  5. com --vault, atualiza o bloco gerenciado na nota do Second Brain (projects/<repo>.md).
"""
import argparse
import json
import os
import re
import subprocess
from collections import Counter
from datetime import date
from pathlib import Path

IGN_BEGIN, IGN_END = "# >>> graphify-important-docs", "# <<< graphify-important-docs"
IGNORE_BLOCK = f"""{IGN_BEGIN}
# Só documentos importantes entram na extração semântica; o código vai por AST.
# Pastas de configuração de agentes (boilerplate duplicado do kit)
.agents/
.codex/
.opencode/
.qoder/
.claude/
.cursor/
.gemini/
.kimi/
.windsurf/
.github/instructions/
graphify-out/
*.md
*.mdx
*.txt
*.rst
*.pdf
*.png
*.jpg
*.jpeg
*.gif
*.webp
*.svg
!README.md
!AGENTS.md
!CLAUDE.md
!ARCHITECTURE.md
!DESIGN.md
!docs/*.md
{IGN_END}
"""
MEM_BEGIN, MEM_END = "<!-- graphify:auto -->", "<!-- /graphify:auto -->"


def replace_block(text: str, begin: str, end: str, block: str) -> str:
    pat = re.compile(re.escape(begin) + r".*?" + re.escape(end), re.S)
    new = f"{begin}\n{block.strip()}\n{end}"
    if pat.search(text):
        return pat.sub(lambda _m: new, text)
    return text.rstrip("\n") + "\n\n" + new + "\n"


def set_ignore(repo: Path) -> None:
    f = repo / ".graphifyignore"
    cur = f.read_text() if f.exists() else ""
    pat = re.compile(re.escape(IGN_BEGIN) + r".*?" + re.escape(IGN_END) + "\n?", re.S)
    f.write_text(pat.sub("", cur).rstrip("\n") + ("\n\n" if cur.strip() else "") + IGNORE_BLOCK)


def clear_ignore(repo: Path) -> None:
    f = repo / ".graphifyignore"
    if f.exists():
        pat = re.compile(re.escape(IGN_BEGIN) + r".*?" + re.escape(IGN_END) + "\n?", re.S)
        f.write_text(pat.sub("", f.read_text()))


def build(repo: Path, semantic: bool) -> None:
    if semantic:
        subprocess.run(["graphify", "extract", ".", "--backend", "gemini"], cwd=repo, timeout=1800)
    else:
        env = {**os.environ, "GRAPHIFY_FORCE": "1"}  # grafo menor após filtrar boilerplate é esperado
        subprocess.run(["graphify", "update", "."], cwd=repo, timeout=900, capture_output=True, env=env)


def summarize(repo: Path) -> dict:
    g = json.loads((repo / "graphify-out" / "graph.json").read_text())
    nodes, links = g["nodes"], g.get("links") or g.get("edges") or []
    cfg = (".json", ".toml", ".yaml", ".yml", ".lock", ".cfg", ".ini")  # config/manifestos poluem o "núcleo"
    own = {n["id"]: n for n in nodes
           if n.get("source_file") and not n["source_file"].lower().endswith(cfg)}
    deg = Counter()
    for e in links:
        for k in ("source", "target"):
            if e[k] in own:
                deg[e[k]] += 1
    mods = Counter()
    for n in own.values():
        parts = Path(n["source_file"]).parts
        mods[parts[0] if len(parts) > 1 else "."] += 1
    comms = Counter(n.get("community_name") for n in own.values() if n.get("community_name"))
    docs = sorted({n["source_file"] for n in own.values() if n.get("file_type") != "code"})
    return {
        "nodes": len(nodes), "edges": len(links),
        "modules": mods.most_common(8),
        "core": [(own[i]["label"], own[i]["source_file"], d) for i, d in deg.most_common(8)],
        "communities": comms.most_common(6),
        "docs": docs[:12],
    }


def write_details(repo: Path, s: dict) -> None:
    d = repo / ".agents" / "memory" / "details"
    d.mkdir(parents=True, exist_ok=True)
    out = [f"# Graph Summary — {repo.name}", f"_Gerado por graphify em {date.today()} (não editar; regenerar com scripts/graphify_memory.py)_", "",
           f"- {s['nodes']} nós · {s['edges']} arestas", "", "## Módulos (nós por pasta)"]
    out += [f"- `{m}`: {c}" for m, c in s["modules"]]
    out += ["", "## Abstrações centrais (mais conectadas)"]
    out += [f"- `{l}` — {f} ({c} arestas)" for l, f, c in s["core"]]
    out += ["", "## Comunidades principais"] + [f"- {n}: {c} nós" for n, c in s["communities"]]
    if s["docs"]:
        out += ["", "## Documentos importantes indexados"] + [f"- {x}" for x in s["docs"]]
    out += ["", "Consultas: `graphify query \"<pergunta>\"`, `graphify explain <conceito>`, `graphify path A B`; "
            "relatório completo em graphify-out/GRAPH_REPORT.md."]
    (d / "GRAPH_SUMMARY.md").write_text("\n".join(out) + "\n")


RULE_BLOCK = """## Memória via graphify (padrão)
- Leitura: `.agents/memory/details/GRAPH_SUMMARY.md` + `graphify query|explain` ANTES de abrir arquivos ou PROJECT_MEMORY completa; ler só documentos importantes (README, AGENTS, docs/).
- Fechamento de sessão: `python3 ~/Documentos/dev/xp-multiagent-kit/scripts/graphify_memory.py --vault ~/Documentos/dev/Projetos-dev .` (regenera resumo, memória quente e nota do Second Brain)."""


def update_rule(repo: Path) -> None:
    f = repo / ".agents" / "rules" / "graphify.md"
    if f.exists():
        f.write_text(replace_block(f.read_text(), MEM_BEGIN, MEM_END, RULE_BLOCK))


def update_hot(repo: Path, s: dict) -> None:
    pm = repo / ".agents" / "memory" / "PROJECT_MEMORY.md"
    if not pm.exists():
        return
    core = ", ".join(f"`{l}`" for l, _, _ in s["core"][:3])
    mods = ", ".join(f"`{m}`" for m, _ in s["modules"][:4])
    block = (f"## Graphify\n- `graphify query|explain|path` ANTES de ler arquivos ({s['nodes']} nós, {date.today()}); núcleo: {core}.\n"
             f"- Detalhe: `.agents/memory/details/GRAPH_SUMMARY.md`.")
    pm.write_text(replace_block(pm.read_text(), MEM_BEGIN, MEM_END, block))


def update_vault(repo: Path, vault: Path, s: dict) -> None:
    note = vault / "projects" / (repo.name.replace(" ", "-") + ".md")
    if not note.exists():
        return
    core = ", ".join(f"`{l}`" for l, _, _ in s["core"][:5])
    mods = ", ".join(f"`{m}`({c})" for m, c in s["modules"][:5])
    block = (f"## Mapa estrutural (graphify, {date.today()})\n- {s['nodes']} nós / {s['edges']} arestas · módulos: {mods}\n"
             f"- Abstrações centrais: {core}\n- Consultar: `graphify query` no repo · ver [[graphify-grafo-de-conhecimento]]")
    t = replace_block(note.read_text(), MEM_BEGIN, MEM_END, block)
    t = re.sub(r"last_verified: .*", f"last_verified: {date.today()}", t, count=1)
    note.write_text(t)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--semantic", action="store_true")
    ap.add_argument("--vault", type=Path)
    ap.add_argument("repos", nargs="+", type=Path)
    a = ap.parse_args()
    for r in a.repos:
        r = r.resolve()
        if a.vault and r == a.vault.resolve():
            clear_ignore(r)  # o vault é só documentação: indexar tudo
        else:
            set_ignore(r)
        build(r, a.semantic)
        if not (r / "graphify-out" / "graph.json").exists():
            print(f"SKIP {r.name}: sem grafo")
            continue
        s = summarize(r)
        write_details(r, s)
        update_hot(r, s)
        update_rule(r)
        if a.vault:
            update_vault(r, a.vault, s)
        print(f"OK {r.name}: {s['nodes']} nós, docs={len(s['docs'])}")


if __name__ == "__main__":
    main()
