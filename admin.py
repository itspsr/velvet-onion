"""Loopback-only administrator interface. Keep it outside containers."""
import base64
import hmac
import html
import json
import os
import re
import secrets
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs

ROOT = Path(__file__).resolve().parent
INVENTORY = ROOT / "workspaces" / "inventory.json"
PORT = int(os.environ.get("VELVET_ADMIN_PORT", "8099"))
HOST = f"127.0.0.1:{PORT}"
TOKEN = os.environ.get("VELVET_ADMIN_PASSWORD", "")
CSRF = secrets.token_urlsafe(32)
GUARD = threading.Lock()
jobs = {}
ACTIONS = ("up", "pause", "resume", "restart")


def inventory():
    return json.loads(INVENTORY.read_text()) if INVENTORY.exists() else {}


def launch(name, action, row):
    environment = {
        **os.environ,
        "VELVET_CPUS": str(row["cpu"]),
        "VELVET_MEMORY": f'{row["ram"]}m',
        "VELVET_STORAGE_BYTES": str(row["storage"] * 1024 * 1024),
        "VELVET_PASSKEY_ORIGIN": row.get("origin", ""),
    }
    try:
        result = subprocess.run(
            ["bash", str(ROOT / "workspace.sh"), action, name, str(row["slot"])],
            env=environment, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, timeout=900, check=False,
        )
        message = f"{action} completed" if result.returncode == 0 else f"{action} failed (exit {result.returncode})"
    except (OSError, subprocess.TimeoutExpired):
        message = f"{action} could not complete"
    with GUARD:
        jobs[name] = message


class Dashboard(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(5)

    def log_message(self, *_args):
        pass

    def authorize(self):
        if self.headers.get("Host") != HOST:
            self.send_error(400)
            return False
        value = self.headers.get("Authorization", "")
        expected = "Basic " + base64.b64encode(f"admin:{TOKEN}".encode()).decode()
        if hmac.compare_digest(value.encode(), expected.encode()):
            return True
        self.send_response(401)
        self.send_header("WWW-Authenticate", 'Basic realm="Velvet Onion administrator"')
        self.end_headers()
        return False

    def do_GET(self):
        if not self.authorize():
            return
        if self.path != "/":
            self.send_error(404)
            return
        with GUARD:
            rows = "".join(
                f"<tr><th>{html.escape(name)}</th><td>{8100 + row['slot']}</td>"
                f"<td>{row['cpu']} CPU / {row['ram']} MiB RAM / {row['storage']} MiB profile</td>"
                f"<td>{html.escape(jobs.get(name, 'Use a control to manage this deployment'))}</td>"
                "<td><form method=post>"
                f"<input type=hidden name=csrf value='{CSRF}'>"
                f"<input type=hidden name=name value='{html.escape(name)}'>"
                + "".join(f"<button name=action value='{action}'>{label}</button> " for action, label
                          in zip(ACTIONS, ("Provision", "Pause", "Resume", "Restart")))
                + "</form></td></tr>" for name, row in sorted(inventory().items())
            )
        page = f"""<!doctype html><html lang=en><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1">
<title>Velvet Onion workspace administration</title>
<h1>Velvet Onion workspaces</h1>
<table><thead><tr><th>User</th><th>Port</th><th>Browser limits</th><th>Last operation</th><th>Controls</th></tr></thead>
<tbody>{rows}</tbody></table>
<h2>Register a workspace</h2>
<p>First create its password file with the command in the README. Refresh to check provisioning progress.</p>
<form method=post><input type=hidden name=csrf value='{CSRF}'>
<p><label>Username <input name=name required pattern="[a-z][a-z0-9-]{{0,30}}"></label></p>
<p><label>Slot <input name=slot type=number min=1 max=99 required></label></p>
<p><label>CPU cores <input name=cpu type=number min=1 max=16 value=2 required></label></p>
<p><label>RAM (MiB) <input name=ram type=number min=512 max=32768 value=2048 required></label></p>
<p><label>Temporary browser profile (MiB) <input name=storage type=number min=128 max=16384 value=1024 required></label></p>
<p><label>Passkey HTTPS origin (optional) <input name=origin type=url placeholder="https://alice.example.org"></label></p>
<button name=action value=register>Register</button></form></html>"""
        encoded = page.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", "default-src 'none'; form-action 'self'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(encoded)

    def do_POST(self):
        if not self.authorize():
            return
        try:
            if self.path != "/" or self.headers.get("Origin") != f"http://{HOST}":
                raise ValueError("Invalid request origin")
            length = int(self.headers.get("Content-Length", 0))
            if not 0 < length <= 2048:
                raise ValueError("Invalid form length")
            form = {key: values[0] for key, values in parse_qs(
                self.rfile.read(length).decode(), max_num_fields=8).items()}
            name, action = form["name"], form["action"]
            if not hmac.compare_digest(form.get("csrf", "").encode(), CSRF.encode()):
                raise ValueError("Invalid request token")
            if not re.fullmatch(r"[a-z][a-z0-9-]{0,30}", name):
                raise ValueError("Invalid workspace name")
            with GUARD:
                entries = inventory()
                if action == "register":
                    row = {key: int(form[key]) for key in ("slot", "cpu", "ram", "storage")}
                    row["origin"] = form.get("origin", "")
                    if row["origin"] and not re.fullmatch(r"https://[A-Za-z0-9.-]+(?::[0-9]{1,5})?", row["origin"]):
                        raise ValueError("Use an HTTPS origin without a path")
                    for key, lower, upper in (("slot", 1, 99), ("cpu", 1, 16), ("ram", 512, 32768), ("storage", 128, 16384)):
                        if not lower <= row[key] <= upper:
                            raise ValueError(f"Invalid {key}")
                    if name in entries or any(item["slot"] == row["slot"] for item in entries.values()):
                        raise ValueError("Username and slot must be unique")
                    entries[name] = row
                    INVENTORY.parent.mkdir(mode=0o700, exist_ok=True)
                    temp = INVENTORY.with_suffix(".tmp")
                    temp.write_text(json.dumps(entries, indent=2))
                    temp.replace(INVENTORY)
                elif action in ACTIONS and name in entries:
                    if jobs.get(name) == "Working…":
                        raise ValueError("A command is already running for this workspace")
                    if action == "up" and not (INVENTORY.parent / f"{name}.htpasswd").is_file():
                        raise ValueError("Create the workspace password file before provisioning")
                    jobs[name] = "Working…"
                    threading.Thread(target=launch, args=(name, action, entries[name]), daemon=True).start()
                else:
                    raise ValueError("Unknown action")
        except (ValueError, KeyError, OSError) as exc:
            self.send_error(400, str(exc) if isinstance(exc, ValueError) else "Invalid request")
            return
        self.send_response(303)
        self.send_header("Location", "/")
        self.end_headers()


if __name__ == "__main__":
    if len(TOKEN) < 24:
        raise SystemExit("Set VELVET_ADMIN_PASSWORD to a random value of at least 24 characters")
    print(f"Workspace administrator listening at http://{HOST}", flush=True)
    ThreadingHTTPServer(("127.0.0.1", PORT), Dashboard).serve_forever()
