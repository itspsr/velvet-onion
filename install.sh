#!/usr/bin/env bash
# Velvet Onion installer — interactive, or non-interactive via environment:
#   VELVET_INSTALL_USER, VELVET_INSTALL_PASSWORD, VELVET_PORT,
#   VELVET_PASSKEY_ORIGIN, VELVET_INSTALL_START=1|0, VELVET_INSTALL_FORCE=1
# Secrets are never echoed. Writes users.htpasswd and .env (chmod 600).
set -euo pipefail
umask 077
cd "$(dirname "$0")"

say() { printf '%s\n' "$*"; }
die() { printf 'Error: %s\n' "$*" >&2; exit 1; }

say "Velvet Onion installer (self-hosted Firefox + Tor remote browser)"
say "----------------------------------------------------------------"

# --- dependency checks -----------------------------------------------------
command -v docker >/dev/null 2>&1 || die "Docker not found. Install Docker Engine first: https://docs.docker.com/engine/install/"
if docker compose version >/dev/null 2>&1; then
  COMPOSE="docker compose"
elif command -v docker-compose >/dev/null 2>&1; then
  COMPOSE="docker-compose"
else
  die "Docker Compose not found (need 2.33.1+). See https://docs.docker.com/compose/install/"
fi
command -v openssl >/dev/null 2>&1 || die "OpenSSL not found. Install it (e.g. apt install openssl) and re-run."
docker info >/dev/null 2>&1 || say "Warning: cannot talk to the Docker daemon (not running, or no permission). Continuing; starting the stack may fail."
say "Found: $(docker --version 2>/dev/null || echo docker), $($COMPOSE version 2>/dev/null | head -1 || echo compose), $(openssl version)"

# --- existing install guard -------------------------------------------------
if { [ -f .env ] || [ -f users.htpasswd ]; } && [ "${VELVET_INSTALL_FORCE:-0}" != "1" ]; then
  if [ -t 0 ]; then
    printf '.env and/or users.htpasswd already exist. Overwrite? [y/N] '
    read -r reply
    case "$reply" in y|Y|yes|YES) ;; *) die "Aborted; existing files left untouched." ;; esac
  else
    die ".env and/or users.htpasswd already exist. Set VELVET_INSTALL_FORCE=1 to overwrite."
  fi
fi

# --- prompts (skipped when env vars are set) --------------------------------
USERNAME="${VELVET_INSTALL_USER:-}"
if [ -z "$USERNAME" ]; then
  printf 'Workspace username [velvet]: '
  read -r USERNAME
  USERNAME="${USERNAME:-velvet}"
fi
case "$USERNAME" in *[!A-Za-z0-9._-]*|'') die "Username may only contain letters, digits, dot, underscore, hyphen." ;; esac

PASSWORD="${VELVET_INSTALL_PASSWORD:-}"
if [ -z "$PASSWORD" ]; then
  while :; do
    printf 'Workspace password (hidden, min 12 chars): '
    read -rs PASSWORD; printf '\n'
    [ "${#PASSWORD}" -ge 12 ] || { say "Too short — use at least 12 characters."; continue; }
    printf 'Confirm password (hidden): '
    read -rs CONFIRM; printf '\n'
    [ "$PASSWORD" = "$CONFIRM" ] && break
    say "Passwords do not match; try again."
  done
else
  [ "${#PASSWORD}" -ge 12 ] || die "VELVET_INSTALL_PASSWORD must be at least 12 characters."
fi

PORT="${VELVET_PORT:-}"
if [ -z "$PORT" ] && [ -t 0 ]; then
  printf 'Loopback port [8080]: '
  read -r PORT
fi
PORT="${PORT:-8080}"
case "$PORT" in *[!0-9]*|'') die "Port must be a number." ;; esac
[ "$PORT" -ge 1024 ] && [ "$PORT" -le 65535 ] || die "Port must be between 1024 and 65535."

PASSKEY_ORIGIN="${VELVET_PASSKEY_ORIGIN:-}"
if [ -z "$PASSKEY_ORIGIN" ] && [ -t 0 ]; then
  printf 'HTTPS origin for passkeys (optional, e.g. https://workspace.example.org; blank = SSH tunnel only): '
  read -r PASSKEY_ORIGIN
fi
case "$PASSKEY_ORIGIN" in
  ''|https://*) ;;
  *) die "Passkey origin must start with https:// and have no trailing slash." ;;
esac
PASSKEY_ORIGIN="${PASSKEY_ORIGIN%/}"

