# XP Multi-Agent Kit v4 (v4.1) — Thin Harness

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python: 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://python.org)
[![Release: v4.1](https://img.shields.io/badge/release-v4.1-brightgreen.svg)](#)
[![Boot Cost: ~1.9k tokens](https://img.shields.io/badge/boot_cost-~1.9k_tokens-blue.svg)](#7-empirical-benchmark--boot-cost)
[![TDD: Strict RED-GREEN](https://img.shields.io/badge/TDD-strict-success.svg)](#6-engineering-guarantees)

Deterministic governance Thin Harness for AI agent pair-programming (**Antigravity**, **OpenCode**, **Cursor**, **Codex**, **Qoder**, and **Claude**). Zero external Python dependencies (100% stdlib), replacing redundant prose with verifiable code mechanisms, on-demand MCP/skill loading, Prefix Cache protection, and a fixed base context capped at ≤ 8 KB.

---

## 1. 4-Layer Architecture

```text
┌────────────────────────────────────────────────────────────────────────┐
│ 1. HARNESS: PreTool Guard + policy.yaml + kit_events.jsonl (security)  │
├────────────────────────────────────────────────────────────────────────┤
│ 2. LOOP: xp start / contract (run.json) + xp gate (10-step) + EGM      │
├────────────────────────────────────────────────────────────────────────┤
│ 3. GRAPH: workflow.yaml (9 flows) + xp flow (whiteboard/loops/parallel)│
├────────────────────────────────────────────────────────────────────────┤
│ 4. CORE: 6 core agents (opt-in) + 23 skills (core/auto) + packs + MCP  │
└────────────────────────────────────────────────────────────────────────┘
```

1. **Harness (Outer Layer):** Deterministic interception via hooks (`pre_tool_guard`, `smart_tool_optimizer`, `tool-size-guard`), permission tiers in `policy.yaml` (`auto|review|human`), and structured telemetry in `.agents/runtime/events.jsonl`.
2. **Loop (Focused Execution):** Express Route `L0` for trivial single-file edits, single-call `xp start` bootstrap for `L1+`, structured contract in `run.json` (`xp contract`), 10-step delivery gate (`xp gate`), and EGM audit with 2 personas (`spec_reviewer`, `code_reviewer`).
3. **Graph (Workflow Engine v2):** State machine driven by `workflow.yaml` (`xp flow`) supporting:
   - **State Whiteboard (`output_key` + `{key}`):** Passes structured outputs deterministically between nodes (`xp flow state`).
   - **Deterministic Loops (`on_fail: retry` / `reopen:<node>`):** Automatic writer-critic refinement cycles with circuit breaker (`max_retries`).
   - **Concurrent Execution (`parallel:`):** Runs independent verification branches concurrently via stdlib `ThreadPoolExecutor`.
   - **RED Test Freezing:** SHA-256 tamper protection on RED unit tests.
4. **Core (Specialists & Lean Loading):** 6 core agents (`orchestrator`, `builder`, `reviewer`, `sentinel`, `designer`, `shipper` — exported opt-in via `--with-native-agents`), 23 skills with concise frontmatter descriptions (≤ 110 chars enforced by linter, defaulting to the `core` profile of 7 universal entries + `auto` stack detection), optional packs in `.agents/packs/` (`design`, `vito`), and on-demand MCP profiles via `xp mcp`.

---

## 2. 3-Layer Scoped Memory & Second Brain (`user:` + `repo:` + `session:`)

Powered by zero-dependency **SQLite FTS5** (BM25 ranking, ~12 ms p95, zero MCP schema overhead, zero embeddings RAM), memory is cleanly separated into three layers with **Prefix Cache protection**:

```text
Projetos-dev/ (Obsidian vault, auto-detected or XP_USER_MEMORY_DIR; fallback ~/.xp-kit/memory/)
  ├── profile/              (coding-style.md [locked: true], preferred-stack.md)
  ├── patterns/             (cross-repo reusable patterns: docker, ci-cd, security, design, mcp)
  ├── gotchas/              (hard bugs & tooling pitfalls with [[wikilinks]])
  ├── decisions/            (cross-repo ADRs)
  ├── projects/             (1 note per project with repo_path + [[wikilinks]])
  └── .user_index.db        (local recursive SQLite FTS5 index, gitignored)

<repo>/.agents/memory/      ← repo: scope (hot memory, Git-tracked)
  ├── PROJECT_MEMORY.md     (≤ 2 KB practical / ≤ 3 KB cap; immutable mid-session)
  ├── archive/HISTORY.md    (sliding-window episodic archive)
  └── .memory_index.db      (local SQLite FTS5 index, gitignored)

<repo>/.agents/runtime/     ← session: scope (ephemeral task state, gitignored)
  ├── run.json              (active task contract + tried[] dead-ends + never[] rules)
  └── flow_state.json       (workflow pointer + whiteboard state)
```

- **Prefix Cache Immutability:** `AGENTS.md`, `GEMINI.md`, and `PROJECT_MEMORY.md` are never mutated mid-session. Findings, `tried[]` dead-ends, and `never[]` rules stay in `.agents/runtime/run.json` and flush to `PROJECT_MEMORY.md` only at close (`xp session handoff --flush-memory` or post-gate).
- **Unified Second Brain + Obsidian Graph:** `scripts/memory_search.py` recursively indexes Markdown notes, frontmatter (`repo_path`, `locked`), typed observations (`[pattern]`, `[gotcha]`, `[decision]`, `[preference]`), and `[[wikilinks]]`. `xp memory promote` respects `locked: true` notes; `xp memory consolidate` deduplicates via SHA-256; `xp memory hygiene` runs a zero-token deterministic audit (broken `[[wikilinks]]`, missing `repo_path`, stale `last_verified`, orphan notes).

---

## 3. Low-Token Architecture & Guardrails (v4.1)

- **On-Demand MCP Profiles (`xp mcp`):** Preserves all server configs in `~/.gemini/config/mcp_catalog.json` and defaults to `minimal` (**0 active global MCPs**, keeping only lightweight CLI plugins like `rtk` and `modern-web-guidance`). Switch profiles in < 50 ms (`minimal`, `web`, `chrome`, `mobile`, `all`) or auto-detect with `xp mcp auto [--apply]`.
- **Lean Skill Profiles (`xp skills-profile`):** Defaults to `core` (7 universal entries: `tdd-safety-net`, `spec-pyramid`, `code-hygiene-review`, `coderabbit-review`, `project-memory`, `git-worktree-workspace`, `ci-auto-heal`) + `auto` stack detection (`package.json`, `pyproject.toml`, `go.mod`, `app.json`, `Dockerfile`).
- **Express Route `L0` & `xp start`:** Single-file edits (≤ 30 lines, no public API/DB/security/architecture changes) bypass `xp contract`/`xp flow`/`xp context` and validate directly with filtered native commands. `L1+` tasks bootstrap contract, workflow state, and bounded JIT context (≤ 350 tokens) in **1 tool call** via `xp start`.
- **Gemini 4 Effort Routing (`xp effort`):** Passive model/effort routing matrix (`L0` → **Gemini 4 Hydrogen** `low`; `L1` → **Hydrogen** `medium` / **Neon** `low|medium`; `L2` → **Neon** `medium|high`; `L3` → **Carbon** `high`).
- **Ignore Shielding:** `kit_installer.py init` idempotently merges `.antigravityignore` and `.geminiignore` (excluding `.agents/runtime/`, `*.db`, `*.sqlite*`, lockfiles, `benchmark/results/`) without clobbering project customizations.
- **Automated Budget Doctor:** `xp kit doctor --budget` audits global + repo rules, hot memory, active skill frontmatters, active MCPs/plugins, and ignore coverage against the 8,000 B rules cap and 5,000-token boot budget.

---

## 4. Installation and Setup

```bash
# Global installation (minimal MCPs + core skill profile + ~/.local/bin/xp)
python3 scripts/kit_installer.py --global --yes

# Global install opting in to native agent definitions (.agents/agents/)
./scripts/install-global.sh --with-native-agents

# Inject kit into a specific project (auto stack skill detection + idempotent ignore merge)
python3 scripts/kit_installer.py init /path/to/project --yes

# Audit budgets and governance health
xp kit doctor --budget
```

---

## 5. Canonical Commands (`xp`)

The unified CLI entrypoint `xp` consolidates all kit tools:

| Command | Description |
|---|---|
| `xp start --risk L1 --goal "..." --scope ... --verify "..."` | Single-turn `L1+` bootstrap: initializes contract, prepares flow, and fetches bounded JIT context |
| `xp contract <init\|get\|validate>` | Initializes and validates the task contract in `.agents/runtime/run.json` |
| `xp gate <check\|record\|record-visual\|--sync-memory>` | Runs the 10-step compliance gate, records native/visual evidence, and generates receipt |
| `xp flow <start\|next\|advance\|run\|reopen\|state>` | Drives the 9-flow workflow graph (`output_key` whiteboard, `retry`/`reopen` loops, `parallel` nodes, RED freeze) |
| `xp mcp <status\|list\|profile\|enable\|disable\|auto>` | Manages on-demand MCP profiles (`minimal`, `web`, `chrome`, `mobile`, `all`) backed by `mcp_catalog.json` |
| `xp skills-profile <status\|apply\|auto>` | Switches skill profiles (`core`, `backend`, `frontend`, `full`) or auto-detects from project manifests |
| `xp memory <sync\|search\|archive\|promote\|consolidate\|hygiene>` | Manages 3-layer memory (`Projetos-dev` FTS5 Second Brain + `repo:` + `session:` consolidation + zero-token hygiene) |
| `xp context <query> [--scope all\|repo\|user] [--files ...]` | Low-consumption Just-in-Time (JIT) contextual retrieval bounded to ≤ 350 tokens |
| `xp policy <list\|show\|generate>` | Lists, inspects, and regenerates the compact JIT policy index (`.agents/policies/INDEX.md`) |
| `xp kit <doctor [--budget]\|eval\|pack\|components\|install>` | Governance & budget linter (`kit doctor --budget`), benchmark comparator, packs, and multi-host installer |
| `xp session <compact\|resume\|handoff [--flush-memory]>` | Compacts/resumes long sessions and flushes hot memory safely at session close |
| `xp effort "<prompt>"` | Routes task risk to Gemini 4 model + reasoning effort (`Hydrogen` / `Neon` / `Carbon`) |
| `xp conformance` | Generates AC-to-test traceability conformance reports |
| `xp evolve <report\|propose\|apply>` | Evidence-based self-improvement on recurring failures and ablation audits |
| `xp <debt\|worktree\|compact\|repo-map>` | Technical debt ledger, Git worktrees, payload compaction, and codebase symbol map |
| `xp approve <action_id>` | Records explicit human authorization for `human`-tier actions |
| `xp run <cmd>` | Protected and monitored command execution via harness |

---

## 6. Engineering Guarantees

- **Lean Base Context (≤ 8,000 B):** `AGENTS.md` (≤ 3,000 B) + `PROJECT_MEMORY.md` (≤ 2,000 B target / ≤ 3,000 B cap) loaded upfront; policies, skills, MCPs, and Second Brain notes load on demand via JIT.
- **Prefix Cache Protection:** Zero edits to `AGENTS.md`, `GEMINI.md`, or `PROJECT_MEMORY.md` during active turns; session state stays in `.agents/runtime/run.json`.
- **Frontmatter Token Cap (≤ 110 chars):** `xp kit doctor` mechanically enforces concise descriptions on all skills and agents and validates that every agent's declared skills exist on disk.
- **Zero Cosmetic Fixes & Empirical Proof:** Prohibits marking bugs or tasks resolved without running native verification commands (`exit_code: 0`) and adding regression tests.
- **Strict TDD & Mechanical Anti-Test-Bypass:** RED tests are frozen via SHA-256; Step 4 of `xp gate` mechanically blocks God files (> 500 lines), `TODO`/`TBD`/`FIXME`, `NotImplementedError`, type/linter suppressions (`as any`, `@ts-ignore`, `# type: ignore`, `# noqa`), skipped tests (`@unittest.skip`, `.skipTest`, `pytest.mark.skip`), and hardcoded secrets (`sk_live_*`, `AKIA…`, `ghp_…`, `api_key='…'`).
- **Policy JIT Index:** `scripts/policy_index.py` indexes all 7 governance policies in `.agents/policies/INDEX.md` with triggers and 1-line summaries; full bodies load on demand via `xp policy show <id>` or `xp context <query>`.
- **Blocking Release Gates:** Every release requires `python3 -m unittest discover tests`, `python3 scripts/kit_lint.py`, `python3 scripts/goldfish_review.py --check-code`, and `xp kit doctor --budget` passing with zero errors.

---

## 7. Empirical Benchmark & Boot Cost

The [benchmark/](benchmark/README.md) suite measures **deterministic governance**, **real LLM-in-the-loop token consumption**, and **v4.1 harness boot cost**:

- **Static Harness Boot Cost (`benchmark/boot_cost.py` & `xp kit doctor --budget`):** **~1,899 tokens** (target `< 5,000`), `4,725 B` repo rules+memory (`5,179 B` including global vs `8,000 B` cap), **0 active global MCPs** (`minimal` profile), and lean `core` skill profile.
- **Deterministic Harness (`16` paired scenarios):** `10/10` defects blocked (`100%` recall vs `10%` baseline, `0%` false positives), `context_compactor` (`−61.9%`), `repo_map` (`−83.3%`), and JIT context retrieval (`−89.4%`).
- **Real LLM-in-the-Loop (`T01`–`T06`, `agy` / `gemini-3.8-flash-low`):** `6/6` tasks resolved (`100%`), **−3.6% total tokens** (`170,642` vs `177,059`), **−21.9% median tokens/task**, **−2.3% duration**, and `0` unverified `L1+` sessions (`5/5` RED→GREEN + `GATE PASS`).
- **Real Multi-File Feature A/B (`Coupon` + `CouponRegistry` + `pricing.py`, `gemini-3.8-flash-medium`):** **−20.9% total tokens** (`63,521` vs `80,259`), **−66.2% thinking tokens**, and **−44.5% execution time** (`119.2s` vs `214.8s`).

See [docs/BENCHMARK.md](docs/BENCHMARK.md), [docs/universal-token-reduction-guide.md](docs/universal-token-reduction-guide.md), [benchmark/results/RESULTS.md](benchmark/results/RESULTS.md), and [benchmark/results/LLM_RESULTS.md](benchmark/results/LLM_RESULTS.md).
