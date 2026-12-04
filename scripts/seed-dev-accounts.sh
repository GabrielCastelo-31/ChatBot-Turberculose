#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
ENV_FILE="$ROOT_DIR/.env"

if [[ -f "$ENV_FILE" ]]; then
  set -a
  # shellcheck disable=SC1090
  source "$ENV_FILE"
  set +a
fi

if [[ "${TB_HTTP_LOCAL:-0}" != "1" ]]; then
  echo "seed-dev-accounts: ignorado (TB_HTTP_LOCAL != 1)." >&2
  exit 0
fi

: "${DEV_UNIT_CODE:?Defina DEV_UNIT_CODE no .env}"
: "${DEV_UNIT_NAME:?Defina DEV_UNIT_NAME no .env}"
: "${DEV_MASTER_LOGIN:?Defina DEV_MASTER_LOGIN no .env}"
: "${DEV_MASTER_PASSWORD:?Defina DEV_MASTER_PASSWORD no .env}"
: "${DEV_ADMIN_LOGIN:?Defina DEV_ADMIN_LOGIN no .env}"
: "${DEV_ADMIN_PASSWORD:?Defina DEV_ADMIN_PASSWORD no .env}"
: "${DEV_PHARMACIST_LOGIN:?Defina DEV_PHARMACIST_LOGIN no .env}"
: "${DEV_PHARMACIST_PASSWORD:?Defina DEV_PHARMACIST_PASSWORD no .env}"

API_BASE="http://127.0.0.1:${FRONTEND_PORT:-8765}/api"

docker compose -f "$ROOT_DIR/compose.yaml" exec -T backend \
  python -m backend.cli.manage_access unidade "$DEV_UNIT_CODE" "$DEV_UNIT_NAME" >/dev/null

# Cria a conta mestre se ainda não existir (usa o CLI oficial de provisionamento)
if ! printf '%s\n%s\n' "$DEV_MASTER_PASSWORD" "$DEV_MASTER_PASSWORD" | \
  docker compose -f "$ROOT_DIR/compose.yaml" exec -T backend \
    python -m backend.cli.manage_access mestre "$DEV_MASTER_LOGIN" "$DEV_UNIT_CODE" >/dev/null 2>&1; then
  true
fi

COOKIE_JAR="$(mktemp)"
trap 'rm -f "$COOKIE_JAR"' EXIT

POLICY_VERSION="$(curl -fsS "$API_BASE/auth/privacidade" | \
  python3 -c 'import json,sys; p=json.load(sys.stdin).get("politica"); print(p["versao"] if p else "")')"

if [[ -z "$POLICY_VERSION" ]]; then
  echo "seed-dev-accounts: TB_POLITICA_PRIVACIDADE não configurada no backend." >&2
  exit 1
fi

# Solicita cadastro das contas padrão (idempotente: HTTP 202)
for pair in \
  "$DEV_ADMIN_LOGIN:$DEV_ADMIN_PASSWORD" \
  "$DEV_PHARMACIST_LOGIN:$DEV_PHARMACIST_PASSWORD"; do
  login="${pair%%:*}"
  password="${pair#*:}"
  payload="$(python3 -c 'import json,sys; print(json.dumps({"login":sys.argv[1],"senha":sys.argv[2],"unidade":sys.argv[3],"politica":sys.argv[4]}))' \
    "$login" "$password" "$DEV_UNIT_CODE" "$POLICY_VERSION")"
  curl -fsS -o /dev/null -X POST "$API_BASE/auth/solicitacoes" \
    -H "Content-Type: application/json" \
    -d "$payload"
done

# Autentica a conta mestre, aprova ambas e promove o admin local
master_payload="$(python3 -c 'import json,sys; print(json.dumps({"login":sys.argv[1],"senha":sys.argv[2]}))' \
  "$DEV_MASTER_LOGIN" "$DEV_MASTER_PASSWORD")"
curl -fsS -o /dev/null -c "$COOKIE_JAR" -X POST "$API_BASE/auth/sessao" \
  -H "Content-Type: application/json" \
  -d "$master_payload"

cookie_value() {
  local name="$1"
  awk -v n="$name" '$6 == n {print $7}' "$COOKIE_JAR" | tail -n 1
}

CSRF_ACCESS="$(cookie_value tb_csrf_access)"
CSRF_REFRESH="$(cookie_value tb_csrf_refresh)"

ACCOUNTS_JSON="$(curl -fsS -b "$COOKIE_JAR" "$API_BASE/admin/contas")"

approve_account() {
  local target_login="$1"
  local target_role="$2"
  local account_id
  account_id="$(printf '%s' "$ACCOUNTS_JSON" | python3 -c '
import json, sys
login = sys.argv[1]
for item in json.load(sys.stdin):
    if item["login"] == login:
        print(item["id"])
        break
' "$target_login")"
  if [[ -z "$account_id" ]]; then
    echo "seed-dev-accounts: conta $target_login não encontrada." >&2
    exit 1
  fi
  curl -fsS -o /dev/null -b "$COOKIE_JAR" -X POST "$API_BASE/admin/contas/$account_id" \
    -H "Content-Type: application/json" \
    -H "X-CSRF-TOKEN: $CSRF_ACCESS" \
    -d '{"acao":"aprovar"}'
  if [[ "$target_role" = "admin" ]]; then
    curl -fsS -o /dev/null -b "$COOKIE_JAR" -X POST "$API_BASE/admin/contas/$account_id" \
      -H "Content-Type: application/json" \
      -H "X-CSRF-TOKEN: $CSRF_ACCESS" \
      -d '{"acao":"papel","papel":"admin"}'
  fi
}

approve_account "$DEV_ADMIN_LOGIN" "admin"
approve_account "$DEV_PHARMACIST_LOGIN" "farmaceutico"

curl -fsS -o /dev/null -b "$COOKIE_JAR" -X POST "$API_BASE/auth/sair" \
  -H "Content-Type: application/json" \
  -H "X-CSRF-TOKEN: $CSRF_REFRESH" \
  -d '{}'

echo "Contas de desenvolvimento prontas ($DEV_ADMIN_LOGIN e $DEV_PHARMACIST_LOGIN na unidade $DEV_UNIT_CODE)."
