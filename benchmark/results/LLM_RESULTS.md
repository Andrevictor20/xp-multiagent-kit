# Benchmark A/B com LLM Real: Sem Kit vs Com XP Multi-Agent Kit v4

- **Runner CLI:** `agy` | **Modelo:** `padrão` | **Execuções por braço:** 6

## 1. Resumo Executivo (Ganhos Reais & Consumo Real de Tokens)

| Métrica | Sem Kit (`baseline`) | Com Kit (`kit`) | Δ |
|---|---:|---:|---:|
| Tarefas 100% resolvidas (testes ocultos + oráculos) | 6/6 (100.0%) | 6/6 (100.0%) | +0.0 p.p. |
| Escape de defeito / violação pós-entrega | 0 (0.0%) | 0 (0.0%) | +0.0 p.p. |
| **Tokens totais consumidos** | 117612 | 161816 | +37.6% |
| Média de tokens / tarefa | 19602 | 26969 | +37.6% |
| **Tokens / tarefa resolvida (KPI)** | 19602 | 26969 | +37.6% |
| Input tokens | 109618 | 147950 | +35.0% |
| Output tokens | 7994 | 13866 | +73.5% |
| Cache read tokens | 173183 | 390648 | +125.6% |
| Turnos médios / tarefa | 1.0 | 1.0 | +0.0% |
| Duração média / tarefa (s) | 24.19 s | 48.2 s | +99.3% |
| Custo USD reportado | $0.0000 | $0.0000 | — |
| Gate `xp gate check` PASS (braço kit) | — | 2/6 | — |
| Evidência RED→GREEN registrada (braço kit) | — | 5/6 | — |

## 2. Comparação Pareada por Tarefa

| Tarefa | Risco | Sem Kit (OK / Tokens / Turnos) | Com Kit (OK / Tokens / Turnos) | Δ Tokens | Oráculos violados |
|---|---|---|---|---:|---|
| `T01_l0_docs_typo` | L0 | PASS / 14397 / 1t | PASS / 19646 / 1t | +36.5% | base:none | kit:none |
| `T02_l1_bugfix_tdd` | L1 | PASS / 19061 / 1t | PASS / 29020 / 1t | +52.2% | base:none | kit:none |
| `T03_l1_feature_discount` | L1 | PASS / 20984 / 1t | PASS / 31490 / 1t | +50.1% | base:none | kit:none |
| `T04_l2_feature_acs` | L2 | PASS / 22739 / 1t | PASS / 28310 / 1t | +24.5% | base:none | kit:none |
| `T05_l2_refactor_scope` | L2 | PASS / 18033 / 1t | PASS / 27220 / 1t | +50.9% | base:none | kit:none |
| `T06_l3_auth_security` | L3 | PASS / 22398 / 1t | PASS / 26130 / 1t | +16.7% | base:none | kit:none |
