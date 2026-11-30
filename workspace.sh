#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
action="${1:-}"
name="${2:-}"
slot="${3:-}"
if [[ ! "$name" =~ ^[a-z][a-z0-9-]{0,30}$ || ! "$slot" =~ ^[1-9][0-9]?$ ]]; then
  echo 'Usage: bash workspace.sh {up|stop|status|pause|resume|restart} USERNAME SLOT (1–99)' >&2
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
