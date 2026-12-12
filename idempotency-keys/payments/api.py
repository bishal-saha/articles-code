"""POST /payments with an Idempotency-Key, and POST /webhooks deduplicated by event id.

The three rules the article argues for:
1. Store the key first, atomically: the INSERT either claims the key or tells you it exists.
2. Bind the key to the request: the same key with a different body is an error, not a replay.
3. Hold the in-flight window: a retry while the first request still runs gets 409, and a key
   whose first request died (lock older than LOCK_TIMEOUT_S) can be taken over.
Status codes follow the IETF Idempotency-Key header draft: 400 missing, 409 in flight,
422 reused with a different payload. A body that fails validation is a 422 before any key
is claimed, so it holds nothing.

The handlers are plain `def`: the database calls and the provider call block, so FastAPI
runs them in its threadpool and a retry can get its 409 while the first request works.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from collections.abc import Callable
from typing import Any

from fastapi import FastAPI, Header
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from payments.store import Store

LOCK_TIMEOUT_S = 60.0


class PaymentIn(BaseModel):
    model_config = ConfigDict(extra="forbid")  # an unknown field is a 422, not ignored

    amount_cents: int = Field(gt=0)


def fingerprint(method: str, path: str, fields: dict[str, Any]) -> str:
    canonical = json.dumps(fields, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(f"{method} {path}\n{canonical}".encode()).hexdigest()


def in_progress() -> JSONResponse:
    return JSONResponse(
        {"error": "A request with this Idempotency-Key is in progress"},
        status_code=409,
        headers={"Retry-After": "1"},
    )


def create_app(
    store: Store,
    *,
    now: Callable[[], float],
    charge: Callable[[str, int, str], None] = lambda customer, cents, key: None,
) -> FastAPI:
    app = FastAPI()

    @app.post("/payments")
    def create_payment(
        payment: PaymentIn,  # validated before the key is claimed
        customer: str = Header(alias="X-Customer"),  # stands in for the authenticated caller
        key: str | None = Header(default=None, alias="Idempotency-Key"),
    ) -> JSONResponse:
        if not key:
            return JSONResponse({"error": "Idempotency-Key header is required"}, status_code=400)
        fp = fingerprint("POST", "/payments", payment.model_dump(exclude_unset=True))
        t = now()
        token = uuid.uuid4().hex  # this attempt's claim, compared exactly later

        # 1. Claim the key, or find out who has it. One statement, so two racing requests
        #    can't both claim it.
        with store.transaction() as db:
            claimed = db.execute(
                "INSERT INTO idempotency_keys "
                "(customer, key, fingerprint, status, claim_token, locked_at, created_at) "
                "VALUES (?, ?, ?, 'in_progress', ?, ?, ?) ON CONFLICT DO NOTHING RETURNING key",
                (customer, key, fp, token, t, t),
            ).fetchone()
            if not claimed:
                row = db.execute(
                    "SELECT fingerprint, status, response_code, response_body, "
                    "claim_token, locked_at FROM idempotency_keys WHERE customer = ? AND key = ?",
                    (customer, key),
                ).fetchone()
                if row is None:  # the holder's row isn't visible to us yet: treat as running
                    return in_progress()
                stored_fp, status, code, body, holder, locked_at = row
                if stored_fp != fp:  # 2. same key, different request
                    return JSONResponse(
                        {"error": "Idempotency-Key was used with a different request"},
                        status_code=422,
                    )
                if status == "done":  # replay, byte for byte
                    return JSONResponse(
                        json.loads(body), status_code=code, headers={"Idempotent-Replayed": "true"}
                    )
                if t - locked_at < LOCK_TIMEOUT_S:  # 3. the first request is still running
                    return in_progress()
                # The first request looks dead: take the claim over, but only if nobody else
                # did since we read it (compare-and-set on the claim token).
                took = db.execute(
                    "UPDATE idempotency_keys SET claim_token = ?, locked_at = ? "
                    "WHERE customer = ? AND key = ? AND status = 'in_progress' "
                    "AND claim_token = ?",
                    (token, t, customer, key, holder),
                ).rowcount
                if not took:
                    return in_progress()

        # The payment row and the stored response commit together. The charge itself is an
        # external call that can't join this transaction: if the process dies after it, the
        # takeover runs it again, so the provider gets a key derived from ours and must
        # deduplicate on it (payment providers document exactly this header).
        amount = payment.amount_cents
        payment_id = f"pay_{uuid.uuid4().hex[:12]}"
        response = {"id": payment_id, "amount_cents": amount, "status": "succeeded"}
        charge(customer, amount, f"{customer}:{key}")  # outside the transaction: no lock held
        with store.transaction() as db:
            # Finish only if we still hold the claim. If a takeover replaced our token,
            # the request that took over records the payment; we write nothing.
            still_ours = db.execute(
                "UPDATE idempotency_keys SET status = 'done', response_code = 201, "
                "response_body = ? "
                "WHERE customer = ? AND key = ? AND status = 'in_progress' AND claim_token = ?",
                (json.dumps(response), customer, key, token),
            ).rowcount
            if not still_ours:
                return JSONResponse(
                    {"error": "Another request with this Idempotency-Key took over"},
                    status_code=409,
                )
            db.execute(
                "INSERT INTO payments (id, customer, amount_cents, created_at) VALUES (?, ?, ?, ?)",
                (payment_id, customer, amount, t),
            )
        return JSONResponse(response, status_code=201)

    @app.post("/webhooks/{provider}")
    def webhook(provider: str, event: dict[str, Any]) -> JSONResponse:
        """Providers deliver at least once: the event id, recorded in the same transaction
        as the effect, makes the second delivery a no-op that still returns 200."""
        with store.transaction() as db:
            first = db.execute(
                "INSERT INTO processed_events (provider, event_id, processed_at) "
                "VALUES (?, ?, ?) ON CONFLICT DO NOTHING RETURNING event_id",
                (provider, event["id"], now()),
            ).fetchone()
            if first and event["type"] == "payment.succeeded":
                db.execute(
                    "INSERT INTO orders_paid (order_id, paid_count) VALUES (?, 1) "
                    "ON CONFLICT (order_id) DO UPDATE SET paid_count = orders_paid.paid_count + 1",
                    (event["order_id"],),
                )
        return JSONResponse({"received": True, "duplicate": not first})

    return app
