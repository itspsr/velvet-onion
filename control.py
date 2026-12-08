"""Private workspace control API, exposed only through the authenticated gateway."""
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from passkeys import WorkspaceLock, IDLE

SOCKS = os.environ.get("VELVET_TOR_IP", "172.29.196.10") + ":9050"
BOOKMARKS = Path("/var/lib/velvet/bookmarks.json")
MAX_SYNC_BYTES = 128 * 1024
state = {"tor": "connecting", "checkedAt": None, "session": uuid.uuid4().hex}
sync_lock = threading.Lock()
ending = threading.Event()
lease_lock = threading.RLock()


def disconnect_viewers():
    try:
        pid = int((Path.home() / ".vnc-pid").read_text())
        if Path(f"/proc/{pid}/comm").read_text().strip() == "x11vnc":
            os.kill(pid, signal.SIGTERM)
    except (ValueError, OSError):
        pass


workspace = WorkspaceLock(disconnect_viewers)


def expire_leases():
    while True:
        with lease_lock:
            workspace.expire()
        time.sleep(1)


def monitor():
    verified = False
    while True:
        try:
            response = subprocess.check_output(
                ["curl", "--silent", "--fail", "--max-time", "12",
                 "--socks5-hostname", SOCKS, "https://check.torproject.org/api/ip"],
                timeout=14,
            )
            current = json.loads(response).get("IsTor") is True
        except (ValueError, OSError, subprocess.SubprocessError):
            current = False
        verified = verified or current
        status = "verified" if current else "lost" if verified else "connecting"
        now = int(time.time())
        state.update(tor=status, checkedAt=now)
        if current:
            state["lastVerifiedAt"] = now
        time.sleep(20)


class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(5)

    def log_message(self, *_args):
        pass

    def respond(self, code, value, cookie=None):
        data = json.dumps(value, separators=(",", ":")).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()
        self.wfile.write(data)

    def allowed(self):
        with lease_lock:
            return workspace.allowed(self.headers.get("Cookie"))

    def require_unlock(self):
        if self.allowed():
            return True
        self.respond(403, {"error": "Unlock the workspace with your passkey."})
        return False

    def do_GET(self):
        if self.path == "/api/status":
            with lease_lock:
                self.respond(200, {**state, "passkeyEnabled": workspace.enabled(),
                                   "enrolled": workspace.enrolled(), "unlocked": self.allowed(),
                                   "idleSeconds": IDLE})
        elif self.path == "/api/lease":
            self.respond(200 if self.allowed() else 403, {})
        elif self.path == "/api/bookmarks":
            if not self.require_unlock():
                return
            with sync_lock:
                value = json.loads(BOOKMARKS.read_text()) if BOOKMARKS.exists() else None
            self.respond(200, value)
        else:
            self.respond(404, {"error": "Unknown endpoint"})

    def do_POST(self):
        if self.path in ("/api/passkey/options", "/api/passkey/verify"):
            with lease_lock:
                try:
                    if self.path.endswith("/options"):
                        self.respond(200, workspace.options())
                    else:
                        size = int(self.headers.get("Content-Length", "0"))
                        if not 0 < size <= 64 * 1024:
                            raise ValueError("Invalid response size")
                        data = json.loads(self.rfile.read(size))
                        cookie = workspace.unlock(data)
                        self.respond(200, {"unlocked": True}, cookie)
                except Exception:
                    self.respond(400, {"error": "Passkey verification failed. Start a new attempt."})
            return
        if self.path in ("/api/lock", "/api/touch"):
            with lease_lock:
                if not self.require_unlock():
                    return
                if self.path == "/api/lock":
                    workspace.lock()
                else:
                    workspace.touch()
            self.respond(200, {})
            return
        if not self.require_unlock():
            return
        if self.path != "/api/reset":
            self.respond(404, {"error": "Unknown endpoint"})
            return
        with sync_lock:
            if not ending.is_set():
                ending.set()
                threading.Timer(0.5, os.kill, args=(1, signal.SIGTERM)).start()
        self.respond(202, {"previousSession": state["session"]})

    def do_PUT(self):
        if not self.require_unlock():
            return
        if self.path != "/api/bookmarks":
            self.respond(404, {"error": "Unknown endpoint"})
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= MAX_SYNC_BYTES:
                raise ValueError
            record = json.loads(self.rfile.read(size))
            if type(record["revision"]) is not int or record["revision"] < 0:
                raise ValueError
            for key, minimum, maximum in (
                ("salt", 24, 24), ("iv", 16, 16), ("ciphertext", 24, MAX_SYNC_BYTES),
            ):
                value = record[key]
                if not minimum <= len(value) <= maximum or not re.fullmatch(r"[A-Za-z0-9+/]+=*", value):
                    raise ValueError
            if set(record) != {"revision", "salt", "iv", "ciphertext"}:
                raise ValueError
        except (ValueError, KeyError, TypeError, TimeoutError):
            self.respond(400, {"error": "Invalid encrypted bookmark data"})
            return
        with sync_lock:
            previous = json.loads(BOOKMARKS.read_text()) if BOOKMARKS.exists() else None
            revision = previous["revision"] if previous else 0
            if record["revision"] != revision:
                self.respond(409, {"error": "Pull the latest bookmarks before uploading changes."})
                return
            record["revision"] += 1
            temp = BOOKMARKS.with_suffix(".tmp")
            temp.write_text(json.dumps(record))
            temp.replace(BOOKMARKS)
        self.respond(200, {"revision": record["revision"]})


if __name__ == "__main__":
    threading.Thread(target=monitor, daemon=True).start()
    threading.Thread(target=expire_leases, daemon=True).start()
    ThreadingHTTPServer(("", 6081), Handler).serve_forever()
