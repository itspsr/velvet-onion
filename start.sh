#!/bin/bash
set -euo pipefail
umask 077

find "$HOME" -mindepth 1 -delete
profile="$HOME/profile"
mkdir -p "$profile/chrome" "$HOME/Downloads" "$HOME/Uploads"
cp /opt/velvet/user.js "$profile/user.js"
cp /opt/velvet/userChrome.css "$profile/chrome/userChrome.css"

# Append persisted settings (security level, fingerprint, search engine).
python3 - "$profile/user.js" <<'PYEOF' || true
import json, sys
sys.path.insert(0, "/opt/velvet")
try:
    import velvet_features as vf
    try:
        stored = json.load(open("/var/lib/velvet/settings.json"))
    except Exception:
        stored = {}
    settings = vf.validate_settings(stored if isinstance(stored, dict) else {})
    with open(sys.argv[1], "a") as handle:
        handle.write("\n// Velvet Onion settings (applies at session start)\n")
        handle.write("\n".join(vf.settings_prefs(settings)) + "\n")
except Exception as exc:
    print(f"settings prefs skipped: {exc}", file=sys.stderr)
PYEOF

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
# Guest view-only VNC: input is refused by x11vnc itself, not just the UI.
(
  while true; do
    x11vnc -display "$DISPLAY" -localhost -rfbport 5901 -forever -shared -nopw -noxdamage -nosel -noprimary -viewonly &
    guest_pid=$!
    printf '%s\n' "$guest_pid" > "$HOME/.vnc-guest-pid"
    wait "$guest_pid" || true
    sleep 0.2
  done
) &
websockify --web /usr/share/novnc 6080 127.0.0.1:5900 &
websockify 6082 127.0.0.1:5901 &
/opt/velvet-venv/bin/python /opt/velvet/control.py &
firefox-esr --no-remote --profile "$profile" about:blank &
wait -n
