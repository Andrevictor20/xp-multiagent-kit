# XP Multi-Agent Kit v4 (Thin Harness)

> **Idioma:** Todas as respostas, planos e explicações ao usuário DEVEM ser em Português (PT-BR).

## 1. CONTRATO
Separar O QUÊ do COMO. **Rota Expressa `L0`:** edição pontual em 1 arquivo (≤ 30 linhas), sem alteração de API pública, banco, segurança ou arquitetura → pula `xp contract`, `xp flow` e `xp context`; valida com teste/comando nativo filtrado (`--quiet`, `tail -n 40`).
Em L1+, iniciar em 1 chamada: `xp start --risk L1 --goal "<meta>" --scope <arqs> --verify "<cmd>" [--query "<termo>"]` (ou `xp contract init`; `--acs AC-01` só p/ critérios numerados). Validar specs via `xp contract validate <spec>`.

## 2. CONTEXTO
Contexto base fixo ≤ 8 KB.
**Step 0:** Ler `.agents/memory/PROJECT_MEMORY.md` via `read_file` **em paralelo** com os arquivos da tarefa (não rodar `xp context` em L0/L1 simples; usar `xp context <query>` / `xp policy show <id>` apenas em L2/L3 ou falha).

## 3. FERRAMENTAS
Priorizar CLI `xp` e busca textual (`grep`/`ripgrep`); agrupar chamadas independentes no mesmo turno. Saída enxuta: ler por intervalo em arquivos > 300 linhas e filtrar logs de teste (`--quiet`, `tail -n 40`).

## 4. ESTADO
Estado transiente em `.agents/runtime/` (`run.json`, `events.jsonl`, `flow_state.json`), fora do Git. Registrar descobertas, `tried[]` e `never[]` apenas em `run.json` durante a execução.

## 5. POLÍTICA
Governança declarativa em `.agents/policy.yaml` (`auto` | `review` | `human`). Ações destrutivas e arquivos protegidos exigem `xp approve`.

## 6. VERIFICAÇÃO
Fluxo L1+ (sem turno extra): no turno do teste RED, rodar `xp contract init ...` em paralelo com a criação/edição do teste → `xp gate record -- <teste>` (RED) → editar código → `xp gate record -- <teste> && xp gate check` (**ao obter `GATE PASS`, encerrar sem editar nada depois**). Em L2/L3, aplicar EGM (`xp conformance`). Em `--acs AC-01`, citar `AC-01` ou `test_ac_01_` em `tests/`.
**Zero Correção Cosmética:** Nunca declarar correção sem rodar teste nativo (`exit_code: 0`); todo bug exige teste de regressão.

## 7. RECUPERAÇÃO
Auto-cura determinística na causa raiz. Circuit breaker na 2ª falha idêntica; registrar falhas em Dead-Ends.

## 8. OBSERVABILIDADE
Eventos estruturados via `kit_events.py` em `.agents/runtime/events.jsonl` + recibo operacional.

## Invariantes
- **Stop Gate Humano:** L2/L3 e specs exigem confirmação explícita.
- **Prefix Cache & Orçamentos:** Limites em `workflow.yaml` / `kit_constants.py`. Nunca editar `AGENTS.md`, `GEMINI.md` ou `PROJECT_MEMORY.md` durante a sessão ativa; atualizar a memória quente (≤ 2 KB, ≤ 5 entregas) apenas no fechamento (`xp session handoff --flush-memory` / pós-gate).
- **Gate Passo 4 (mecânico):** Sem God Files (>500 linhas), `TODO`/`TBD`/`FIXME`, contornos (`as any`, `@ts-ignore`, `# type: ignore`, `# noqa`), skips (`@unittest.skip`, `.skipTest`, `pytest.mark.skip`) ou segredos hardcoded.
