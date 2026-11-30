#!/bin/bash
set -euo pipefail
base=http://127.0.0.1:8080
for attempt in {1..30}; do
  if curl -fsS -u test:velvet-ci-only "$base/novnc/core/rfb.js" -o /dev/null; then
    break
  fi
  sleep 2
done
test "$(curl -s -o /dev/null -w '%{http_code}' "$base/api/status")" = 401
test "$(curl -s -o /dev/null -w '%{http_code}' -u test:velvet-ci-only -X POST \
  -H 'Origin: https://unauthorized.invalid' "$base/api/reset")" = 403
python3 - <<'PY'
import base64
import socket
with socket.create_connection(('127.0.0.1', 8080), timeout=30) as connection:
    password = base64.b64encode(b'test:velvet-ci-only').decode()
    connection.sendall((
        'GET /socket HTTP/1.1\r\nHost: 127.0.0.1:8080\r\n'
        'Origin: http://127.0.0.1:8080\r\nUpgrade: websocket\r\n'
        'Connection: Upgrade\r\nSec-WebSocket-Version: 13\r\nSec-WebSocket-Protocol: binary\r\n'
        'Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==\r\n'
        f'Authorization: Basic {password}\r\n\r\n'
    ).encode())
    stream = connection.makefile('rb')
    assert b' 101 ' in stream.readline()
    while (line := stream.readline()) and line != b'\r\n':
        pass
    assert line
    header = stream.read(2)
    assert len(header) == 2 and header[0] & 15 == 2
    assert stream.read(header[1] & 127).startswith(b'RFB ')
PY
docker compose stop tor
trap 'docker compose start tor' EXIT
if docker compose exec -T browser curl --noproxy '*' --silent --max-time 5 \
  --insecure https://1.1.1.1/ >/dev/null; then
  echo 'Browser container reached the internet directly.' >&2
  exit 1
fi

# Seed representative state in the live profile then require a different browser
# generation and an empty profile after the same endpoint the UI uses.
docker compose exec -T browser /opt/velvet-venv/bin/python - <<'PY'
from pathlib import Path
import sqlite3

home = Path.home()
downloads = home / "Downloads"
downloads.mkdir(exist_ok=True)
(downloads / "velvet-reset-check.txt").write_text("synthetic download")
session = home / "profile" / "sessionstore-backups"
session.mkdir(exist_ok=True)
(session / "velvet-reset-check.json").write_text('{"tabs":[{"url":"https://reset-check.invalid"}]}')
with sqlite3.connect(home / "profile" / "velvet-reset-cookies.sqlite", timeout=10) as db:
    db.execute("CREATE TABLE velvet_reset_check (value TEXT)")
    db.execute("INSERT INTO velvet_reset_check VALUES ('synthetic cookie')")
PY
old_session="$(curl -fsS -u test:velvet-ci-only -X POST -H "Origin: $base" "$base/api/reset" |
  python3 -c 'import json,sys; print(json.load(sys.stdin)["previousSession"])')"
new_session="$old_session"
for attempt in {1..30}; do
  if response="$(curl -fsS -u test:velvet-ci-only "$base/api/status" 2>/dev/null)"; then
    new_session="$(python3 -c 'import json,sys; print(json.load(sys.stdin)["session"])' <<<"$response")"
    [[ "$new_session" == "$old_session" ]] || break
  fi
  sleep 1
done
[[ "$new_session" != "$old_session" ]]
docker compose exec -T browser /opt/velvet-venv/bin/python - <<'PY'
from pathlib import Path
import sqlite3

home = Path.home()
assert not (home / "Downloads" / "velvet-reset-check.txt").exists()
assert not (home / "profile" / "sessionstore-backups" / "velvet-reset-check.json").exists()
cookies = home / "profile" / "velvet-reset-cookies.sqlite"
if cookies.exists():
    with sqlite3.connect(f"file:{cookies}?mode=ro", uri=True) as db:
        assert not db.execute("SELECT 1 FROM sqlite_master WHERE name = 'velvet_reset_check'").fetchone()
PY
