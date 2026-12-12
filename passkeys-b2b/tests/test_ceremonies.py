import json

import pytest
from passkeys.ceremonies import Account, PasskeyRefused, RelyingParty
from passkeys.policy import Rollout, TenantPolicy
from soft_authenticator import SoftAuthenticator
from webauthn.helpers.exceptions import InvalidAuthenticationResponse, InvalidRegistrationResponse

ORIGIN = "https://app.example.com"


def setup(**auth):
    rp = RelyingParty(rp_id="app.example.com", name="Example", origin=ORIGIN)
    account = Account(user_id=b"user-42", email="ana@acme.test", tenant_id="acme")
    return rp, account, SoftAuthenticator(ORIGIN, **auth)


def test_register_then_sign_in() -> None:
    rp, account, device = setup()
    credential = rp.finish_registration(
        account, device.create(rp.registration_options(account)), TenantPolicy()
    )
    assert credential.sign_count == 0 and not credential.synced
    used = rp.finish_authentication(
        account,
        device.get(rp.authentication_options(account), "app.example.com"),
        "acme",
        TenantPolicy(),
    )
    assert used.id == credential.id and used.sign_count == 1


def test_a_phishing_origin_is_rejected() -> None:
    rp, account, device = setup()
    rp.finish_registration(account, device.create(rp.registration_options(account)), TenantPolicy())
    fake = device.get(
        rp.authentication_options(account),
        "app.example.com",
        origin="https://app-example.login.test",
    )
    with pytest.raises(InvalidAuthenticationResponse, match="origin"):
        rp.finish_authentication(account, fake, "acme", TenantPolicy())


def test_a_reused_challenge_is_rejected() -> None:
    rp, account, device = setup()
    options = rp.registration_options(account)
    rp.finish_registration(account, device.create(options), TenantPolicy())
    with pytest.raises(KeyError):  # the challenge was consumed by the first response
        rp.finish_registration(account, device.create(options), TenantPolicy())


def test_user_verification_is_required() -> None:
    rp, account, device = setup(verify_user=False)
    with pytest.raises(InvalidRegistrationResponse, match="[Vv]erif"):
        rp.finish_registration(
            account, device.create(rp.registration_options(account)), TenantPolicy()
        )


def test_a_tenant_can_refuse_synced_passkeys() -> None:
    rp, account, device = setup(synced=True)
    with pytest.raises(PasskeyRefused, match="device-bound"):
        rp.finish_registration(
            account,
            device.create(rp.registration_options(account)),
            TenantPolicy(allow_synced=False),
        )
    rp2, account2, device2 = setup(synced=True)
    assert rp2.finish_registration(
        account2, device2.create(rp2.registration_options(account2)), TenantPolicy()
    ).synced


def test_usernameless_sign_in_finds_the_account_from_the_passkey() -> None:
    rp, account, device = setup()
    rp.finish_registration(account, device.create(rp.registration_options(account)), TenantPolicy())
    session_id, options = rp.discoverable_authentication_options()
    assert not json.loads(options).get("allowCredentials")  # no account, so nothing to list
    found, used = rp.finish_discoverable_authentication(
        session_id,
        device.get(options, "app.example.com"),
        "acme",
        TenantPolicy(),
        {account.user_id: account},
    )
    assert found is account and used.sign_count == 1


def test_usernameless_sign_in_is_refused_on_another_tenant() -> None:
    rp, account, device = setup()
    rp.finish_registration(account, device.create(rp.registration_options(account)), TenantPolicy())
    session_id, options = rp.discoverable_authentication_options()
    with pytest.raises(PasskeyRefused, match="organisation"):
        rp.finish_discoverable_authentication(
            session_id,
            device.get(options, "app.example.com"),
            "globex",
            TenantPolicy(),
            {account.user_id: account},
        )


def test_sso_enforced_tenants_refuse_app_passkeys_except_break_glass() -> None:
    sso = TenantPolicy(rollout=Rollout.ENFORCED, sso_enforced=True)
    rp, account, device = setup()
    with pytest.raises(PasskeyRefused, match="identity provider"):
        rp.finish_registration(account, device.create(rp.registration_options(account)), sso)
    rp.finish_registration(account, device.create(rp.registration_options(account)), TenantPolicy())
    session_id, options = rp.discoverable_authentication_options()
    with pytest.raises(PasskeyRefused, match="identity provider"):
        rp.finish_discoverable_authentication(
            session_id,
            device.get(options, "app.example.com"),
            "acme",
            sso,
            {account.user_id: account},
        )
    rp2, admin, device2 = setup()
    admin.break_glass = True
    assert rp2.finish_registration(admin, device2.create(rp2.registration_options(admin)), sso)


def test_account_first_sign_in_enforces_the_same_tenant_rules() -> None:
    rp, account, device = setup()
    rp.finish_registration(account, device.create(rp.registration_options(account)), TenantPolicy())
    sso = TenantPolicy(sso_enforced=True)
    with pytest.raises(PasskeyRefused, match="identity provider"):
        rp.finish_authentication(
            account, device.get(rp.authentication_options(account), "app.example.com"), "acme", sso
        )
    with pytest.raises(PasskeyRefused, match="organisation"):
        rp.finish_authentication(
            account,
            device.get(rp.authentication_options(account), "app.example.com"),
            "other-tenant",
            TenantPolicy(),
        )
