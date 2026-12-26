"""Loopback-only administrator interface. Keep it outside containers.

v0.5.0: live stats, templates, expiry/schedule, bulk CSV import,
encrypted backup/restore, extension allowlist editor.
Backup covers inventory + workspace password files + allowlist/policies.
It does NOT include browser profiles (they are tmpfs by design).
"""
import base64
import datetime
import hmac
import html
import io
import json
import os
import re
import secrets
import subprocess
import tarfile
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs

import velvet_features as vf

ROOT = Path(__file__).resolve().parent
INVENTORY = ROOT / "workspaces" / "inventory.json"
ALLOWLIST = ROOT / "extension-allowlist.json"
POLICIES = ROOT / "policies.json"
PORT = int(os.environ.get("VELVET_ADMIN_PORT", "8099"))
HOST = f"127.0.0.1:{PORT}"
TOKEN = os.environ.get("VELVET_ADMIN_PASSWORD", "")
CSRF = secrets.token_urlsafe(32)
GUARD = threading.Lock()
jobs = {}
message = {"text": ""}
ACTIONS = ("up", "pause", "resume", "restart")
NAME_RE = r"[a-z][a-z0-9-]{0,30}"


def inventory():
    return json.loads(INVENTORY.read_text()) if INVENTORY.exists() else {}


def save_inventory(entries):
    INVENTORY.parent.mkdir(mode=0o700, exist_ok=True)
    temp = INVENTORY.with_suffix(".tmp")
    temp.write_text(json.dumps(entries, indent=2))
    temp.replace(INVENTORY)


def launch(name, action, row):
    environment = {
        **os.environ,
        "VELVET_CPUS": str(row["cpu"]),
        "VELVET_MEMORY": f'{row["ram"]}m',
        "VELVET_STORAGE_BYTES": str(row["storage"] * 1024 * 1024),
        "VELVET_PASSKEY_ORIGIN": row.get("origin", ""),
    }
    if row.get("demoMode"):
        environment["VELVET_DEMO_MODE"] = "1"
    try:
        result = subprocess.run(
            ["bash", str(ROOT / "workspace.sh"), action, name, str(row["slot"])],
            env=environment, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, timeout=900, check=False,
        )
        text = (f"{action} completed" if result.returncode == 0
                else f"{action} failed (exit {result.returncode})")
    except (OSError, subprocess.TimeoutExpired):
        text = f"{action} could not complete"
    with GUARD:
        jobs[name] = text


def host_stats():
    """docker stats when available, else /proc host stats. Never raises."""
    stats = {"source": "proc"}
    try:
        out = subprocess.check_output(
            ["docker", "stats", "--no-stream", "--format",
             "{{.Name}}\t{{.CPUPerc}}\t{{.MemUsage}}"],
            timeout=10, stderr=subprocess.DEVNULL).decode()
        containers = [line.split("\t") for line in out.splitlines()
                      if "velvet" in line]
        if containers:
            stats = {"source": "docker", "containers": [
                {"name": c[0], "cpu": c[1] if len(c) > 1 else "",
                 "memory": c[2] if len(c) > 2 else ""} for c in containers]}
            return stats
    except (OSError, subprocess.SubprocessError):
        pass
    try:
        mem = {}
        for line in Path("/proc/meminfo").read_text().splitlines():
            key, _, rest = line.partition(":")
            mem[key] = rest.strip()
        stats["memoryTotal"] = mem.get("MemTotal")
        stats["memoryAvailable"] = mem.get("MemAvailable")
        stats["loadAverage"] = Path("/proc/loadavg").read_text().split()[:3]
        stats["uptimeSeconds"] = int(float(
            Path("/proc/uptime").read_text().split()[0]))
    except (OSError, ValueError, IndexError):
        stats["error"] = "stats unavailable"
    return stats


def is_expired(row, today=None):
    expires = row.get("expiresAt") or ""
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", expires):
        return False
    return expires < (today or datetime.date.today().isoformat())


def check_expiry():
    """Pause every expired workspace. Returns names acted on."""
    acted = []
    with GUARD:
        entries = inventory()
        for name, row in sorted(entries.items()):
            if is_expired(row) and jobs.get(name) != "Working…":
                jobs[name] = "Working…"
                acted.append(name)
                threading.Thread(target=launch, args=(name, "pause", row),
                                 daemon=True).start()
    return acted


