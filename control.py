"""Private workspace control API v0.5.0, exposed only through the gateway.

Guest view-only tokens are the one deliberate exception: /api/guest/validate
is reachable without gateway basic auth (see nginx.conf), tokens are stored
hashed with expiry, and the guest socket talks to a view-only VNC server.
"""
import json
import os
from pathlib import Path
import re
import shutil
import signal
import socket
import subprocess
import threading
import time
import uuid
from http.cookies import SimpleCookie, CookieError
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, urlsplit

import velvet_features as vf
from passkeys import WorkspaceLock, IDLE

TOR_IP = os.environ.get("VELVET_TOR_IP", "172.29.196.10")
SOCKS = TOR_IP + ":9050"
STATE_DIR = Path(os.environ.get("VELVET_STATE_DIR", "/var/lib/velvet"))
BOOKMARKS = STATE_DIR / "bookmarks.json"
SETTINGS_FILE = STATE_DIR / "settings.json"
ACTIVITY_FILE = STATE_DIR / "activity.jsonl"
GUESTS_FILE = STATE_DIR / "guests.json"
RECOVERY_FILE = STATE_DIR / "recovery.json"
TOTP_FILE = STATE_DIR / "totp.json"
MAX_SYNC_BYTES = 256 * 1024
DEMO = os.environ.get("VELVET_DEMO_MODE", "") in ("1", "true", "yes")
AUDIO = os.environ.get("VELVET_AUDIO_EXPERIMENTAL", "") in ("1", "true", "yes")
CONTROL_PASSWORD = os.environ.get("VELVET_TOR_CONTROL_PASSWORD", "")
_max_file = os.environ.get("VELVET_MAX_FILE_BYTES", "")
MAX_FILE_BYTES = int(_max_file) if _max_file.isdigit() and int(_max_file) > 0 \
    else (2 * 1024 * 1024 if DEMO else 25 * 1024 * 1024)
_auto = os.environ.get("VELVET_AUTO_WIPE_MINUTES", "")
AUTO_WIPE_MINUTES = int(_auto) if _auto.isdigit() else (10 if DEMO else 0)
STARTED = int(time.time())
AUTO_WIPE_AT = STARTED + AUTO_WIPE_MINUTES * 60 if AUTO_WIPE_MINUTES else None
HOME = Path.home()
FILE_DIRS = {"downloads": HOME / "Downloads", "uploads": HOME / "Uploads"}

state = {"tor": "connecting", "checkedAt": None, "lastVerifiedAt": None,
         "exitIp": None, "exitCountry": None, "bootstrap": None,
         "session": uuid.uuid4().hex}
sync_lock = threading.Lock()
ending = threading.Event()
lease_lock = threading.RLock()
clipboard_fallback = {"text": ""}
last_new_identity = {"at": 0.0}
failures = {"count": 0, "lastAlert": 0.0}
update_cache = {"at": 0, "value": None}
webhook_last = {}


def disconnect_viewers():
    for name in (".vnc-pid", ".vnc-guest-pid"):
        try:
            pid = int((HOME / name).read_text())
            if Path(f"/proc/{pid}/comm").read_text().strip() == "x11vnc":
                os.kill(pid, signal.SIGTERM)
        except (ValueError, OSError):
            pass


workspace = WorkspaceLock(disconnect_viewers)


# --- small storage helpers ---------------------------------------------------
def read_json(path, default):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return default


def write_json(path, value, mode=0o600):
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(value))
    try:
        temp.chmod(mode)
    except OSError:
        pass
    temp.replace(path)


def load_settings():
    stored = read_json(SETTINGS_FILE, {})
    try:
        return vf.validate_settings(stored if isinstance(stored, dict) else {})
    except ValueError:
        return dict(vf.DEFAULT_SETTINGS)


