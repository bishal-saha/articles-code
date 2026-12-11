"""A software authenticator for tests: makes the same bytes a browser and a security key or
platform authenticator would, so the server's real verification code runs on them."""

from __future__ import annotations

import base64
import hashlib
import json
import secrets
import struct

import cbor2
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec

UP, UV, BE, BS, AT = 0x01, 0x04, 0x08, 0x10, 0x40


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


class SoftAuthenticator:
    def __init__(self, origin: str, *, synced: bool = False, verify_user: bool = True) -> None:
        self.origin = origin
        self.synced = synced
        self.verify_user = verify_user
        self.keys: dict[bytes, ec.EllipticCurvePrivateKey] = {}
        self.user_handles: dict[bytes, str] = {}  # discoverable: the passkey knows its user
        self.counter = 0

    def _flags(self, extra: int = 0) -> int:
        flags = UP | extra
        if self.verify_user:
            flags |= UV
        if self.synced:
            flags |= BE | BS
        return flags

    def _client_data(self, kind: str, options: dict, origin: str | None) -> bytes:
        return json.dumps(
            {
                "type": kind,
                "challenge": options["challenge"],
                "origin": origin or self.origin,
                "crossOrigin": False,
            }  # fmt: skip
        ).encode()

    def create(self, options_json: str, *, origin: str | None = None) -> dict:
        options = json.loads(options_json)
        rp_id = options["rp"]["id"]
        key = ec.generate_private_key(ec.SECP256R1())
        cred_id = secrets.token_bytes(16)
        self.keys[cred_id] = key
        self.user_handles[cred_id] = options["user"]["id"]
        nums = key.public_key().public_numbers()
        cose = cbor2.dumps({1: 2, 3: -7, -1: 1, -2: nums.x.to_bytes(32), -3: nums.y.to_bytes(32)})
        auth_data = (
            hashlib.sha256(rp_id.encode()).digest()
            + bytes([self._flags(AT)])
            + struct.pack(">I", self.counter)
            + bytes(16)  # AAGUID: none disclosed
            + struct.pack(">H", len(cred_id))
            + cred_id
            + cose
        )
        attestation = cbor2.dumps({"fmt": "none", "attStmt": {}, "authData": auth_data})
        return {
            "id": b64url(cred_id),
            "rawId": b64url(cred_id),
            "type": "public-key",
            "response": {
                "clientDataJSON": b64url(self._client_data("webauthn.create", options, origin)),
                "attestationObject": b64url(attestation),
            },
            "clientExtensionResults": {},
        }

    def get(self, options_json: str, rp_id: str, *, origin: str | None = None) -> dict:
        options = json.loads(options_json)
        cred_id, key = next(iter(self.keys.items()))
        self.counter += 1
        auth_data = (
            hashlib.sha256(rp_id.encode()).digest()
            + bytes([self._flags()])
            + struct.pack(">I", self.counter)
        )
        client_data = self._client_data("webauthn.get", options, origin)
        signature = key.sign(
            auth_data + hashlib.sha256(client_data).digest(), ec.ECDSA(hashes.SHA256())
        )
        return {
            "id": b64url(cred_id),
            "rawId": b64url(cred_id),
            "type": "public-key",
            "response": {
                "clientDataJSON": b64url(client_data),
                "authenticatorData": b64url(auth_data),
                "signature": b64url(signature),
                "userHandle": self.user_handles[cred_id],
            },
            "clientExtensionResults": {},
        }
