# 🧠 Memória Contínua em 3 Camadas (`.agents/memory/` + Second Brain)

O XP Multi-Agent Kit v4.1 separa memória em **3 camadas sem redundância**, combinando bootstrap enxuto, **proteção de Prefix Cache** e busca instantânea via **SQLite FTS5** (zero dependências externas, ~12 ms p95, zero tokens de schema MCP no boot).

## Arquitetura de 3 Camadas

| Camada | Escopo | Localização | Comportamento |
| :--- | :--- | :--- | :--- |
| **1. Memória Quente (`repo:`)** | Repositório atual | `.agents/memory/PROJECT_MEMORY.md` | Lida no Passo 0 (`≤ 2 KB` prático / `≤ 3 KB` teto). Fatos estáveis + `≤ 5` entregas recentes. **Imutável durante a sessão ativa** para preservar o Prefix Cache. |
| **2. Memória Efêmera (`session:`)** | Sessão ativa | `.agents/runtime/run.json` e `flow_state.json` | Registra contrato, `tried[]` (dead-ends) e `never[]` durante a execução sem invalidar o cache. |
| **3. Memória Fria + Visual (`user:`)** | Cross-repo (Second Brain) | `Projetos-dev/` (cofre Obsidian, ou `XP_USER_MEMORY_DIR`, fallback `~/.xp-kit/memory/`) | Notas Markdown com `[[wikilinks]]`, `repo_path` e `locked: true` (`profile/`, `patterns/`, `gotchas/`, `decisions/`, `projects/`). Indexadas recursivamente em `.user_index.db` (SQLite FTS5). |

## Estrutura Local do Repositório

```text
.agents/memory/
├── PROJECT_MEMORY.md    # Snapshot quente (5 seções: FATOS, DECISÕES, PROGRESSO, NEVER, DEAD-ENDS)
├── README.md            # Guia da arquitetura de memória v4.1
├── .memory_index.db     # Índice SQLite FTS5 local (gitignored)
└── archive/
    └── HISTORY.md       # Arquivo episódico deslizante de entregas antigas
```

## Ciclo de Vida e Comandos

1. **Leitura no Passo 0 (Zero-Prompt):**
   - Ler `.agents/memory/PROJECT_MEMORY.md` via `read_file` em paralelo com os arquivos da tarefa.
   - Em `L2`/`L3` ou dúvidas cross-project, consultar sob demanda com `xp context "<termo>"` (busca unificada `repo:` + Second Brain `user:`, limitada a ≤ 350 tokens).
2. **Durante a Sessão (Prefix Cache Seguro):**
   - Nunca editar `PROJECT_MEMORY.md` em turnos intermediários; registrar aprendizados, `tried[]` e `never[]` apenas em `.agents/runtime/run.json`.
3. **Fechamento e Consolidação:**
   - `xp session handoff --flush-memory` — atualiza `PROJECT_MEMORY.md` de forma segura ao encerrar a tarefa.
   - `xp memory consolidate` — promove `tried[]`/`never[]` de `run.json` com deduplicação SHA-256.
   - `xp memory promote` — grava padrões/gotchas/decisões cross-repo no Second Brain (respeitando notas com `locked: true`).
   - `xp memory archive` — poda entregas excedentes para `archive/HISTORY.md`.
   - `xp memory hygiene` — auditoria 100% determinística em Python (custo zero de tokens) de `[[wikilinks]]` quebrados, `repo_path` inexistentes, notas órfãs e `last_verified` desatualizados.
