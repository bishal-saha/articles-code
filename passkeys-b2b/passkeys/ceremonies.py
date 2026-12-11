"""Server side of the two WebAuthn ceremonies, with py_webauthn doing the verification.

Registration: options (with a fresh challenge) -> browser creates a key pair -> verify the
response, store the credential id, public key and sign count. Authentication: options ->
browser signs the challenge -> verify against the stored public key, update the count.
"""

from __future__ import annotations

import secrets
from dataclasses import dataclass, field

from webauthn import (
    generate_authentication_options,
    generate_registration_options,
    options_to_json,
    verify_authentication_response,
    verify_registration_response,
)
from webauthn.helpers.structs import (
    AuthenticatorSelectionCriteria,
    CredentialDeviceType,
    PublicKeyCredentialDescriptor,
    ResidentKeyRequirement,
    UserVerificationRequirement,
)

from passkeys.policy import TenantPolicy


class PasskeyRefused(Exception):
    pass


@dataclass
class Credential:
    id: bytes
    public_key: bytes
    sign_count: int
    synced: bool  # backup eligible: a multi-device (synced) passkey


@dataclass
class Account:
    user_id: bytes
    email: str
    credentials: list[Credential] = field(default_factory=list)


@dataclass
class RelyingParty:
    rp_id: str  # the registrable domain the passkeys are bound to, e.g. "app.example.com"
    name: str
    origin: str  # e.g. "https://app.example.com"
    challenges: dict[bytes, bytes] = field(default_factory=dict)  # user_id -> pending challenge

    def registration_options(self, account: Account) -> str:
        challenge = secrets.token_bytes(32)
        self.challenges[account.user_id] = challenge
        options = generate_registration_options(
            rp_id=self.rp_id,
            rp_name=self.name,
            user_id=account.user_id,
            user_name=account.email,
            challenge=challenge,
            authenticator_selection=AuthenticatorSelectionCriteria(
                resident_key=ResidentKeyRequirement.REQUIRED,  # discoverable: enables autofill
                user_verification=UserVerificationRequirement.REQUIRED,
            ),
            # Don't let the same authenticator register twice.
            exclude_credentials=[
                PublicKeyCredentialDescriptor(id=c.id) for c in account.credentials
            ],
        )
        return options_to_json(options)

    def finish_registration(
        self, account: Account, response: dict, policy: TenantPolicy
    ) -> Credential:
        challenge = self.challenges.pop(account.user_id)  # single use
        verified = verify_registration_response(
            credential=response,
            expected_challenge=challenge,
            expected_rp_id=self.rp_id,
            expected_origin=self.origin,
            require_user_verification=True,
        )
        synced = verified.credential_device_type == CredentialDeviceType.MULTI_DEVICE
        if synced and not policy.allow_synced:
            raise PasskeyRefused("this organisation accepts only device-bound passkeys")
        credential = Credential(
            verified.credential_id, verified.credential_public_key, verified.sign_count, synced
        )
        account.credentials.append(credential)
        return credential

    def authentication_options(self, account: Account) -> str:
        challenge = secrets.token_bytes(32)
        self.challenges[account.user_id] = challenge
        return options_to_json(
            generate_authentication_options(
                rp_id=self.rp_id,
                challenge=challenge,
                user_verification=UserVerificationRequirement.REQUIRED,
            )
        )

    def finish_authentication(self, account: Account, response: dict) -> Credential:
        challenge = self.challenges.pop(account.user_id)
        raw_id = _b64url_decode(response["rawId"])
        credential = next((c for c in account.credentials if c.id == raw_id), None)
        if credential is None:
            raise PasskeyRefused("unknown passkey for this account")
        verified = verify_authentication_response(
            credential=response,
            expected_challenge=challenge,
            expected_rp_id=self.rp_id,
            expected_origin=self.origin,
            credential_public_key=credential.public_key,
            credential_current_sign_count=credential.sign_count,
            require_user_verification=True,
        )
        credential.sign_count = verified.new_sign_count
        return credential


def _b64url_decode(value: str) -> bytes:
    from webauthn import base64url_to_bytes

    return base64url_to_bytes(value)
