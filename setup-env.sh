#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
EXAMPLE_FILE="$SCRIPT_DIR/.env.example"
ENV_FILE="$SCRIPT_DIR/.env"

if [ ! -f "$EXAMPLE_FILE" ]; then
  echo "Erro: $EXAMPLE_FILE não encontrado." >&2
  exit 1
fi

if [ -f "$ENV_FILE" ] && [ "${1:-}" != "--force" ]; then
  echo ".env já existe. Use --force para sobrescrever."
  exit 0
fi

cp "$EXAMPLE_FILE" "$ENV_FILE"
echo ".env criado a partir de .env.example."
