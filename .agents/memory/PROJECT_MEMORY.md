# Project Memory — XP Multi-Agent Kit v4

## 1. FATOS
- **Stack:** Python 3.10+ stdlib (`unittest`, `sqlite3` FTS5, `pathlib`, `json`), Git, POSIX shell.
- **Comandos:** `python3 -m unittest discover tests` | `python3 scripts/kit_lint.py` | `xp gate check` | `xp <subcmd>`.
- **Caminhos:** `scripts/xp`, `.agents/policy.yaml`, `.agents/components.yaml`, `.agents/policies/INDEX.md`, `.agents/runtime/`.

## 2. DECISÕES
- **Thin Harness v4 (SPEC-006):** Base fixa ≤ 8 KB; governança em código (`xp contract`, `xp gate`, `policy.yaml`).
- **Políticas JIT + FTS5:** 7 políticas via `xp policy show` / `xp context` (~12ms, 0 deps externas).
- **EGM (2 Personas):** `spec_reviewer` + `code_reviewer` + `xp conformance`.
- **Baixo Token:** `xp mcp` (`minimal` = 0 MCPs), skills `core` (7) padrão, descrições ≤ 110 chars, Prefix Cache imutável na sessão.

## 3. PROGRESSO
- Memory synchronized via xp memory sync
- **2026-12-03 (v4.1 Fase 1):** `xp mcp` sob demanda (`minimal`), skills `core` + `auto`, `vito-prototype-fidelity` em pack, Prefix Cache protegido e ignores mesclados.
- **2026-11-26 (Context & Design):** `PreInvocation` pula L0/L1; `xp gate record-visual`; `xp session handoff`; compactação `500k`.
- **2026-11-21 (ADK & Lean v4):** Memória multi-repo, `xp_flow` v2, benchmark A/B (−3,6% tokens, 6/6) e −69 arquivos mortos.

## 4. LIÇÕES & REGRAS 'NEVER'
- `never` usar mocks cegos, asserções vazias ou `.skip` (Anti-Test-Bypass).
- `never` criar God Files (> 500 linhas) ou adicionar deps fora da stdlib.
- `never` adulterar `policy.yaml`/`approvals.json` ou editar `PROJECT_MEMORY.md` durante a sessão.
- `never` deixar `TODO`/`TBD`/`FIXME` ou `# noqa`/`# type: ignore`.

## 5. TENTATIVAS QUE FALHARAM (DEAD-ENDS)
- Nenhum dead-end registrado até o momento no kit v4.

<!-- graphify:auto -->
## Graphify
- `graphify query|explain|path` ANTES de ler arquivos (1959 nós, 2026-12-15); núcleo: `xp_flow.py`, `xp_gate.py`, `TestSmartToolOptimizer`.
- Detalhe: `.agents/memory/details/GRAPH_SUMMARY.md`.
<!-- /graphify:auto -->