def log_activity(event, detail=""):
    """Capped JSONL activity log. Never log browsing URLs."""
    entry = {"at": int(time.time()), "event": event}
    if detail:
        entry["detail"] = str(detail)[:120]
    try:
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        lines = ACTIVITY_FILE.read_text().splitlines() if ACTIVITY_FILE.exists() else []
        lines = (lines + [json.dumps(entry)])[-500:]
        ACTIVITY_FILE.write_text("\n".join(lines) + "\n")
    except OSError:
        pass


def alert(message):
    """Webhook / Telegram alert, sent through Tor (browser has no direct
    egress). Throttled per message kind; best-effort only."""
    kind = message.split(":")[0]
    now = time.time()
    if now - webhook_last.get(kind, 0) < 60:
        return
    webhook_last[kind] = now
    targets = []
    webhook = os.environ.get("VELVET_WEBHOOK_URL", "")
    if webhook.startswith("https://"):
        targets.append((webhook, json.dumps(
            {"text": f"Velvet Onion: {message}", "event": kind}).encode()))
    token = os.environ.get("VELVET_TELEGRAM_BOT_TOKEN", "")
    chat = os.environ.get("VELVET_TELEGRAM_CHAT_ID", "")
    if token and chat:
        targets.append((
            f"https://api.telegram.org/bot{token}/sendMessage",
            json.dumps({"chat_id": chat,
                        "text": f"Velvet Onion: {message}"}).encode()))
    for url, payload in targets:
        try:
            subprocess.Popen(
                ["curl", "--silent", "--max-time", "15", "--socks5-hostname",
                 SOCKS, "-H", "Content-Type: application/json",
                 "--data-binary", "@-", url],
                stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL).communicate(payload, timeout=20)
        except (OSError, subprocess.SubprocessError):
            pass


def record_failure(kind):
    failures["count"] += 1
    log_activity("auth_failure", kind)
    if failures["count"] >= 3:
        alert(f"failed logins: {failures['count']} failed {kind} attempts")


def record_success(kind):
    failures["count"] = 0
    log_activity("auth_success", kind)


# --- Tor control ---------------------------------------------------------------
def tor_control(commands):
    """Run control commands; raise RuntimeError with a clear message."""
    if not CONTROL_PASSWORD:
        raise RuntimeError("not_configured")
    escaped = CONTROL_PASSWORD.replace("\\", "\\\\").replace('"', '\\"')
    replies = []
    with socket.create_connection((TOR_IP, 9051), timeout=5) as sock:
        stream = sock.makefile("rb")

        def send(line):
            sock.sendall((line + "\r\n").encode())
            lines = []
            while True:
                raw = stream.readline(8192)
                if not raw:
                    raise RuntimeError("Tor control connection closed")
                text = raw.decode(errors="replace").rstrip("\r\n")
                lines.append(text)
                if re.match(r"^[0-9]{3} ", text):
                    break
            if not lines[-1].startswith("250"):
                raise RuntimeError(f"Tor control rejected: {lines[-1][:120]}")
            return "\n".join(lines)

        send(f'AUTHENTICATE "{escaped}"')
        for command in commands:
            replies.append(send(command))
        try:
            send("QUIT")
        except RuntimeError:
            pass
    return replies


def tor_curl(args, timeout=18):
    return subprocess.check_output(
        ["curl", "--silent", "--max-time", str(timeout),
         "--socks5-hostname", SOCKS] + args, timeout=timeout + 4)


# --- background threads ----------------------------------------------------------
def expire_leases():
    while True:
        with lease_lock:
            workspace.expire()
        time.sleep(1)


def reset_session():
    with sync_lock:
        if not ending.is_set():
            ending.set()
            threading.Timer(0.5, os.kill, args=(1, signal.SIGTERM)).start()


def auto_wipe():
    if not AUTO_WIPE_AT:
        return
    while time.time() < AUTO_WIPE_AT:
        time.sleep(min(30, max(1, AUTO_WIPE_AT - time.time())))
    log_activity("auto_wipe")
    reset_session()