# --- generate secrets --------------------------------------------------------
# Tor control password: random, stored only in .env (chmod 600).
CONTROL_PASSWORD="$(openssl rand -hex 24)"
CONTROL_HASH=""
if command -v tor >/dev/null 2>&1; then
  CONTROL_HASH="$(tor --hash-password "$CONTROL_PASSWORD" 2>/dev/null | tail -1 || true)"
fi
if [ -z "$CONTROL_HASH" ]; then
  # No local tor binary: derive the hash with the project's Tor image if it
  # can be built/pulled; otherwise leave a clear placeholder + instructions.
  say "Local 'tor' binary not found; trying the Docker Tor image to hash the control password..."
  if docker build -q -f Dockerfile.tor -t velvet-onion-tor:installer . >/dev/null 2>&1; then
    CONTROL_HASH="$(docker run --rm --entrypoint tor velvet-onion-tor:installer --hash-password "$CONTROL_PASSWORD" 2>/dev/null | tail -1 || true)"
  fi
fi
if [ -z "$CONTROL_HASH" ]; then
  say "Warning: could not generate the Tor control-password hash automatically."
  say "After first build, generate it with:"
  say "  docker compose exec tor tor --hash-password '<password from .env VELVET_TOR_CONTROL_PASSWORD>'"
  say "then set VELVET_TOR_CONTROL_PASSWORD_HASH in .env and restart. New Identity / circuit panel need it."
  CONTROL_HASH="REPLACE_WITH_HASHED_CONTROL_PASSWORD"
fi
ADMIN_PASSWORD="$(openssl rand -hex 24)"

# --- write users.htpasswd -----------------------------------------------------
# openssl passwd -apr1 reads the password from stdin with -stdin (no echo, not in argv).
HASH="$(printf '%s' "$PASSWORD" | openssl passwd -apr1 -stdin)"
printf '%s:%s\n' "$USERNAME" "$HASH" > users.htpasswd
chmod 644 users.htpasswd   # nginx worker must read it; it contains only a hash
unset PASSWORD CONFIRM HASH

# --- write .env ----------------------------------------------------------------
cat > .env <<EOF
# Velvet Onion configuration — generated by install.sh. Contains secrets:
# keep chmod 600, never commit (.gitignore covers .env and users.htpasswd).
VELVET_PORT=$PORT
VELVET_PASSKEY_ORIGIN=$PASSKEY_ORIGIN
VELVET_IDLE_SECONDS=900
VELVET_TOR_CONTROL_PASSWORD=$CONTROL_PASSWORD
VELVET_TOR_CONTROL_PASSWORD_HASH=$CONTROL_HASH
VELVET_ADMIN_PASSWORD=$ADMIN_PASSWORD
VELVET_BRIDGES=
VELVET_EXIT_COUNTRY=
VELVET_AUTO_WIPE_MINUTES=0
VELVET_DEMO_MODE=0
VELVET_AUDIO_EXPERIMENTAL=0
VELVET_WEBHOOK_URL=
VELVET_TELEGRAM_BOT_TOKEN=
VELVET_TELEGRAM_CHAT_ID=
EOF
chmod 600 .env
unset CONTROL_PASSWORD CONTROL_HASH ADMIN_PASSWORD
say "Wrote users.htpasswd (user: $USERNAME) and .env (chmod 600)."

# --- optionally start ------------------------------------------------------------
START="${VELVET_INSTALL_START:-}"
if [ -z "$START" ] && [ -t 0 ]; then
  printf 'Start Velvet Onion now with "%s up -d --build"? [Y/n] ' "$COMPOSE"
  read -r reply
  case "$reply" in n|N|no|NO) START=0 ;; *) START=1 ;; esac
fi
if [ "${START:-0}" = "1" ]; then
  say "Starting stack (first build + Tor bootstrap can take a few minutes)..."
  $COMPOSE up -d --build
else
  say "Not started. Start later with:  $COMPOSE up -d --build"
fi

say ""
say "Velvet Onion is configured."
say "  URL (on this host):  http://127.0.0.1:$PORT   (sign in as: $USERNAME)"
say "  From your laptop:    ssh -N -L $PORT:127.0.0.1:$PORT <user>@<this-server>"
say "                       then open http://127.0.0.1:$PORT"
say "  Tor progress:        $COMPOSE logs -f tor"
say "  Verify:              bash smoke-test.sh $USERNAME"
say ""
say "Keep the gateway on loopback or behind HTTPS. Never publish the Tor"
say "control port. Velvet Onion is not a replacement for Tor Browser."
