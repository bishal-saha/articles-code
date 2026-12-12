# Passkeys for B2B SaaS

> Code for **[Passkeys for B2B SaaS: Rolling Out WebAuthn Without Locking Users Out](https://iambishal.com/articles/passkeys-b2b-saas-rollout-without-lockouts)** on iambishal.com.
> Read the page first; this folder is its runnable companion.

| | |
|---|---|
| Type | Article |
| Tested with | Python 3.12 · py_webauthn (`webauthn`) 3.0.1 · last verified 2026-12-11 |
| Tests | `uv run pytest` |
| Keys | none |

## What's here

| File | What it shows |
|---|---|
| `passkeys/ceremonies.py` | Registration and sign-in with py_webauthn: discoverable credentials, user verification required, single-use challenges, sign counts, usernameless sign-in for autofill (checked against the resolved tenant), refusal of app passkeys in SSO-enforced tenants (except break-glass admins), and a tenant rule that can refuse synced passkeys. |
| `passkeys/policy.py` | Per-tenant rollout (off → optional → default → enforced) and SSO, with the rule that prevents lock-outs: a user is held to "passkeys only" once they have a way back in. Break-glass admins never get a password around SSO, and an admin reset retires the password. |
| `passkeys/recovery.py` | Single-use recovery codes, stored only as hashes. |
| `tests/soft_authenticator.py` | A software authenticator that produces real WebAuthn bytes (authenticator data, CBOR attestation, ES256 signatures), so the server's verification runs for real in tests. |

## Run it

```bash
uv sync
uv run pytest
```

## Licence

MIT, see the repository's `LICENSE`.
