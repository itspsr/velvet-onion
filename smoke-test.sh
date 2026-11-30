#!/bin/bash
set -euo pipefail

url="http://127.0.0.1:${VELVET_PORT:-8080}"
username="${1:?Usage: bash smoke-test.sh USERNAME}"
test "$(curl -s -o /dev/null -w '%{http_code}' "$url/")" = 401
curl --fail --silent --show-error --user "$username" "$url/novnc/core/rfb.js" >/dev/null
docker compose exec -T browser bash -s <<'INNER'
set -euo pipefail
result=$(curl --fail --silent --show-error --max-time 45 \
  --socks5-hostname "$VELVET_TOR_IP:9050" https://check.torproject.org/api/ip)
grep -Eq '"IsTor"[[:space:]]*:[[:space:]]*true' <<<"$result"
if curl --noproxy '*' --silent --max-time 5 --insecure https://1.1.1.1/ >/dev/null; then
  echo "The browser container reached an external IP directly." >&2
  exit 1
fi
INNER
echo "Authentication, noVNC asset, Tor egress, and direct HTTPS isolation checks passed."
