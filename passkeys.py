"""WebAuthn backed single-owner workspace lock."""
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
    AuthenticatorSelectionCriteria, PublicKeyCredentialDescriptor, UserVerificationRequirement,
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
CREDENTIAL = Path("/var/lib/velvet/passkey.json")
COOKIE = "__Host-velvet_unlock"
UV = UserVerificationRequirement.REQUIRED


class WorkspaceLock:
    def __init__(self, disconnect):
        self.disconnect = disconnect
        self.pending = None
        self.token = ""
        self.deadline = 0

    def enabled(self):
        return bool(ORIGIN)

    def enrolled(self):
        return CREDENTIAL.is_file()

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

    def options(self):
        if not self.enabled():
            raise ValueError("Passkeys are disabled")
        enrolling = not self.enrolled()
        if enrolling:
            options = generate_registration_options(
                rp_id=RP_ID, rp_name="Velvet Onion", user_name="workspace-owner",
                user_id=secrets.token_bytes(32),
                authenticator_selection=AuthenticatorSelectionCriteria(user_verification=UV),
            )
        else:
            record = json.loads(CREDENTIAL.read_text())
            options = generate_authentication_options(
                rp_id=RP_ID, user_verification=UV,
                allow_credentials=[PublicKeyCredentialDescriptor(id=base64url_to_bytes(record["id"]))],
            )
        self.pending = (options.challenge, enrolling, time.monotonic() + 120)
        return {"enrolling": enrolling, "options": json.loads(options_to_json(options))}

    def unlock(self, credential):
        pending, self.pending = self.pending, None
        if not self.enabled() or not pending or pending[2] <= time.monotonic():
            raise ValueError("Request a fresh passkey challenge")
        challenge, enrolling, _ = pending
        if enrolling and not self.enrolled():
            result = verify_registration_response(
                credential=credential, expected_challenge=challenge, expected_origin=ORIGIN,
                expected_rp_id=RP_ID, require_user_verification=True,
            )
            record = {
                "id": bytes_to_base64url(result.credential_id),
                "key": bytes_to_base64url(result.credential_public_key),
                "count": result.sign_count,
            }
        elif not enrolling and self.enrolled():
            record = json.loads(CREDENTIAL.read_text())
            if credential.get("id") != record["id"]:
                raise ValueError("Unknown passkey")
            result = verify_authentication_response(
                credential=credential, expected_challenge=challenge, expected_origin=ORIGIN,
                expected_rp_id=RP_ID, credential_public_key=base64url_to_bytes(record["key"]),
                credential_current_sign_count=record["count"], require_user_verification=True,
            )
            record["count"] = result.new_sign_count
        else:
            raise ValueError("Passkey enrollment changed")
        temporary = CREDENTIAL.with_suffix(".tmp")
        temporary.write_text(json.dumps(record))
        temporary.replace(CREDENTIAL)
        if self.token:
            self.lock()
        self.token = secrets.token_urlsafe(32)
        self.touch()
        return f"{COOKIE}={self.token}; Path=/; Secure; HttpOnly; SameSite=Strict"

    def touch(self):
        self.deadline = time.monotonic() + IDLE
