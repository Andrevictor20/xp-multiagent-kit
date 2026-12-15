#!/usr/bin/env bash
# Instala o Graphify (graphifyy) e o aplica em repositórios (grafo AST local, sem LLM, sem custo de tokens).
# Uso: scripts/graphify_setup.sh [--hooks] <repo> [<repo>...]
#   --hooks  instala também git hooks (post-commit etc.) que reconstroem o grafo
set -u
export PATH="$HOME/.local/bin:$PATH"
HOOKS=0
[ "${1:-}" = "--hooks" ] && { HOOKS=1; shift; }
command -v graphify >/dev/null 2>&1 || uv tool install graphifyy || pipx install graphifyy || exit 1

for repo in "$@"; do
  [ -d "$repo/.git" ] || { echo "SKIP (sem .git): $repo"; continue; }
  echo "== $repo"
  (
    cd "$repo" || exit 1
    timeout 600 graphify update . 2>&1 | tail -3
    graphify antigravity install 2>&1 | head -2
    grep -qxF 'graphify-out/' .gitignore 2>/dev/null || printf '\n# graphify (grafo gerado)\ngraphify-out/\n' >> .gitignore
    [ "$HOOKS" = 1 ] && graphify hook install 2>&1 | tail -2
  )
done

# Memória/documentação derivada do grafo (padrão)
python3 "$(dirname "$0")/graphify_memory.py" --vault "$HOME/Documentos/dev/Projetos-dev" "$@"
