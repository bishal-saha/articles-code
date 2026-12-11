from passkeys.policy import Rollout, TenantPolicy, UserState, sign_in_methods
from passkeys.recovery import new_codes, redeem

NEW = UserState(passkeys=0, recovery_codes_left=0)
ONE = UserState(passkeys=1, recovery_codes_left=0)
READY = UserState(passkeys=1, recovery_codes_left=10)


def test_enforcement_never_locks_out_a_user_without_a_way_back_in() -> None:
    enforced = TenantPolicy(rollout=Rollout.ENFORCED)
    assert sign_in_methods(enforced, NEW) == ["password", "enrol"]
    assert sign_in_methods(enforced, ONE) == ["passkey", "password", "enrol"]
    assert sign_in_methods(enforced, READY) == ["passkey", "recovery_code"]
    assert sign_in_methods(enforced, UserState(passkeys=2, recovery_codes_left=0)) == [
        "passkey",
        "recovery_code",
    ]


def test_rollout_stages() -> None:
    assert sign_in_methods(TenantPolicy(rollout=Rollout.OPTIONAL), ONE) == ["password", "passkey"]
    assert sign_in_methods(TenantPolicy(rollout=Rollout.DEFAULT), ONE) == ["passkey", "password"]
    assert sign_in_methods(TenantPolicy(rollout=Rollout.DEFAULT), NEW) == ["password", "enrol"]


def test_sso_tenants_sign_in_at_their_idp_except_break_glass_admins() -> None:
    sso = TenantPolicy(rollout=Rollout.ENFORCED, sso_enforced=True)
    assert sign_in_methods(sso, READY) == ["sso"]
    admin = UserState(passkeys=2, recovery_codes_left=10, break_glass=True)
    assert sign_in_methods(sso, admin) == ["passkey", "recovery_code"]


def test_recovery_codes_are_single_use_and_stored_hashed() -> None:
    codes, stored = new_codes()
    assert len(codes) == len(stored) == 10 and not set(codes) & stored
    assert redeem(codes[0], stored) and not redeem(codes[0], stored)
    assert len(stored) == 9 and not redeem("not-a-code", stored)