def validate_row(form):
    template = form.get("template", "")
    if template and template not in vf.TEMPLATES:
        raise ValueError("Unknown template")
    preset = vf.TEMPLATES.get(template, {})
    row = {}
    for key, lower, upper in (("slot", 1, 99), ("cpu", 1, 16),
                              ("ram", 512, 32768), ("storage", 128, 16384)):
        raw = form.get(key) or preset.get(key)
        if raw is None or raw == "":
            raise ValueError(f"Missing {key}")
        row[key] = int(raw)
        if not lower <= row[key] <= upper:
            raise ValueError(f"Invalid {key}")
    row["origin"] = form.get("origin", "")
    if row["origin"] and not re.fullmatch(
            r"https://[A-Za-z0-9.-]+(?::[0-9]{1,5})?", row["origin"]):
        raise ValueError("Use an HTTPS origin without a path")
    row["template"] = template
    row["expiresAt"] = form.get("expiresAt", "")
    if row["expiresAt"] and not re.fullmatch(
            r"[0-9]{4}-[0-9]{2}-[0-9]{2}", row["expiresAt"]):
        raise ValueError("expiresAt must be YYYY-MM-DD")
    row["schedule"] = form.get("schedule", "")[:80]
    row["demoMode"] = form.get("demoMode") in ("1", "on", "true")
    return row


def backup_bytes(passphrase):
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
        for path, arcname in ((INVENTORY, "workspaces/inventory.json"),
                              (ALLOWLIST, "extension-allowlist.json"),
                              (POLICIES, "policies.json")):
            if path.exists():
                tar.add(path, arcname=arcname)
        workspaces = ROOT / "workspaces"
        if workspaces.is_dir():
            for path in sorted(workspaces.glob("*.htpasswd")):
                tar.add(path, arcname=f"workspaces/{path.name}")
    return openssl_crypt(buffer.getvalue(), passphrase, encrypt=True)


def openssl_crypt(data, passphrase, encrypt):
    if len(passphrase) < 12:
        raise ValueError("Backup passphrase must be at least 12 characters")
    command = ["openssl", "enc", "-aes-256-cbc", "-pbkdf2", "-salt",
               "-pass", "env:VELVET_BACKUP_PASSPHRASE"]
    if not encrypt:
        command.insert(2, "-d")
    env = {**os.environ, "VELVET_BACKUP_PASSPHRASE": passphrase}
    result = subprocess.run(command, input=data, capture_output=True,
                            env=env, timeout=60)
    if result.returncode != 0:
        raise ValueError("openssl could not "
                         + ("encrypt" if encrypt else "decrypt (wrong passphrase?)"))
    return result.stdout


def restore_backup(encrypted, passphrase):
    plain = openssl_crypt(encrypted, passphrase, encrypt=False)
    with tempfile.TemporaryDirectory() as folder:
        base = Path(folder)
        with tarfile.open(fileobj=io.BytesIO(plain), mode="r:gz") as tar:
            for member in tar.getmembers():
                target = (base / member.name).resolve()
                if not str(target).startswith(str(base.resolve())) \
                        or not member.isfile():
                    raise ValueError("Unsafe path in backup archive")
            tar.extractall(base, filter="data")
        restored = base / "workspaces" / "inventory.json"
        if not restored.exists():
            raise ValueError("Backup has no inventory.json")
        entries = json.loads(restored.read_text())
        if not isinstance(entries, dict):
            raise ValueError("Backup inventory is invalid")
        save_inventory(entries)
        for path in (base / "workspaces").glob("*.htpasswd"):
            if re.fullmatch(NAME_RE + r"\.htpasswd", path.name):
                target = ROOT / "workspaces" / path.name
                target.write_bytes(path.read_bytes())
                target.chmod(0o644)
        for name in ("extension-allowlist.json", "policies.json"):
            source = base / name
            if source.exists():
                json.loads(source.read_text())  # validate before replacing
                (ROOT / name).write_bytes(source.read_bytes())
    return len(entries)


