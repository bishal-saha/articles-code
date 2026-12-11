import threading

import pytest
from fastapi.testclient import TestClient
from payments.api import LOCK_TIMEOUT_S, create_app, fingerprint
from payments.store import Store


class Provider:
    """A fake payment provider that, like real ones, deduplicates on an idempotency key."""

    def __init__(self) -> None:
        self.charges: dict[str, int] = {}
        self.calls = 0
        self.die_after_charge = False

    def charge(self, customer: str, cents: int, key: str) -> None:
        self.calls += 1
        self.charges.setdefault(key, cents)
        if self.die_after_charge:
            self.die_after_charge = False
            raise RuntimeError("process killed after the provider charged")


class Clock:
    def __init__(self) -> None:
        self.t = 1000.0

    def __call__(self) -> float:
        return self.t


@pytest.fixture
def env(tmp_path):
    store, clock, provider = Store(tmp_path / "pay.db"), Clock(), Provider()
    client = TestClient(create_app(store, now=clock, charge=provider.charge))
    return client, store, clock, provider


def pay(client, key, amount=4900, customer="acme"):
    headers = {"X-Customer": customer}
    if key:
        headers["Idempotency-Key"] = key
    return client.post("/payments", json={"amount_cents": amount}, headers=headers)


def count(store, table):
    return store.db.execute(f"SELECT count(*) FROM {table}").fetchone()[0]


def test_a_retry_replays_the_first_response(env) -> None:
    client, store, _, provider = env
    first = pay(client, "k1")
    again = pay(client, "k1")
    assert first.status_code == again.status_code == 201
    assert again.json() == first.json() and again.headers["Idempotent-Replayed"] == "true"
    assert count(store, "payments") == 1 and provider.calls == 1


def test_the_same_key_with_a_different_body_is_refused(env) -> None:
    client, store, _, _ = env
    pay(client, "k1", amount=4900)
    assert pay(client, "k1", amount=9900).status_code == 422
    assert count(store, "payments") == 1


def test_keys_are_scoped_to_the_caller(env) -> None:
    client, store, _, _ = env
    assert pay(client, "k1", customer="acme").json() != pay(client, "k1", customer="globex").json()
    assert count(store, "payments") == 2


def test_a_missing_key_is_a_400(env) -> None:
    client, *_ = env
    assert pay(client, None).status_code == 400


def test_an_invalid_body_is_refused_before_the_key_is_claimed(env) -> None:
    client, store, _, provider = env
    headers = {"X-Customer": "acme", "Idempotency-Key": "k1"}
    for bad in ({}, {"amount_cents": "lots"}, {"amount_cents": -5}, {"amount_cents": 1, "x": 1}):
        assert client.post("/payments", json=bad, headers=headers).status_code == 422
    assert client.post("/payments", content=b"{not json", headers=headers).status_code == 422
    assert count(store, "idempotency_keys") == 0 and provider.calls == 0
    assert pay(client, "k1").status_code == 201  # the corrected request goes through


def test_a_retry_while_the_first_request_runs_gets_409(env) -> None:
    client, store, clock, _ = env
    store.db.execute(  # the first request has claimed the key and is still working
        "INSERT INTO idempotency_keys "
        "(customer, key, fingerprint, status, claim_token, locked_at, created_at) "
        "SELECT 'acme', 'k1', ?, 'in_progress', 'first', ?, ?",
        (fingerprint("POST", "/payments", {"amount_cents": 4900}), clock.t, clock.t),
    )
    busy = pay(client, "k1")
    assert busy.status_code == 409 and busy.headers["Retry-After"] == "1"


def test_a_crash_after_the_charge_is_charged_once(env) -> None:
    client, store, clock, provider = env
    provider.die_after_charge = True
    crashing = TestClient(client.app, raise_server_exceptions=False)  # what a caller sees
    assert pay(crashing, "k1").status_code == 500
    # Nothing committed here, but the provider did charge. The key is still in_progress.
    assert count(store, "payments") == 0 and provider.calls == 1
    assert pay(client, "k1").status_code == 409  # too soon: maybe it's still running
    clock.t += LOCK_TIMEOUT_S + 1
    done = pay(client, "k1")  # takeover: the work runs again with the same downstream key
    assert done.status_code == 201 and count(store, "payments") == 1
    assert provider.calls == 2 and list(provider.charges.values()) == [4900]  # one charge


def test_racing_retries_make_one_payment(tmp_path) -> None:
    path, provider = tmp_path / "pay.db", Provider()
    Store(path).close()
    codes: list[int] = []
    barrier = threading.Barrier(6)

    def request() -> None:
        client = TestClient(create_app(Store(path), now=lambda: 1000.0, charge=provider.charge))
        barrier.wait()
        codes.append(pay(client, "k1").status_code)

    threads = [threading.Thread(target=request) for _ in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    store = Store(path)
    assert count(store, "payments") == 1 and provider.calls == 1
    assert sorted(set(codes)) <= [201, 409] and codes.count(201) >= 1


def test_a_slow_first_request_that_was_taken_over_writes_nothing(env) -> None:
    client, store, clock, provider = env
    outcome = {}

    def slow_charge(customer: str, cents: int, key: str) -> None:
        provider.charge(customer, cents, key)
        if "takeover" not in outcome:  # the first request stalls past the lock timeout...
            clock.t += LOCK_TIMEOUT_S + 1
            outcome["takeover"] = pay(client, "k1").status_code  # ...and a retry takes over

    slow = TestClient(create_app(store, now=clock, charge=slow_charge))
    first = pay(slow, "k1")
    assert outcome["takeover"] == 201
    assert first.status_code == 409  # the late finisher finds its claim gone
    assert count(store, "payments") == 1 and list(provider.charges.values()) == [4900]


def test_a_retry_during_a_slow_provider_call_gets_409(env) -> None:
    client, store, clock, provider = env
    charging, release = threading.Event(), threading.Event()

    def slow_charge(customer: str, cents: int, key: str) -> None:
        charging.set()
        release.wait(5)
        provider.charge(customer, cents, key)

    slow = TestClient(create_app(store, now=clock, charge=slow_charge))
    result = {}
    first = threading.Thread(target=lambda: result.setdefault("first", pay(slow, "k1")))
    first.start()
    assert charging.wait(5)
    busy = pay(client, "k1")  # the first request is inside the provider call, holding no lock
    release.set()
    first.join()
    assert busy.status_code == 409 and result["first"].status_code == 201
    assert count(store, "payments") == 1 and provider.calls == 1
