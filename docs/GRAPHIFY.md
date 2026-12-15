# Graphify no kit (memória estrutural, baixo token)

Instalação: `uv tool install "graphifyy[gemini,mcp]"` (comando `graphify`).

Setup por repo (grafo AST + regra sempre ativa + `.gitignore`):
`scripts/graphify_setup.sh [--hooks] <repo>...`

Memória/documentação (padrão do kit):
`python3 scripts/graphify_memory.py --vault ~/Documentos/dev/Projetos-dev <repo>...`
- `.graphifyignore`: só documentos importantes (README, AGENTS, CLAUDE, ARCHITECTURE, DESIGN, `docs/*.md`); pastas de config de agentes ficam de fora.
- `.agents/memory/details/GRAPH_SUMMARY.md`: memória longa derivada do grafo.
- `PROJECT_MEMORY.md`: seção gerenciada `graphify:auto` (≤ 5 linhas).
- Second Brain: bloco `graphify:auto` em `projects/<repo>.md`.
- `--semantic`: extração por LLM dos docs importantes (exige chave com saldo; opcional, custa tokens).

Agentes: consultar `graphify query|explain|path` antes de ler arquivos; rodar o script no fechamento da sessão.
