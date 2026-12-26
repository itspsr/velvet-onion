"""Pure, testable helpers for Velvet Onion v0.5.0 features.

No I/O beyond what callers pass in, so tests/test_features.py can cover
the security-sensitive parsing/validation without Docker or Tor.
"""
import base64
import csv
import hashlib
import hmac
import io
import re
import secrets
import struct
import time

VERSION = "0.5.0"
SECURITY_LEVELS = ("standard", "safer", "safest")
SEARCH_ENGINES = {
    "duckduckgo": "DuckDuckGo",
    "duckduckgo-onion": "DuckDuckGo",
    "brave": "Brave Search",
    "startpage": "Startpage",
    "mojeek": "Mojeek",
    "ecosia": "Ecosia",
}
DEFAULT_SETTINGS = {
    "securityLevel": "standard",
    "searchEngine": "duckduckgo",
    "fingerprint": False,
}
TEMPLATES = {
    "privacy": {"cpu": 2, "ram": 2048, "storage": 1024,
                "securityLevel": "safest", "fingerprint": True,
                "description": "Safest level, fingerprint resistance on"},
    "research": {"cpu": 4, "ram": 4096, "storage": 4096,
                 "securityLevel": "safer", "fingerprint": True,
                 "description": "More CPU/RAM/storage, safer level"},
    "family": {"cpu": 2, "ram": 3072, "storage": 2048,
               "securityLevel": "standard", "fingerprint": False,
               "description": "Standard level, comfortable resources"},
}
AMO_URL = re.compile(
    r"^https://addons\.mozilla\.org/[A-Za-z0-9._~:/?#\[\]@!$&'()*+,;=%-]+$")
EXTENSION_ID = re.compile(r"^[A-Za-z0-9._@{}-]{3,128}$")


# --- tokens / codes -------------------------------------------------------
def hash_secret(secret, salt=None):
    """Return (salt_hex, sha256_hex) for a token/recovery code."""
    salt = salt or secrets.token_hex(16)
    digest = hashlib.sha256((salt + ":" + secret).encode()).hexdigest()
    return salt, digest


def verify_secret(secret, salt, expected_hex):
    if not secret or not salt or not expected_hex:
        return False
    _, digest = hash_secret(secret, salt)
    return hmac.compare_digest(digest, expected_hex)


def new_token(nbytes=32):
    return secrets.token_urlsafe(nbytes)


def new_recovery_codes(count=10):
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    codes = []
    for _ in range(count):
        raw = "".join(secrets.choice(alphabet) for _ in range(12))
        codes.append(f"{raw[:4]}-{raw[4:8]}-{raw[8:]}")
    return codes


def normalize_recovery_code(code):
    return re.sub(r"[^A-Za-z0-9]", "", code or "").upper()


# --- TOTP (RFC 6238, stdlib only) -----------------------------------------
def totp_secret():
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")


