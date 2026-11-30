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
