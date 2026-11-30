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
x11vnc -display "$DISPLAY" -localhost -rfbport 5900 -forever -shared -nopw -noxdamage -nosel -noprimary &
websockify --web /usr/share/novnc 6080 127.0.0.1:5900 &
python3 /opt/velvet/control.py &
firefox-esr --no-remote --profile "$profile" about:blank &
wait -n