def totp_code(secret_b32, at=None, digits=6, period=30):
    padded = secret_b32.upper().replace(" ", "")
    padded += "=" * (-len(padded) % 8)
    key = base64.b32decode(padded)
    counter = int((time.time() if at is None else at) // period)
    mac = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = mac[-1] & 0x0F
    value = struct.unpack(">I", mac[offset:offset + 4])[0] & 0x7FFFFFFF
    return str(value % (10 ** digits)).zfill(digits), counter


def verify_totp(secret_b32, code, at=None, window=1, last_counter=-1):
    """Return matched counter or None. Rejects replay of <= last_counter."""
    code = re.sub(r"\s", "", code or "")
    if not re.fullmatch(r"[0-9]{6}", code):
        return None
    now = time.time() if at is None else at
    for step in range(-window, window + 1):
        expected, counter = totp_code(secret_b32, at=now + step * 30)
        if counter > last_counter and hmac.compare_digest(expected, code):
            return counter
    return None


def otpauth_url(secret_b32, account="workspace", issuer="Velvet Onion"):
    from urllib.parse import quote
    return (f"otpauth://totp/{quote(issuer)}:{quote(account)}"
            f"?secret={secret_b32}&issuer={quote(issuer)}&digits=6&period=30")


# --- files ------------------------------------------------------------------
def safe_filename(name):
    """Basename only; reject traversal, separators, dotfiles, controls."""
    if not name or len(name) > 200:
        return None
    if any(ord(c) < 32 or ord(c) == 127 for c in name):
        return None
    if "/" in name or "\\" in name or "\x00" in name:
        return None
    if name in (".", "..") or name.startswith("."):
        return None
    if name != name.strip():
        return None
    return name


# --- settings -----------------------------------------------------------------
def validate_settings(data, current=None):
    """Merge+validate; raise ValueError with a user-facing message."""
    if not isinstance(data, dict):
        raise ValueError("Settings must be an object")
    result = dict(DEFAULT_SETTINGS if current is None else current)
    unknown = set(data) - {"securityLevel", "searchEngine", "fingerprint"}
    if unknown:
        raise ValueError(f"Unknown setting: {sorted(unknown)[0]}")
    if "securityLevel" in data:
        if data["securityLevel"] not in SECURITY_LEVELS:
            raise ValueError("securityLevel must be standard, safer or safest")
        result["securityLevel"] = data["securityLevel"]
    if "searchEngine" in data:
        if data["searchEngine"] not in SEARCH_ENGINES:
            raise ValueError("Unknown searchEngine")
        result["searchEngine"] = data["searchEngine"]
    if "fingerprint" in data:
        if not isinstance(data["fingerprint"], bool):
            raise ValueError("fingerprint must be true or false")
        result["fingerprint"] = data["fingerprint"]
    return result


def settings_prefs(settings):
    """Firefox user.js lines applied by start.sh on session start."""
    level = settings.get("securityLevel", "standard")
    prefs = [
        ("browser.search.defaultenginename",
         SEARCH_ENGINES.get(settings.get("searchEngine"), "DuckDuckGo")),
        ("privacy.resistFingerprinting",
         bool(settings.get("fingerprint")) or level == "safest"),
    ]
    if level in ("safer", "safest"):
        prefs += [
            ("javascript.options.ion", False),
            ("javascript.options.baselinejit", False),
            ("webgl.disabled", True),
            ("media.peerconnection.enabled", False),
            ("privacy.firstparty.isolate", True),
            ("network.http.referer.XOriginPolicy", 2),
        ]
    if level == "safest":
        prefs += [
            ("javascript.enabled", False),
            ("media.autoplay.default", 5),
            ("browser.cache.disk.enable", False),
            ("privacy.clearOnShutdown.cookies", True),
        ]
    lines = []
    for key, value in prefs:
        rendered = ("true" if value else "false") if isinstance(value, bool) \
            else str(value) if isinstance(value, int) else f'"{value}"'
        lines.append(f'user_pref("{key}", {rendered});')
    return lines


# --- Tor ----------------------------------------------------------------------
def validate_exit_country(value):
    value = (value or "").strip().lower()
    if not value:
        return ""
    if not re.fullmatch(r"[a-z]{2}", value):
        raise ValueError("Exit country must be a 2-letter code")
    return value


def validate_bridge_line(line):
    line = (line or "").strip()
    if not line or len(line) > 512 or any(ord(c) < 32 for c in line):
        return None
    if re.fullmatch(r"(obfs4|snowflake|meek_lite|webtunnel) [A-Za-z0-9.:/=_+@ -]+", line):
        return line
    if re.fullmatch(r"[0-9a-fA-F.:[\]]+:[0-9]{1,5}( [0-9A-Fa-f]{40})?", line):
        return line
    return None


def generate_torrc(prefix="172.29.196", control_hash="", bridges=(),
                   exit_country="", obfs4_bin="/usr/bin/obfs4proxy",
                   snowflake_bin=""):
    lines = [
        "ClientOnly 1",
        "DataDirectory /var/lib/tor",
        f"SocksPort {prefix}.10:9050",
        f"SocksPolicy accept {prefix}.11/32",
        "SocksPolicy reject *",
        "SafeSocks 1",
        "Log notice stdout",
    ]
    if control_hash:
        if not re.fullmatch(r"16:[0-9A-Fa-f]{58}", control_hash.strip()):
            raise ValueError("VELVET_TOR_CONTROL_PASSWORD_HASH must be a "
                             "tor --hash-password value (16:...)")
        # Bind control port to the isolated-network Tor IP only.
        lines.append(f"ControlPort {prefix}.10:9051")
        lines.append(f"HashedControlPassword {control_hash.strip()}")
    country = validate_exit_country(exit_country)
    if country:
        lines.append(f"ExitNodes {{{country}}}")
        lines.append("StrictNodes 0")
    valid = [b for b in (validate_bridge_line(b) for b in bridges) if b]
    if valid:
        lines.append("UseBridges 1")
        if any(b.startswith("obfs4 ") for b in valid):
            lines.append(f"ClientTransportPlugin obfs4 exec {obfs4_bin}")
        if snowflake_bin and any(b.startswith("snowflake ") for b in valid):
            lines.append(
                f"ClientTransportPlugin snowflake exec {snowflake_bin}")
        lines += [f"Bridge {b}" for b in valid]
    return "\n".join(lines) + "\n"


def parse_bootstrap(reply):
    match = re.search(r"PROGRESS=([0-9]{1,3})", reply or "")
    return int(match.group(1)) if match else None


# --- extensions allowlist ------------------------------------------------------
def validate_allowlist(data):
    if not isinstance(data, dict) or not isinstance(data.get("extensions"), list):
        raise ValueError("Allowlist must be {extensions: [...]}")
    cleaned = []
    for entry in data["extensions"]:
        if not isinstance(entry, dict):
            raise ValueError("Each extension must be an object")
        ext_id, url = entry.get("id", ""), entry.get("url", "")
        mode = entry.get("mode", "force_installed")
        if not EXTENSION_ID.fullmatch(ext_id or ""):
            raise ValueError(f"Invalid extension id: {ext_id!r}")
        if not AMO_URL.fullmatch(url or ""):
            raise ValueError("Extension URLs must be https://addons.mozilla.org/...")
        if mode not in ("force_installed", "normal_installed", "allowed"):
            raise ValueError("mode must be force_installed, normal_installed or allowed")
        cleaned.append({"id": ext_id, "name": str(entry.get("name", ext_id))[:80],
                        "url": url, "mode": mode})
    return {"extensions": cleaned}


def allowlist_policies(allowlist):
    """Firefox policy fragment: block everything except the allowlist."""
    settings = {"*": {"installation_mode": "blocked",
                      "blocked_install_message":
                      "Only allowlisted extensions can be installed."}}
    install = []
    for entry in validate_allowlist(allowlist)["extensions"]:
        item = {"installation_mode": entry["mode"]}
        if entry["mode"] != "allowed":
            item["install_url"] = entry["url"]
            install.append(entry["url"])
        settings[entry["id"]] = item
    return {"Extensions": {"Install": install}, "ExtensionSettings": settings}


# --- versions / CSV --------------------------------------------------------------
def parse_version(value):
    match = re.search(r"([0-9]+)\.([0-9]+)\.([0-9]+)", value or "")
    return tuple(int(p) for p in match.groups()) if match else None


def version_newer(latest, current=VERSION):
    a, b = parse_version(latest), parse_version(current)
    return None if a is None or b is None else a > b


def parse_workspace_csv(text):
    """Rows: name,slot,cpu,ram,storage[,origin,template,expiresAt,schedule]."""
    rows, errors = [], []
    reader = csv.DictReader(io.StringIO(text or ""))
    if not reader.fieldnames or "name" not in reader.fieldnames:
        raise ValueError("CSV needs a header row including name,slot")
    for number, raw in enumerate(reader, start=2):
        try:
            name = (raw.get("name") or "").strip()
            if not re.fullmatch(r"[a-z][a-z0-9-]{0,30}", name):
                raise ValueError("invalid name")
            template = (raw.get("template") or "").strip()
            preset = TEMPLATES.get(template, {})
            row = {
                "name": name,
                "slot": int(raw["slot"]),
                "cpu": int(raw.get("cpu") or preset.get("cpu", 2)),
                "ram": int(raw.get("ram") or preset.get("ram", 2048)),
                "storage": int(raw.get("storage") or preset.get("storage", 1024)),
                "origin": (raw.get("origin") or "").strip(),
                "template": template,
                "expiresAt": (raw.get("expiresAt") or "").strip(),
                "schedule": (raw.get("schedule") or "").strip(),
            }
            if template and template not in TEMPLATES:
                raise ValueError("unknown template")
            if not 1 <= row["slot"] <= 99:
                raise ValueError("slot out of range")
            rows.append(row)
        except (ValueError, KeyError, TypeError) as exc:
            errors.append(f"line {number}: {exc}")
    return rows, errors
