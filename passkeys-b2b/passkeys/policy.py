"""Which ways in a user has, per tenant. The rollout rule that prevents lock-outs: a tenant can
enforce passkeys, but a user is only held to it once they have a way back in (two passkeys,
or one plus unused recovery codes); until then they are asked to enrol, not refused."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class Rollout(StrEnum):
    OFF = "off"
    OPTIONAL = "optional"  # offered after sign-in
    DEFAULT = "default"  # offered first at sign-in; password still works
    ENFORCED = "enforced"  # password refused for users who are ready


@dataclass(frozen=True)
class TenantPolicy:
    rollout: Rollout = Rollout.OPTIONAL
    sso_enforced: bool = False  # sign-in goes through the tenant's IdP (SAML/OIDC)
    allow_synced: bool = True  # False: device-bound passkeys only


@dataclass(frozen=True)
class UserState:
    passkeys: int
    recovery_codes_left: int
    break_glass: bool = False  # a tenant admin kept outside SSO for when the IdP is down


def ready_for_enforcement(user: UserState) -> bool:
    return user.passkeys >= 2 or (user.passkeys >= 1 and user.recovery_codes_left > 0)


def sign_in_methods(policy: TenantPolicy, user: UserState) -> list[str]:
    """The methods offered, in order. 'enrol' means: let them in, then ask for a passkey."""
    if policy.sso_enforced and not user.break_glass:
        return ["sso"]  # the IdP decides; passkeys belong there (or to its own MFA)
    if policy.rollout is Rollout.OFF or user.passkeys == 0:
        if policy.rollout in (Rollout.DEFAULT, Rollout.ENFORCED):
            return ["password", "enrol"]
        return ["password"]
    if policy.rollout is Rollout.ENFORCED and ready_for_enforcement(user):
        return ["passkey", "recovery_code"]
    if policy.rollout is Rollout.ENFORCED:
        return ["passkey", "password", "enrol"]  # not ready: add a second way in first
    if policy.rollout is Rollout.DEFAULT:
        return ["passkey", "password"]
    return ["password", "passkey"]
