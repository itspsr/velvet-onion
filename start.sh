#!/bin/bash
set -euo pipefail
umask 077

find "$HOME" -mindepth 1 -delete
profile="$HOME/profile"
mkdir -p "$profile/chrome"
cp /opt/velvet/user.js "$profile/user.js"
cp /opt/velvet/userChrome.css "$profile/chrome/userChrome.css"

export XAUTHORITY="$HOME/.Xauthority"
touch "$XAUTHORITY"
xauth add "$DISPLAY" . "$(mcookie)"
Xvfb "$DISPLAY" -auth "$XAUTHORITY" -screen 0 1440x900x24 -nolisten tcp &
for attempt in {1..50}; do
  if xdpyinfo >/dev/null 2>&1; then
    break
  fi
  sleep 0.1
done
xdpyinfo >/dev/null

openbox &
(
  while true; do
    x11vnc -display "$DISPLAY" -localhost -rfbport 5900 -forever -shared -nopw -noxdamage -nosel -noprimary &
    vnc_pid=$!
    printf '%s\n' "$vnc_pid" > "$HOME/.vnc-pid"
    wait "$vnc_pid" || true
    sleep 0.2
  done
) &
websockify --web /usr/share/novnc 6080 127.0.0.1:5900 &
/opt/velvet-venv/bin/python /opt/velvet/control.py &
firefox-esr --no-remote --profile "$profile" about:blank &
wait -n
