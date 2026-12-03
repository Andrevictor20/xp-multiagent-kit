# 📘 Universal Token Reduction Guide — Antigravity (IDE & CLI)

This guide presents **operational best practices and v4.1 tools** to maintain strict token consumption control in **Antigravity (IDE and CLI)**, in **any project or situation**, ensuring faster responses, high Prefix Cache hit rates, lower latency, and quota preservation (5-hour and weekly windows).

---

## 🎯 The 7 Golden Rules of Token Economy (v4.1)

### 1. Zero-Bloat Boot: On-Demand MCPs (`xp mcp`) & Lean Skills (`xp skills-profile`)
- **The Problem:** Keeping 5+ global MCP servers and 25+ skills enabled injects tens of thousands of schema tokens into Turn 1 of every session — even when you are just editing a Python file.
- **The Solution:**
  - Keep the daily global MCP profile on `minimal` (**0 active MCPs**, preserving all configs in `~/.gemini/config/mcp_catalog.json`), and enable tools only when needed:
    ```bash
    xp mcp status
    xp mcp profile web        # Playwright only
    xp mcp profile mobile     # mobile-mcp + image-compare + expo
    xp mcp profile minimal    # Back to 0 MCPs
    xp mcp auto --apply       # Auto-detect from project manifests
    ```
  - Keep global skills on the `core` profile (7 universal skills) and let `kit_installer.py init` / `xp skills-profile auto` enable stack-specific skills per repository.
  - Export native agent definitions only when needed (`--with-native-agents`).

---

### 2. Protect the Prefix Cache (No Mid-Session Rule/Memory Edits)
- **The Problem:** Mutating `AGENTS.md`, `GEMINI.md`, or `.agents/memory/PROJECT_MEMORY.md` halfway through a conversation invalidates the LLM's Prefix Cache, forcing full-context re-billing on subsequent turns.
- **The Solution:**
  - Keep `AGENTS.md` and `PROJECT_MEMORY.md` **strictly immutable** during active turns.
  - Record findings, `tried[]` dead-ends, and `never[]` rules only in `.agents/runtime/run.json`.
  - Flush hot memory only at session close:
    ```bash
    xp session handoff --flush-memory
    ```

---

### 3. Express Route `L0` & Single-Turn `xp start`
- **The Problem:** Running 4 separate CLI setup calls (`xp contract`, `xp flow`, `xp context`, `xp policy`) adds extra round-trips that retransmit the full history.
- **The Solution:**
  - **L0 Express Route:** Single-file edits (≤ 30 lines, no API/DB/security/architecture changes) skip `xp contract`, `xp flow`, and `xp context` and validate directly with a filtered native test command (`--quiet`, `tail -n 40`).
  - **L1+ Single-Turn Bootstrap:** Initialize contract, workflow state, and bounded JIT context (≤ 350 tokens) in one call:
    ```bash
    xp start --risk L1 --goal "Fix parser edge case" --scope src/parser.py --verify "pytest -q"
    ```

---

### 4. The 25 Turns / 50k Tokens Rule (Preventive Reset)
- **The Problem:** Antigravity retransmits the conversation history on every new turn. In long chats, even small follow-ups consume tens of thousands of tokens in repeated history.
- **The Solution:** Compact the session and start a fresh chat:
  ```bash
  xp session compact
  ```
- **Outcome:** The new chat resumes cleanly via `xp session resume` (or live `handoff.md`), saving **over 90% of tokens per message**.

---

### 5. Reasoning Modulation with Gemini 4 (`xp effort`)
- **The Problem:** High-effort reasoning generates thousands of thinking tokens even on trivial mechanical tasks.
- **The Solution:** Match task risk to the Gemini 4 routing matrix (`xp effort "<prompt>"`):
  - `L0`: **Gemini 4 Hydrogen** (`low`) — `agy-fast "adjust button margin"`
  - `L1`: **Gemini 4 Hydrogen** (`medium`) or **Gemini 4 Neon** (`low`/`medium`) — `agy "implement endpoint X"`
  - `L2`: **Gemini 4 Neon** (`medium`/`high`)
  - `L3`: **Gemini 4 Carbon** (`high`) — `agy-deep "analyze race condition"`

---

### 6. Tool Anti-Flood Protocol (`agy-sanitize`) & Surgical Reads
- **The Problem:** Unfiltered logs (`npm test`, `pytest`, `docker build`) or blind sequential chunk reads (lines 1–40, 41–80, 81–120) cause quadratic history growth ($O(N^2)$).
- **The Solution:**
  - Pipe verbose commands through `agy-sanitize` (or use `--quiet` / `tail -n 40`):
    ```bash
    agy-sanitize pytest -v
    npm test | agy-sanitize
    ```
  - Read whole files in 1 call when ≤ 300 lines; use targeted symbol/line ranges for larger files.
  - Batch independent tool calls in parallel in the same turn.

---

### 7. Budget Audits & Idempotent Ignore Shielding
- **The Problem:** Over time, new rules, skills, MCPs, SQLite databases, or lockfiles silently inflate context.
- **The Solution:**
  - Run the automated budget doctor periodically:
    ```bash
    xp kit doctor --budget
    python3 benchmark/boot_cost.py
    ```
  - Keep `.antigravityignore` and `.geminiignore` synced (done automatically with idempotent merge by `xp kit init <repo>`), excluding `.agents/runtime/`, `*.db`, `*.sqlite*`, lockfiles, and `benchmark/results/`.

---

## 🛠️ Table of Available Global Tools

| Utility | Purpose | Usage |
| :--- | :--- | :--- |
| `xp kit doctor --budget` | Audits rules, hot memory, skills, MCPs/plugins, and ignore coverage | `xp kit doctor --budget` |
| `xp mcp` | Switches on-demand MCP profiles (`minimal` = 0 MCPs) | `xp mcp status` / `xp mcp profile web` |
| `xp skills-profile` | Manages `core` / stack skill profiles | `xp skills-profile status` / `xp skills-profile auto` |
| `xp start` | Single-turn `L1+` contract + flow + JIT context bootstrap | `xp start --risk L1 --goal "..." --verify "..."` |
| `xp effort` | Routes risk to Gemini 4 (`Hydrogen`/`Neon`/`Carbon`) | `xp effort "fix typo"` |
| `agy-fast` / `agy-deep` | Runs CLI with reduced or maximum effort | `agy-fast "instruction"` / `agy-deep "instruction"` |
| `agy-sanitize` | Truncates terminal output while preserving exit code | `agy-sanitize <command>` or `<cmd> \| agy-sanitize` |
| `xp session` | Compacts, resumes, or flushes memory at close | `xp session handoff --flush-memory` |
| `xp context <query>` | JIT retrieval across `repo:` and Second Brain (`Projetos-dev`) | `xp context "auth" --scope all --files src/auth.py` |
| `xp policy show <id>` | Loads a single governance policy on demand | `xp policy show token-economy` |

---

## 🚨 Atomic Surgical Mode (In Long or Complex Conversations)

When a complex task demands maximum focus:
1. **Avoid broad exploratory tasks:** Ask only for the strictly necessary modification.
2. **Execute a single RED → GREEN cycle:** Do not initiate new epics or peripheral refactorings.
3. **Flush and reset cleanly:** Close with `xp session handoff --flush-memory` or `xp session compact` before starting a new chat.
