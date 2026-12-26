"""WebAuthn backed workspace lock. Multiple credentials (v0.5.0),
backward compatible with the legacy single-credential passkey.json."""
import hmac
import json
import os
from pathlib import Path
import secrets
import time
from http.cookies import SimpleCookie, CookieError
from urllib.parse import urlsplit

from webauthn import (
    generate_authentication_options, generate_registration_options,
    options_to_json, verify_authentication_response, verify_registration_response,
)
from webauthn.helpers import base64url_to_bytes, bytes_to_base64url
from webauthn.helpers.structs import (
    AuthenticatorSelectionCriteria, PublicKeyCredentialDescriptor,
    UserVerificationRequirement,
)

ORIGIN = os.environ.get("VELVET_PASSKEY_ORIGIN", "")
URL = urlsplit(ORIGIN)
if ORIGIN and (URL.scheme != "https" or not URL.hostname or URL.username or
               URL.path or URL.query or URL.fragment):
    raise RuntimeError("VELVET_PASSKEY_ORIGIN must be an HTTPS origin without a trailing slash")
RP_ID = URL.hostname
IDLE = int(os.environ.get("VELVET_IDLE_SECONDS", "900"))
if not 60 <= IDLE <= 86400:
    raise RuntimeError("VELVET_IDLE_SECONDS must be between 60 and 86400")
CREDENTIAL = Path(os.environ.get("VELVET_PASSKEY_FILE", "/var/lib/velvet/passkey.json"))
COOKIE = "__Host-velvet_unlock"
UV = UserVerificationRequirement.REQUIRED


def load_credentials():
    if not CREDENTIAL.is_file():
        return []
    record = json.loads(CREDENTIAL.read_text())
    if isinstance(record, dict) and isinstance(record.get("credentials"), list):
        return record["credentials"]
    if isinstance(record, dict) and record.get("id") and record.get("key"):
        return [{"id": record["id"], "key": record["key"],
                 "count": record.get("count", 0)}]
    return []


def save_credentials(credentials):
    CREDENTIAL.parent.mkdir(parents=True, exist_ok=True)
    temporary = CREDENTIAL.with_suffix(".tmp")
    temporary.write_text(json.dumps({"credentials": credentials}))
    try:
        temporary.chmod(0o600)
    except OSError:
        pass
    temporary.replace(CREDENTIAL)


class WorkspaceLock:
    def __init__(self, disconnect):
        self.disconnect = disconnect
        self.pending = None
        self.token = ""
        self.deadline = 0

    def enabled(self):
        return bool(ORIGIN)

    def enrolled(self):
        return bool(load_credentials())

    def credential_count(self):
        return len(load_credentials())

    def lock(self):
        self.token = ""
        self.deadline = 0
        self.pending = None
        self.disconnect()

    def expire(self):
        if self.token and self.deadline <= time.monotonic():
            self.lock()

    def allowed(self, header):
        if not self.enabled():
            return True
        self.expire()
        cookies = SimpleCookie()
        try:
            cookies.load(header or "")
        except CookieError:
            return False
        supplied = cookies.get(COOKIE)
        return bool(self.token and supplied and hmac.compare_digest(
            supplied.value.encode(), self.token.encode()))

    def grant(self):
        """Issue an unlock cookie (passkey, recovery code, or TOTP)."""
        self.token = secrets.token_urlsafe(32)
        self.touch()
        return f"{COOKIE}={self.token}; Path=/; Secure; HttpOnly; SameSite=Strict"

    def pending_purpose(self):
        if self.pending and self.pending[2] > time.monotonic():
            return self.pending[1]
        return None

    def options(self, purpose="auth"):
        if not self.enabled():
            raise ValueError("Passkeys are disabled")
        credentials = load_credentials()
        enrolling = not credentials
        if enrolling or purpose == "add":
            options = generate_registration_options(
                rp_id=RP_ID, rp_name="Velvet Onion", user_name="workspace-owner",
                user_id=secrets.token_bytes(32),
                authenticator_selection=AuthenticatorSelectionCriteria(
                    user_verification=UV),
                exclude_credentials=[
                    PublicKeyCredentialDescriptor(id=base64url_to_bytes(c["id"]))
                    for c in credentials],
            )
            pending_purpose = "add" if credentials else "enroll"
        else:
            options = generate_authentication_options(
                rp_id=RP_ID, user_verification=UV,
                allow_credentials=[
                    PublicKeyCredentialDescriptor(id=base64url_to_bytes(c["id"]))
                    for c in credentials],
            )
            pending_purpose = "auth"
        self.pending = (options.challenge, pending_purpose,
                        time.monotonic() + 120)
        return {"enrolling": enrolling, "purpose": pending_purpose,
                "options": json.loads(options_to_json(options))}

    def unlock(self, credential):
        pending, self.pending = self.pending, None
        if not self.enabled() or not pending or pending[2] <= time.monotonic():
            raise ValueError("Request a fresh passkey challenge")
        challenge, purpose, _ = pending
        credentials = load_credentials()
        if purpose in ("enroll", "add"):
            if purpose == "enroll" and credentials:
                raise ValueError("Passkey enrollment changed")
            result = verify_registration_response(
                credential=credential, expected_challenge=challenge,
                expected_origin=ORIGIN, expected_rp_id=RP_ID,
                require_user_verification=True,
            )
            new_id = bytes_to_base64url(result.credential_id)
            if any(c["id"] == new_id for c in credentials):
                raise ValueError("That passkey is already registered")
            credentials.append({
                "id": new_id,
                "key": bytes_to_base64url(result.credential_public_key),
                "count": result.sign_count,
                "addedAt": int(time.time()),
            })
        elif purpose == "auth" and credentials:
            record = next((c for c in credentials
                           if c["id"] == credential.get("id")), None)
            if record is None:
                raise ValueError("Unknown passkey")
            result = verify_authentication_response(
                credential=credential, expected_challenge=challenge,
                expected_origin=ORIGIN, expected_rp_id=RP_ID,
                credential_public_key=base64url_to_bytes(record["key"]),
                credential_current_sign_count=record["count"],
                require_user_verification=True,
            )
            record["count"] = result.new_sign_count
        else:
            raise ValueError("Passkey enrollment changed")
        save_credentials(credentials)
        if self.token:
            self.lock()
        return self.grant()

    def touch(self):
        self.deadline = time.monotonic() + IDLE
