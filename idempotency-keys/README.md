# Idempotency Keys Done Right

> Code for **[Idempotency Keys Done Right: Safe Retries for Payment and Webhook APIs](https://iambishal.com/articles/idempotency-keys-safe-retries-payment-webhook-apis)** on iambishal.com.
> Read the page first; this folder is its runnable companion.

| | |
|---|---|
| Type | Article |
| Tested with | Python 3.12 · FastAPI 0.167 · SQLite · last verified 2026-12-11 |
| Tests | `uv run pytest` |
| Keys | none (the payment provider is a fake) |

## What's here

| File | What it shows |
|---|---|
| `payments/store.py` | The tables: payments, idempotency keys (scoped per caller, with a request fingerprint, a random claim token and the claim's age), processed webhook events. SQLite only; the docstring lists what a PostgreSQL port changes. |
| `payments/api.py` | `POST /payments`: validate the body first, claim the key with one `INSERT … ON CONFLICT DO NOTHING`, 422 for the same key with a different body, 409 while the first request runs, takeover after a crash (compare-and-set on the claim token), replay of the stored response. `POST /webhooks/{provider}`: at-least-once delivery made harmless by the event id. |
| `tests/` | Retries, payload mismatch, an invalid body refused before any claim, caller scoping, the in-flight 409 (including during a slow provider call), a crash after the provider charged (one charge in the end), racing retries, a redelivered webhook. |

Status codes follow the IETF Idempotency-Key header draft (400 missing, 409 in flight,
422 reused with a different payload).

## Run it

```bash
uv sync
uv run pytest
```

## Licence

MIT, see the repository's `LICENSE`.