def monitor():
    verified = False
    country_for = None
    while True:
        current, exit_ip = False, None
        try:
            data = json.loads(tor_curl(
                ["--fail", "https://check.torproject.org/api/ip"], timeout=12))
            current = data.get("IsTor") is True
            exit_ip = data.get("IP")
        except (ValueError, OSError, subprocess.SubprocessError):
            pass
        was = state["tor"]
        verified = verified or current
        status = "verified" if current else "lost" if verified else "connecting"
        now = int(time.time())
        state.update(tor=status, checkedAt=now)
        if current:
            state["lastVerifiedAt"] = now
            state["exitIp"] = exit_ip
            if exit_ip and exit_ip != country_for:
                country_for = exit_ip
                try:
                    geo = json.loads(tor_curl(
                        ["--fail", f"https://ipapi.co/{exit_ip}/json/"],
                        timeout=10))
                    state["exitCountry"] = geo.get("country_code")
                except (ValueError, OSError, subprocess.SubprocessError):
                    state["exitCountry"] = None
        if CONTROL_PASSWORD:
            try:
                reply = tor_control(["GETINFO status/bootstrap-phase"])[0]
                state["bootstrap"] = vf.parse_bootstrap(reply)
            except (RuntimeError, OSError):
                state["bootstrap"] = None
        if was == "verified" and status == "lost":
            log_activity("tor_lost")
            alert("tor lost: Tor connection was lost")
        elif was == "lost" and status == "verified":
            log_activity("tor_recovered")
            alert("tor recovered: Tor connection verified again")
        time.sleep(20)


# --- guest tokens ------------------------------------------------------------------
def load_guests():
    now = int(time.time())
    guests = [g for g in read_json(GUESTS_FILE, [])
              if isinstance(g, dict) and g.get("expiresAt", 0) > now]
    return guests


def guest_valid(token):
    if not token:
        return False
    for guest in load_guests():
        if vf.verify_secret(token, guest.get("salt", ""), guest.get("hash", "")):
            return guest
    return False


def guest_cookie_token(header):
    cookies = SimpleCookie()
    try:
        cookies.load(header or "")
    except CookieError:
        return ""
    morsel = cookies.get("velvet_guest")
    return morsel.value if morsel else ""


