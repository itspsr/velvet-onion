#!/bin/sh
# Generate torrc from environment (v0.5.0). Mirrors velvet_features.generate_torrc.
#   VELVET_PREFIX                       subnet prefix, default 172.29.196
#   VELVET_TOR_CONTROL_PASSWORD_HASH    `tor --hash-password` output (16:...)
#   VELVET_EXIT_COUNTRY                 2-letter code, e.g. de
#   VELVET_BRIDGES                      bridge lines, newline or ; separated
#   VELVET_BRIDGES_FILE                 file with one bridge line per line
#   VELVET_SNOWFLAKE_BIN                path to snowflake-client if installed
set -eu
prefix="${VELVET_PREFIX:-172.29.196}"
out=/tmp/velvet-torrc
{
  echo "ClientOnly 1"
  echo "DataDirectory /var/lib/tor"
  echo "SocksPort ${prefix}.10:9050"
  echo "SocksPolicy accept ${prefix}.11/32"
  echo "SocksPolicy reject *"
  echo "SafeSocks 1"
  echo "Log notice stdout"
} > "$out"

if [ -n "${VELVET_TOR_CONTROL_PASSWORD_HASH:-}" ]; then
  case "$VELVET_TOR_CONTROL_PASSWORD_HASH" in
    16:[0-9A-Fa-f]*)
      # Control port binds to the isolated-network Tor IP only.
      echo "ControlPort ${prefix}.10:9051" >> "$out"
      echo "HashedControlPassword ${VELVET_TOR_CONTROL_PASSWORD_HASH}" >> "$out"
      ;;
    *) echo "VELVET_TOR_CONTROL_PASSWORD_HASH must be a tor --hash-password value" >&2; exit 1 ;;
  esac
fi

if [ -n "${VELVET_EXIT_COUNTRY:-}" ]; then
  country=$(printf '%s' "$VELVET_EXIT_COUNTRY" | tr 'A-Z' 'a-z')
  case "$country" in
    [a-z][a-z]) echo "ExitNodes {${country}}" >> "$out"; echo "StrictNodes 0" >> "$out" ;;
    *) echo "VELVET_EXIT_COUNTRY must be a 2-letter code" >&2; exit 1 ;;
  esac
fi

bridges_file=$(mktemp)
trap 'rm -f "$bridges_file"' EXIT
if [ -n "${VELVET_BRIDGES_FILE:-}" ] && [ -f "$VELVET_BRIDGES_FILE" ]; then
  cat "$VELVET_BRIDGES_FILE" >> "$bridges_file"
fi
if [ -n "${VELVET_BRIDGES:-}" ]; then
  printf '%s\n' "$VELVET_BRIDGES" | tr ';' '\n' >> "$bridges_file"
fi

valid=$(mktemp)
trap 'rm -f "$bridges_file" "$valid"' EXIT
while IFS= read -r line || [ -n "$line" ]; do
  # Trim leading/trailing spaces; reject anything with shell/control chars.
  line=$(printf '%s' "$line" | sed 's/^ *//; s/ *$//')
  [ -n "$line" ] || continue
  case "$line" in
    obfs4\ *|snowflake\ *|meek_lite\ *|webtunnel\ *)
      case "$line" in *[!A-Za-z0-9.:/=_+@\ -]*) echo "Skipping invalid bridge line" >&2; continue ;; esac
      echo "$line" >> "$valid" ;;
    *:*)
      case "$line" in *[!0-9A-Fa-f.:[\]\ ]*) echo "Skipping invalid bridge line" >&2; continue ;; esac
      echo "$line" >> "$valid" ;;
    *) echo "Skipping invalid bridge line" >&2 ;;
  esac
done < "$bridges_file"

if [ -s "$valid" ]; then
  echo "UseBridges 1" >> "$out"
  if grep -q '^obfs4 ' "$valid"; then
    echo "ClientTransportPlugin obfs4 exec /usr/bin/obfs4proxy" >> "$out"
  fi
  if grep -q '^snowflake ' "$valid"; then
    if [ -n "${VELVET_SNOWFLAKE_BIN:-}" ] && [ -x "$VELVET_SNOWFLAKE_BIN" ]; then
      echo "ClientTransportPlugin snowflake exec ${VELVET_SNOWFLAKE_BIN}" >> "$out"
    else
      echo "Snowflake bridge set but VELVET_SNOWFLAKE_BIN is not an executable; snowflake bridges will fail" >&2
    fi
  fi
  sed 's/^/Bridge /' "$valid" >> "$out"
fi

exec tor -f "$out"
