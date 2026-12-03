---
name: project-memory
description: "5-Tier continuous project memory, Step 0 bootstrap, and Dead-Ends log."
---

# Project Memory, Auto-Onboarding & Zero-Prompt Lifecycle

Maintain cross-session continuity in `.agents/memory/PROJECT_MEMORY.md` (`< 2k` tokens / `<= 8 KB`) with autonomous Git reverse ingestion and hard-enforced closeout sync.

## 1. The 4-Tier Memory Hierarchy
1. **Working Memory:** Active task scope, immediate handoff state, and open blockers.
2. **Episodic Memory:** Sliding window (`5-10` recent deliveries) in `PROJECT_MEMORY.md`; older entries rotate to `.agents/memory/archive/HISTORY.md`.
3. **Semantic Memory:** Architectural Decision Records (`ADR-NNN`) and domain invariants.
4. **Procedural Memory:** Numbered lessons learned (`[L-001]..[L-NNN]`) and recurring playbooks.

## 2. Autonomous Lifecycle Rules
- **Step 0 (Fast Context Bootstrap):** Read `.agents/memory/PROJECT_MEMORY.md` in Turn 1 in parallel with task files.
- **Prefix Cache Protection:** Never edit `PROJECT_MEMORY.md` mid-session; log discoveries, `tried[]` and `never[]` into `.agents/runtime/run.json` and flush hot memory (`<= 2 KB`, `<= 5` entries) only at closeout (`xp session handoff --flush-memory`).
- **Second Brain Cross-Repo (`Projetos-dev/`):** In L2/L3 or cross-project work, query `xp context "<term>"` first (SQLite FTS5 over `profile/`, `patterns/`, `gotchas/`, `decisions/`, `projects/`). Promote reusable patterns via `xp memory promote --note <slug> --folder patterns|gotchas|decisions --tags docker,ci-cd,security,design,mcp --links <proj>` (respects `locked: true`) and audit via `xp memory hygiene` (0 tokens).

## On-Demand Sections
- [1. The 4-Tier Memory Hierarchy](sections/1-a-hierarquia-dos-4-tiers-de-memoria.md)
- [2. Auto-Onboarding & Git Reverse Ingestion (Step 0-A)](sections/2-protocolo-de-auto-onboarding-recaptura-retroativa-de-contexto-passo-0-a.md)
- [3. Autonomous Zero-Prompt Memory Lifecycle](sections/3-o-ciclo-de-vida-autonomo-da-memoria-zero-prompt-lifecycle.md)
- [4. Security Rule: Untrusted Historical Data](sections/4-regra-de-seguranca-inegociavel-untrusted-historical-data.md)
- [5. Structured Cross-Agent Handoff Protocol](sections/5-protocolo-de-handoff-estruturado-cross-agent-cross-session.md)
- [6. Canonical `PROJECT_MEMORY.md` Structure](sections/6-estrutura-canonica-do-agents-memory-project-memory-md.md)
- [6.1 Quick Project Summary (Semantic)](sections/1-quick-project-summary-semantic.md)
- [6.2 Current Health & System Status](sections/2-current-health-system-status.md)
- [6.3 Recent Changes & Activity Log (Episodic)](sections/3-recent-changes-activity-log-episodic-sliding-window-5-10-entregas.md)
- [6.4 Active Backlog & Immediate Handoff (Working)](sections/4-active-backlog-immediate-handoff-working-episodic.md)
- [6.5 Architectural Decisions & Domain Models (Semantic)](sections/5-architectural-decisions-domain-models-semantic-memory.md)
- [6.6 Gotchas, Hurdles & Learned Playbooks (Procedural)](sections/6-gotchas-hurdles-learned-playbooks-procedural-memory.md)
- [6.7 Technical Debts & Known Blockers](sections/7-technical-debts-known-blockers.md)
- [7. Memory Lint & Periodic Sanity Audit](sections/7-protocolo-de-memory-lint-auditoria-periodica-de-sanidade.md)