class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(35)

    def log_message(self, *_args):
        pass

    # -- plumbing
    def respond(self, code, value, cookie=None):
        data = json.dumps(value, separators=(",", ":")).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()
        self.wfile.write(data)

    def respond_bytes(self, code, data, content_type, filename=None):
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        if filename:
            self.send_header(
                "Content-Disposition",
                f"attachment; filename*=UTF-8''{quote(filename)}")
        self.end_headers()
        self.wfile.write(data)

    def body_json(self, limit=128 * 1024):
        size = int(self.headers.get("Content-Length", "0") or 0)
        if size == 0:
            return {}
        if not 0 < size <= limit:
            raise ValueError("Invalid request size")
        data = json.loads(self.rfile.read(size))
        if not isinstance(data, dict):
            raise ValueError("Expected a JSON object")
        return data

    def allowed(self):
        with lease_lock:
            return workspace.allowed(self.headers.get("Cookie"))

    def require_unlock(self):
        if self.allowed():
            return True
        self.respond(403, {"error": "Unlock the workspace with your passkey."})
        return False

    def status_value(self):
        settings = load_settings()
        return {
            **state, "version": vf.VERSION, "demoMode": DEMO,
            "securityLevel": settings["securityLevel"],
            "searchEngine": settings["searchEngine"],
            "fingerprint": settings["fingerprint"],
            "autoWipeAt": AUTO_WIPE_AT,
            "passkeyEnabled": workspace.enabled(),
            "enrolled": workspace.enrolled(),
            "credentials": workspace.credential_count(),
            "unlocked": self.allowed(), "idleSeconds": IDLE,
            "audioExperimental": AUDIO,
            "torControlConfigured": bool(CONTROL_PASSWORD),
            "maxFileBytes": MAX_FILE_BYTES,
        }

    # -- GET
    def do_GET(self):
        parsed = urlsplit(self.path)
        path, query = parsed.path, parse_qs(parsed.query)
        try:
            if path == "/api/status":
                self.respond(200, self.status_value())
            elif path == "/api/lease":
                guest = guest_valid(guest_cookie_token(self.headers.get("Cookie")))
                ok = self.allowed() or bool(guest)
                self.respond(200 if ok else 403, {"guest": bool(guest)})
            elif path == "/api/guest/validate":
                guest = guest_valid((query.get("token") or [""])[0])
                if not guest:
                    record_failure("guest token")
                    self.respond(403, {"valid": False,
                                       "error": "Guest link is invalid or expired."})
                    return
                remaining = max(1, guest["expiresAt"] - int(time.time()))
                cookie = (f"velvet_guest={(query.get('token') or [''])[0]}; "
                          f"Path=/; HttpOnly; SameSite=Strict; Max-Age={remaining}")
                self.respond(200, {"valid": True, "viewOnly": True,
                                   "expiresAt": guest["expiresAt"]}, cookie)
            elif path == "/api/bookmarks":
                if DEMO:
                    self.respond(403, {"error": "Bookmark sync is disabled in demo mode."})
                elif self.require_unlock():
                    with sync_lock:
                        value = read_json(BOOKMARKS, None)
                    self.respond(200, value)
            elif path == "/api/circuit":
                if self.require_unlock():
                    self.respond(200, {
                        "tor": state["tor"], "exitIp": state["exitIp"],
                        "exitCountry": state["exitCountry"],
                        "bootstrap": state["bootstrap"],
                        "checkedAt": state["checkedAt"],
                        "lastVerifiedAt": state["lastVerifiedAt"],
                        "controlConfigured": bool(CONTROL_PASSWORD)})
            elif path == "/api/settings":
                if self.require_unlock():
                    self.respond(200, load_settings())
            elif path == "/api/leak-test":
                if self.require_unlock():
                    self.leak_test()
            elif path == "/api/clipboard":
                if self.require_unlock():
                    self.respond(200, {"text": self.clipboard_get()})
            elif path == "/api/files":
                if self.require_unlock():
                    self.list_files()
            elif path == "/api/files/download":
                if self.require_unlock():
                    self.download_file(query)
            elif path == "/api/activity":
                if self.require_unlock():
                    lines = (ACTIVITY_FILE.read_text().splitlines()
                             if ACTIVITY_FILE.exists() else [])
                    entries = []
                    for line in lines[-200:]:
                        try:
                            entries.append(json.loads(line))
                        except ValueError:
                            pass
                    for entry in entries:
                        entry.setdefault("type", entry.get("event", "event"))
                    self.respond(200, {"activity": entries, "events": entries,
                                       "failedAttempts": failures["count"]})
            elif path == "/api/update-check":
                if self.require_unlock():
                    self.update_check()
            else:
                self.respond(404, {"error": "Unknown endpoint"})
        except (ValueError, OSError, subprocess.SubprocessError) as exc:
            self.respond(400, {"error": str(exc)[:200] or "Request failed"})

    # -- POST
    def do_POST(self):
        path = urlsplit(self.path).path
        query = parse_qs(urlsplit(self.path).query)
        try:
            if path in ("/api/passkey/options", "/api/passkey/verify"):
                self.passkey(path)
            elif path in ("/api/lock", "/api/touch"):
                with lease_lock:
                    if not self.require_unlock():
                        return
                    workspace.lock() if path == "/api/lock" else workspace.touch()
                self.respond(200, {})
            elif path == "/api/recovery/verify":
                self.recovery_verify()
            elif path == "/api/totp/verify":
                self.totp_verify()
            elif path == "/api/guest/create":
                self.guest_create()
            elif not self.require_unlock():
                return
            elif path == "/api/reset":
                log_activity("reset")
                reset_session()
                self.respond(202, {"previousSession": state["session"]})
            elif path == "/api/panic":
                for target in (BOOKMARKS, SETTINGS_FILE, ACTIVITY_FILE,
                               GUESTS_FILE):
                    try:
                        target.unlink()
                    except OSError:
                        pass
                clipboard_fallback["text"] = ""
                reset_session()
                self.respond(202, {"previousSession": state["session"],
                                   "wiped": ["bookmarks", "settings",
                                             "activity", "guest tokens"]})
            elif path == "/api/new-identity":
                self.new_identity()
            elif path == "/api/settings":
                settings = vf.validate_settings(self.body_json(), load_settings())
                write_json(SETTINGS_FILE, settings)
                log_activity("settings_changed", settings["securityLevel"])
                self.respond(200, {**settings, "appliesOnNextSession": True})
            elif path == "/api/onion-location":
                self.onion_location()
            elif path == "/api/clipboard":
                text = self.body_json(128 * 1024).get("text", "")
                if not isinstance(text, str) or len(text) > 100000:
                    raise ValueError("text must be a string up to 100000 characters")
                self.clipboard_set(text)
                self.respond(200, {"ok": True})
            elif path == "/api/files/upload":
                self.upload_file(query)
            elif path == "/api/files/delete":
                self.delete_file()
            elif path == "/api/screenshot":
                self.screenshot()
            elif path == "/api/recovery/generate":
                codes = vf.new_recovery_codes(10)
                stored = []
                for code in codes:
                    salt, digest = vf.hash_secret(vf.normalize_recovery_code(code))
                    stored.append({"salt": salt, "hash": digest})
                write_json(RECOVERY_FILE, {"codes": stored})
                log_activity("recovery_generated")
                self.respond(200, {"codes": codes,
                                   "note": "Shown once. Each code works once."})
            elif path == "/api/totp/setup":
                secret = vf.totp_secret()
                write_json(TOTP_FILE, {"secret": secret, "lastCounter": -1})
                log_activity("totp_setup")
                self.respond(200, {"secret": secret,
                                   "otpauth": vf.otpauth_url(secret)})
            else:
                self.respond(404, {"error": "Unknown endpoint"})
        except ValueError as exc:
            self.respond(400, {"error": str(exc)[:200] or "Request failed"})
        except (OSError, subprocess.SubprocessError):
            self.respond(502, {"error": "The workspace could not complete that."})

    def do_PUT(self):
        if urlsplit(self.path).path != "/api/bookmarks":
            self.respond(404, {"error": "Unknown endpoint"})
            return
        if DEMO:
            self.respond(403, {"error": "Bookmark sync is disabled in demo mode."})
            return
        if not self.require_unlock():
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= MAX_SYNC_BYTES:
                raise ValueError
            record = json.loads(self.rfile.read(size))
            if type(record["revision"]) is not int or record["revision"] < 0:
                raise ValueError
            for key, minimum, maximum in (
                    ("salt", 24, 24), ("iv", 16, 16),
                    ("ciphertext", 24, MAX_SYNC_BYTES)):
                value = record[key]
                if not minimum <= len(value) <= maximum or not re.fullmatch(
                        r"[A-Za-z0-9+/]+=*", value):
                    raise ValueError
            if set(record) != {"revision", "salt", "iv", "ciphertext"}:
                raise ValueError
        except (ValueError, KeyError, TypeError, TimeoutError):
            self.respond(400, {"error": "Invalid encrypted bookmark data"})
            return
        with sync_lock:
            previous = read_json(BOOKMARKS, None)
            revision = previous["revision"] if previous else 0
            if record["revision"] != revision:
                self.respond(409, {"error": "Pull the latest bookmarks before uploading changes."})
                return
            record["revision"] += 1
            write_json(BOOKMARKS, record)
        self.respond(200, {"revision": record["revision"]})

    # -- feature handlers
    def passkey(self, path):
        with lease_lock:
            try:
                if path.endswith("/options"):
                    purpose = self.body_json().get("purpose", "auth")
                    if purpose == "add" and not self.allowed():
                        self.respond(403, {"error": "Unlock before adding a passkey."})
                        return
                    self.respond(200, workspace.options(
                        "add" if purpose == "add" else "auth"))
                else:
                    if workspace.pending_purpose() == "add" and not self.allowed():
                        self.respond(403, {"error": "Unlock before adding a passkey."})
                        return
                    size = int(self.headers.get("Content-Length", "0"))
                    if not 0 < size <= 64 * 1024:
                        raise ValueError("Invalid response size")
                    data = json.loads(self.rfile.read(size))
                    cookie = workspace.unlock(data)
                    record_success("passkey")
                    self.respond(200, {"unlocked": True}, cookie)
            except Exception:
                record_failure("passkey")
                self.respond(400, {"error": "Passkey verification failed. Start a new attempt."})

    def recovery_verify(self):
        code = vf.normalize_recovery_code(self.body_json().get("code", ""))
        stored = read_json(RECOVERY_FILE, {}).get("codes", [])
        for index, entry in enumerate(stored):
            if vf.verify_secret(code, entry.get("salt", ""), entry.get("hash", "")):
                del stored[index]
                write_json(RECOVERY_FILE, {"codes": stored})
                record_success("recovery code")
                with lease_lock:
                    cookie = workspace.grant()
                self.respond(200, {"unlocked": True,
                                   "remaining": len(stored)}, cookie)
                return
        record_failure("recovery code")
        self.respond(403, {"error": "That recovery code is not valid."})

    def totp_verify(self):
        record = read_json(TOTP_FILE, {})
        if not record.get("secret"):
            self.respond(400, {"error": "TOTP is not set up for this workspace."})
            return
        counter = vf.verify_totp(record["secret"],
                                 str(self.body_json().get("code", "")),
                                 last_counter=record.get("lastCounter", -1))
        if counter is None:
            record_failure("totp")
            self.respond(403, {"error": "That code is not valid."})
            return
        record["lastCounter"] = counter
        write_json(TOTP_FILE, record)
        record_success("totp")
        with lease_lock:
            cookie = workspace.grant()
        self.respond(200, {"unlocked": True}, cookie)

    def guest_create(self):
        if DEMO:
            self.respond(403, {"error": "Guest links are disabled in demo mode."})
            return
        if not workspace.enabled():
            self.respond(403, {"error": "Enable a passkey (VELVET_PASSKEY_ORIGIN) "
                                        "before creating guest links."})
            return
        if not self.require_unlock():
            return
        minutes = self.body_json().get("minutes", 60)
        if type(minutes) is not int or not 1 <= minutes <= 1440:
            raise ValueError("minutes must be between 1 and 1440")
        token = vf.new_token()
        salt, digest = vf.hash_secret(token)
        expires = int(time.time()) + minutes * 60
        guests = load_guests() + [{"salt": salt, "hash": digest,
                                   "expiresAt": expires}]
        write_json(GUESTS_FILE, guests)
        log_activity("guest_created", f"{minutes} minutes")
        self.respond(200, {"token": token, "expiresAt": expires,
                           "viewOnly": True})

    def new_identity(self):
        wait = 10 - (time.time() - last_new_identity["at"])
        if wait > 0:
            self.respond(429, {"error": f"Wait {int(wait) + 1}s before a new identity."})
            return
        try:
            tor_control(["SIGNAL NEWNYM"])
        except RuntimeError as exc:
            if str(exc) == "not_configured":
                self.respond(503, {
                    "error": "Tor control is not configured. Set "
                             "VELVET_TOR_CONTROL_PASSWORD_HASH on the tor "
                             "service and VELVET_TOR_CONTROL_PASSWORD on the "
                             "browser service (see README).",
                    "code": "tor_control_not_configured"})
            else:
                self.respond(502, {"error": str(exc)[:200]})
            return
        except OSError:
            self.respond(502, {"error": "Could not reach the Tor control port."})
            return
        last_new_identity["at"] = time.time()
        log_activity("new_identity")
        self.respond(200, {"ok": True, "note": "New Tor circuits requested. "
                           "Clear site cookies/session in the browser for a "
                           "full identity change."})

    def onion_location(self):
        url = self.body_json().get("url", "")
        parsed = urlsplit(url if isinstance(url, str) else "")
        if (parsed.scheme not in ("http", "https") or not parsed.hostname
                or parsed.username or parsed.password
                or parsed.hostname in ("localhost",)
                or parsed.hostname.endswith((".local", ".internal"))):
            raise ValueError("Provide a public http(s) URL without credentials")
        try:
            headers = tor_curl(["--head", "--max-time", "15", url],
                               timeout=17).decode(errors="replace")
        except (OSError, subprocess.SubprocessError):
            headers = tor_curl(["-D", "-", "-o", "/dev/null",
                                "--max-time", "15", url],
                               timeout=17).decode(errors="replace")
        match = re.search(r"(?im)^onion-location:\s*(\S+)\s*$", headers)
        value = match.group(1) if match else None
        if value and not urlsplit(value).hostname.endswith(".onion"):
            value = None
        self.respond(200, {"url": url, "onionLocation": value})

    def leak_test(self):
        direct_blocked = True
        try:
            subprocess.check_output(
                ["curl", "--silent", "--fail", "--noproxy", "*",
                 "--max-time", "3", "https://check.torproject.org/api/ip"],
                timeout=5)
            direct_blocked = False
        except (OSError, subprocess.SubprocessError):
            pass
        self.respond(200, {
            "torVerified": state["tor"] == "verified",
            "exitIp": state["exitIp"], "exitCountry": state["exitCountry"],
            "dnsViaTor": True, "webRtcDisabled": True,
            "directEgressBlocked": direct_blocked,
            "checkedAt": state["checkedAt"],
            "notes": [
                "DNS is locked to the Tor SOCKS proxy (UseProxyForDNS policy).",
                "WebRTC is disabled by policy (media.peerconnection.enabled).",
                "Direct (non-Tor) egress from the browser container was "
                + ("blocked." if direct_blocked else "NOT blocked — investigate."),
                "IPv6 and browser fingerprinting are not measured by this "
                "server-side test; use the fingerprint toggle and an external "
                "checker inside the browser for those."]})

    def clipboard_get(self):
        if shutil.which("xclip"):
            try:
                return subprocess.check_output(
                    ["xclip", "-selection", "clipboard", "-o"],
                    timeout=3).decode(errors="replace")[:100000]
            except (OSError, subprocess.SubprocessError):
                pass
        return clipboard_fallback["text"]

    def clipboard_set(self, text):
        clipboard_fallback["text"] = text
        if shutil.which("xclip"):
            try:
                subprocess.run(["xclip", "-selection", "clipboard", "-i"],
                               input=text.encode(), timeout=3, check=False)
            except (OSError, subprocess.SubprocessError):
                pass

    def file_target(self, name, folder):
        safe = vf.safe_filename(name or "")
        if safe is None or folder not in FILE_DIRS:
            raise ValueError("Invalid file name or folder")
        base = FILE_DIRS[folder]
        base.mkdir(parents=True, exist_ok=True)
        target = (base / safe).resolve()
        if target.parent != base.resolve():
            raise ValueError("Invalid file name")
        return target

    def list_files(self):
        files = []
        for folder, base in FILE_DIRS.items():
            base.mkdir(parents=True, exist_ok=True)
            for entry in sorted(base.iterdir()):
                if entry.is_file() and not entry.is_symlink():
                    stat = entry.stat()
                    files.append({"name": entry.name, "dir": folder,
                                  "size": stat.st_size,
                                  "modifiedAt": int(stat.st_mtime),
                                  "modified": int(stat.st_mtime)})
        self.respond(200, {"files": files, "maxFileBytes": MAX_FILE_BYTES})

    def upload_file(self, query):
        name = (query.get("name") or [""])[0]
        folder = (query.get("dir") or ["uploads"])[0]
        target = self.file_target(name, folder)
        size = int(self.headers.get("Content-Length", "0") or 0)
        if size <= 0:
            raise ValueError("Empty upload")
        if size > MAX_FILE_BYTES:
            self.respond(413, {"error": f"File exceeds the {MAX_FILE_BYTES} byte limit."})
            return
        temp = target.with_name(target.name + ".part")
        remaining = size
        with open(temp, "wb") as handle:
            while remaining:
                chunk = self.rfile.read(min(65536, remaining))
                if not chunk:
                    break
                handle.write(chunk)
                remaining -= len(chunk)
        if remaining:
            temp.unlink(missing_ok=True)
            raise ValueError("Upload was interrupted")
        temp.replace(target)
        log_activity("file_upload", f"{folder}/{target.name}")
        self.respond(200, {"name": target.name, "dir": folder, "size": size})

    def download_file(self, query):
        target = self.file_target((query.get("name") or [""])[0],
                                  (query.get("dir") or ["downloads"])[0])
        if not target.is_file() or target.is_symlink():
            self.respond(404, {"error": "File not found"})
            return
        data = target.read_bytes()
        self.respond_bytes(200, data, "application/octet-stream", target.name)

    def delete_file(self):
        data = self.body_json()
        target = self.file_target(data.get("name", ""),
                                  data.get("dir", "downloads"))
        if not target.is_file() or target.is_symlink():
            self.respond(404, {"error": "File not found"})
            return
        target.unlink()
        log_activity("file_delete", target.name)
        self.respond(200, {"deleted": target.name})

    def screenshot(self):
        target = Path("/tmp/velvet-screenshot.png")
        command = None
        if shutil.which("scrot"):
            command = ["scrot", "-o", str(target)]
        elif shutil.which("import"):
            command = ["import", "-window", "root", str(target)]
        if not command:
            self.respond(501, {"error": "Screenshot tool (scrot) is not installed in this image."})
            return
        subprocess.run(command, timeout=10, check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.respond_bytes(200, target.read_bytes(), "image/png",
                           "velvet-screenshot.png")

    def update_check(self):
        now = int(time.time())
        if update_cache["value"] and now - update_cache["at"] < 3600:
            self.respond(200, update_cache["value"])
            return
        repo = os.environ.get("VELVET_UPDATE_REPO", "itspsr/velvet-onion")
        value = {"current": vf.VERSION, "latest": None,
                 "updateAvailable": None, "checkedAt": now}
        try:
            data = json.loads(tor_curl(
                ["--fail", "-H", "Accept: application/vnd.github+json",
                 f"https://api.github.com/repos/{repo}/releases/latest"],
                timeout=15))
            value["latest"] = data.get("tag_name")
            value["updateAvailable"] = vf.version_newer(value["latest"])
            value["releaseUrl"] = data.get("html_url")
            value["url"] = data.get("html_url")
        except (ValueError, OSError, subprocess.SubprocessError):
            value["error"] = "Could not reach GitHub through Tor."
        update_cache.update(at=now, value=value)
        self.respond(200, value)


if __name__ == "__main__":
    for folder in FILE_DIRS.values():
        folder.mkdir(parents=True, exist_ok=True)
    threading.Thread(target=monitor, daemon=True).start()
    threading.Thread(target=expire_leases, daemon=True).start()
    threading.Thread(target=auto_wipe, daemon=True).start()
    ThreadingHTTPServer(("", 6081), Handler).serve_forever()