class Dashboard(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(10)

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

    def send_page(self, page):
        encoded = page.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy",
                         "default-src 'none'; form-action 'self'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(encoded)

    def do_GET(self):
        if not self.authorize():
            return
        if self.path == "/stats":
            data = json.dumps(host_stats()).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        if self.path != "/":
            self.send_error(404)
            return
        stats = host_stats()
        if stats["source"] == "docker":
            stats_html = "".join(
                f"<li>{html.escape(c['name'])} — CPU {html.escape(c['cpu'])}, "
                f"memory {html.escape(c['memory'])}</li>"
                for c in stats["containers"])
            stats_html = f"<ul>{stats_html}</ul>"
        else:
            stats_html = (f"<p>Host memory {html.escape(str(stats.get('memoryAvailable')))}"
                          f" available of {html.escape(str(stats.get('memoryTotal')))}; "
                          f"load {html.escape(' '.join(stats.get('loadAverage', [])))}"
                          " (docker stats unavailable)</p>")
        with GUARD:
            rows = "".join(
                f"<tr><th>{html.escape(name)}</th><td>{8100 + row['slot']}</td>"
                f"<td>{row['cpu']} CPU / {row['ram']} MiB RAM / {row['storage']} MiB profile</td>"
                f"<td>{html.escape(row.get('template') or 'custom')}"
                f"{' · expires ' + html.escape(row['expiresAt']) if row.get('expiresAt') else ''}"
                f"{' · EXPIRED' if is_expired(row) else ''}"
                f"{' · ' + html.escape(row['schedule']) if row.get('schedule') else ''}</td>"
                f"<td>{html.escape(jobs.get(name, 'Use a control to manage this deployment'))}</td>"
                "<td><form method=post>"
                f"<input type=hidden name=csrf value='{CSRF}'>"
                f"<input type=hidden name=name value='{html.escape(name)}'>"
                + "".join(f"<button name=action value='{action}'>{label}</button> "
                          for action, label in zip(
                              ACTIONS, ("Provision", "Pause", "Resume", "Restart")))
                + "</form></td></tr>"
                for name, row in sorted(inventory().items()))
            notice = html.escape(message["text"])
        allowlist_text = html.escape(
            ALLOWLIST.read_text() if ALLOWLIST.exists() else '{"extensions": []}')
        template_options = "".join(
            f"<option value='{name}'>{name} — {html.escape(spec['description'])}"
            f" ({spec['cpu']} CPU / {spec['ram']} MiB / {spec['storage']} MiB)</option>"
            for name, spec in vf.TEMPLATES.items())
        page = f"""<!doctype html><html lang=en><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1">
<title>Velvet Onion workspace administration</title>
<h1>Velvet Onion workspaces</h1>
{f'<p><strong>{notice}</strong></p>' if notice else ''}
<h2>Live stats</h2>{stats_html}
<table><thead><tr><th>User</th><th>Port</th><th>Browser limits</th><th>Template / expiry / schedule</th><th>Last operation</th><th>Controls</th></tr></thead>
<tbody>{rows}</tbody></table>
<form method=post><input type=hidden name=csrf value='{CSRF}'>
<button name=action value=check-expiry>Check expiry and pause expired workspaces</button></form>
<h2>Register a workspace</h2>
<p>First create its password file with the command in the README. Refresh to check provisioning progress.
Choosing a template fills CPU/RAM/storage when those fields are left as-is only if you clear them;
template values are used for any blank resource field.</p>
<form method=post><input type=hidden name=csrf value='{CSRF}'>
<p><label>Username <input name=name required pattern="[a-z][a-z0-9-]{{0,30}}"></label></p>
<p><label>Slot <input name=slot type=number min=1 max=99 required></label></p>
<p><label>Template <select name=template><option value="">custom</option>{template_options}</select></label></p>
<p><label>CPU cores <input name=cpu type=number min=1 max=16 placeholder="template or 2"></label></p>
<p><label>RAM (MiB) <input name=ram type=number min=512 max=32768 placeholder="template or 2048"></label></p>
<p><label>Temporary browser profile (MiB) <input name=storage type=number min=128 max=16384 placeholder="template or 1024"></label></p>
<p><label>Passkey HTTPS origin (optional) <input name=origin type=url placeholder="https://alice.example.org"></label></p>
<p><label>Expires (optional) <input name=expiresAt type=date></label></p>
<p><label>Schedule note (optional) <input name=schedule placeholder="weekdays 09:00-17:00"></label></p>
<p><label><input type=checkbox name=demoMode value=1> Demo mode</label></p>
<button name=action value=register>Register</button></form>
<h2>Bulk CSV import</h2>
<p>Header: name,slot,cpu,ram,storage,origin,template,expiresAt,schedule. Existing names/slots are skipped.</p>
<form method=post><input type=hidden name=csrf value='{CSRF}'>
<p><textarea name=csv rows=6 cols=90></textarea></p>
<button name=action value=import>Import</button></form>
<h2>Extension allowlist</h2>
<p>Only these AMO extensions may install; everything else is blocked by policy.
Saving regenerates the Extensions section of policies.json. Restart the browser
container to apply (policies.json is mounted into it).</p>
<form method=post><input type=hidden name=csrf value='{CSRF}'>
<p><textarea name=allowlist rows=8 cols=90>{allowlist_text}</textarea></p>
<button name=action value=allowlist>Save allowlist</button></form>
<h2>Encrypted backup / restore</h2>
<p>Backup covers inventory, workspace password files, allowlist and policies —
<strong>not browser profiles</strong> (tmpfs by design). Encrypted with
openssl aes-256-cbc + PBKDF2; keep the passphrase separately.</p>
<form method=post><input type=hidden name=csrf value='{CSRF}'>
<p><label>Passphrase (12+ chars) <input type=password name=passphrase required></label></p>
<button name=action value=backup>Download encrypted backup</button></form>
<form method=post><input type=hidden name=csrf value='{CSRF}'>
<p><label>Passphrase <input type=password name=passphrase required></label></p>
<p><label>Backup file contents (base64) <textarea name=backupData rows=4 cols=90></textarea></label></p>
<button name=action value=restore>Restore backup</button></form>
</html>"""
        self.send_page(page)

    def do_POST(self):
        if not self.authorize():
            return
        try:
            if self.path != "/" or self.headers.get("Origin") != f"http://{HOST}":
                raise ValueError("Invalid request origin")
            length = int(self.headers.get("Content-Length", 0))
            if not 0 < length <= 1024 * 1024:
                raise ValueError("Invalid form length")
            form = {key: values[0] for key, values in parse_qs(
                self.rfile.read(length).decode(), max_num_fields=20).items()}
            if not hmac.compare_digest(form.get("csrf", "").encode(), CSRF.encode()):
                raise ValueError("Invalid request token")
            action = form.get("action", "")
            name = form.get("name", "")
            if action == "backup":
                data = backup_bytes(form.get("passphrase", ""))
                self.send_response(200)
                self.send_header("Content-Type", "application/octet-stream")
                self.send_header("Content-Disposition",
                                 "attachment; filename=velvet-onion-backup.enc")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return
            with GUARD:
                entries = inventory()
                if action == "register":
                    if not re.fullmatch(NAME_RE, name):
                        raise ValueError("Invalid workspace name")
                    row = validate_row(form)
                    if name in entries or any(
                            item["slot"] == row["slot"] for item in entries.values()):
                        raise ValueError("Username and slot must be unique")
                    entries[name] = row
                    save_inventory(entries)
                    message["text"] = f"Registered {name}."
                elif action == "import":
                    rows, errors = vf.parse_workspace_csv(form.get("csv", ""))
                    added = 0
                    for item in rows:
                        item_name = item.pop("name")
                        try:
                            row = validate_row({k: str(v) for k, v in item.items()})
                        except ValueError as exc:
                            errors.append(f"{item_name}: {exc}")
                            continue
                        if item_name in entries or any(
                                e["slot"] == row["slot"] for e in entries.values()):
                            errors.append(f"{item_name}: name/slot already exists")
                            continue
                        entries[item_name] = row
                        added += 1
                    save_inventory(entries)
                    message["text"] = (f"Imported {added} workspace(s)."
                                       + (" Errors: " + "; ".join(errors) if errors else ""))
                elif action == "allowlist":
                    data = vf.validate_allowlist(json.loads(form.get("allowlist", "")))
                    ALLOWLIST.write_text(json.dumps(data, indent=2) + "\n")
                    policies = json.loads(POLICIES.read_text())
                    policies.setdefault("policies", {}).update(
                        vf.allowlist_policies(data))
                    POLICIES.write_text(json.dumps(policies, indent=2) + "\n")
                    message["text"] = ("Allowlist saved; policies.json regenerated. "
                                       "Restart browser containers to apply.")
                elif action == "restore":
                    encrypted = base64.b64decode(form.get("backupData", ""),
                                                 validate=False)
                    count = restore_backup(encrypted, form.get("passphrase", ""))
                    message["text"] = f"Restored backup with {count} workspace(s)."
                elif action == "check-expiry":
                    pass  # handled after releasing GUARD (check_expiry locks)
                elif action in ACTIONS and re.fullmatch(NAME_RE, name) \
                        and name in entries:
                    if jobs.get(name) == "Working…":
                        raise ValueError("A command is already running for this workspace")
                    if action == "up" and not (
                            INVENTORY.parent / f"{name}.htpasswd").is_file():
                        raise ValueError("Create the workspace password file before provisioning")
                    jobs[name] = "Working…"
                    threading.Thread(target=launch,
                                     args=(name, action, entries[name]),
                                     daemon=True).start()
                else:
                    raise ValueError("Unknown action")
            if action == "check-expiry":
                acted = check_expiry()
                message["text"] = ("Paused expired: " + ", ".join(acted)
                                   if acted else "No expired workspaces.")
        except (ValueError, KeyError, OSError) as exc:
            self.send_error(400, str(exc)[:300] if isinstance(exc, ValueError)
                            else "Invalid request")
            return
        self.send_response(303)
        self.send_header("Location", "/")
        self.end_headers()


if __name__ == "__main__":
    if len(TOKEN) < 24:
        raise SystemExit("Set VELVET_ADMIN_PASSWORD to a random value of at least 24 characters")
    print(f"Workspace administrator listening at http://{HOST}", flush=True)
    ThreadingHTTPServer(("127.0.0.1", PORT), Dashboard).serve_forever()
