#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
action="${1:-}"
name="${2:-}"
slot="${3:-}"

# Pause every workspace whose inventory expiresAt date has passed.
# Usage: bash workspace.sh check-expiry
if [[ "$action" == "check-expiry" ]]; then
  python3 - <<'PYEOF' | while read -r expired_name expired_slot; do
import datetime, json, pathlib
inventory = pathlib.Path("workspaces/inventory.json")
entries = json.loads(inventory.read_text()) if inventory.exists() else {}
today = datetime.date.today().isoformat()
for name, row in sorted(entries.items()):
    if row.get("expiresAt") and row["expiresAt"] < today:
        print(name, row["slot"])
PYEOF
    echo "Pausing expired workspace $expired_name"
    bash "$0" pause "$expired_name" "$expired_slot" || true
  done
  exit 0
fi

if [[ ! "$name" =~ ^[a-z][a-z0-9-]{0,30}$ || ! "$slot" =~ ^[1-9][0-9]?$ ]]; then
  echo 'Usage: bash workspace.sh {up|stop|status|pause|resume|restart} USERNAME SLOT (1–99), or: bash workspace.sh check-expiry' >&2
  exit 2
fi

export VELVET_PORT="$((8100 + slot))"
export VELVET_SUBNET_PREFIX="172.30.$slot"
export VELVET_PASSWORD_FILE="$PWD/workspaces/$name.htpasswd"
compose=(docker compose --project-name "velvet-$name")

case "$action" in
  up)
    if [[ ! -f "$VELVET_PASSWORD_FILE" ]]; then
      install -d -m 0700 workspaces
      hash="$(openssl passwd -apr1)"
      (umask 077; printf '%s:%s\n' "$name" "$hash" > "$VELVET_PASSWORD_FILE")
      chmod 644 "$VELVET_PASSWORD_FILE"
    fi
    "${compose[@]}" up -d --build
    printf 'Workspace %s is available on the server at http://127.0.0.1:%s\n' "$name" "$VELVET_PORT"
    ;;
  pause) "${compose[@]}" pause ;;
  resume) "${compose[@]}" unpause ;;
  restart) "${compose[@]}" restart ;;
  stop) "${compose[@]}" stop ;;
  status) "${compose[@]}" ps ;;
  *) exit 2 ;;
esac
