"""Exercise real registration and authentication verification with a synthetic key."""
import hashlib
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

import cbor2
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec

os.environ["VELVET_PASSKEY_ORIGIN"] = "https://workspace.example.test"
import passkeys

key = ec.generate_private_key(ec.SECP256R1())
public = key.public_key().public_numbers()
credential_id = b"velvet-test-only"
identifier = passkeys.bytes_to_base64url(credential_id)
rp_hash = hashlib.sha256(b"workspace.example.test").digest()
disconnected = []


def payload(kind, options, origin=passkeys.ORIGIN):
    data = json.dumps({"type": kind, "challenge": options["challenge"],
                       "origin": origin, "crossOrigin": False}).encode()
    return data, {"id": identifier, "rawId": identifier, "type": "public-key",
                  "response": {"clientDataJSON": passkeys.bytes_to_base64url(data)}}


def registration(options):
    _, response = payload("webauthn.create", options)
    cose = cbor2.dumps({
        1: 2, 3: -7, -1: 1, -2: public.x.to_bytes(32, "big"), -3: public.y.to_bytes(32, "big"),
    })
    auth = rp_hash + b"\x45" + bytes(20) + len(credential_id).to_bytes(2, "big") + credential_id + cose
    response["response"]["attestationObject"] = passkeys.bytes_to_base64url(cbor2.dumps(
        {"fmt": "none", "attStmt": {}, "authData": auth}
    ))
    return response


def assertion(options, origin=passkeys.ORIGIN, flags=5):
    data, response = payload("webauthn.get", options, origin)
    auth = rp_hash + bytes([flags]) + (1).to_bytes(4, "big")
    signature = key.sign(auth + hashlib.sha256(data).digest(), ec.ECDSA(hashes.SHA256()))
    response["response"].update(authenticatorData=passkeys.bytes_to_base64url(auth),
                                signature=passkeys.bytes_to_base64url(signature))
    return response


def must_reject(workspace, response):
    try:
        workspace.unlock(response)
    except Exception:
        assert not workspace.allowed("")
    else:
        raise AssertionError("Invalid assertion was accepted")


with TemporaryDirectory() as folder:
    passkeys.CREDENTIAL = Path(folder) / "passkey.json"
    workspace = passkeys.WorkspaceLock(lambda: disconnected.append(True))
    assert not workspace.allowed("")
    options = workspace.options()
    assert options["enrolling"]
    cookie = workspace.unlock(registration(options["options"])).split(";")[0]
    assert workspace.allowed(cookie)
    workspace.lock()
    assert disconnected and not workspace.allowed(cookie)
    for origin, flags in (("https://wrong.example.test", 5), (passkeys.ORIGIN, 1)):
        options = workspace.options()["options"]
        must_reject(workspace, assertion(options, origin, flags))
    options = workspace.options()["options"]
    valid = assertion(options)
    cookie = workspace.unlock(valid).split(";")[0]
    assert workspace.allowed(cookie)
    must_reject(workspace, valid)
    workspace.deadline = 0
    assert not workspace.allowed(cookie)
    assert len(disconnected) == 2

print("Passkey registration, unlock, origin checks, user verification, replay protection, and idle revocation passed.")
