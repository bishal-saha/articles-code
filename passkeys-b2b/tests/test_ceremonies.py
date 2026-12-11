import pytest
from passkeys.ceremonies import Account, PasskeyRefused, RelyingParty
from passkeys.policy import TenantPolicy
from soft_authenticator import SoftAuthenticator
from webauthn.helpers.exceptions import InvalidAuthenticationResponse, InvalidRegistrationResponse

ORIGIN = "https://app.example.com"


def setup(**auth):
    rp = RelyingParty(rp_id="app.example.com", name="Example", origin=ORIGIN)
    return rp, Account(user_id=b"user-42", email="ana@acme.test"), SoftAuthenticator(ORIGIN, **auth)


def test_register_then_sign_in() -> None:
    rp, account, device = setup()
    credential = rp.finish_registration(
        account, device.create(rp.registration_options(account)), TenantPolicy()
    )
    assert credential.sign_count == 0 and not credential.synced
    used = rp.finish_authentication(
        account, device.get(rp.authentication_options(account), "app.example.com")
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
        rp.finish_authentication(account, fake)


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
