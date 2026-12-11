import threading

from placement.runs import RunStore


def test_a_repeated_key_returns_the_run_it_started(tmp_path) -> None:
    store = RunStore(tmp_path / "runs.db")
    first = store.start("draft", {"item": 1}, owner="ana", now=0, idempotency_key="k-1")
    again = store.start("draft", {"item": 1}, owner="ana", now=1, idempotency_key="k-1")
    other = store.start("draft", {"item": 1}, owner="ana", now=2, idempotency_key="k-2")
    assert again.id == first.id and other.id != first.id
    assert store.db.execute("SELECT count(*) FROM runs").fetchone()[0] == 2


def test_runs_without_a_key_are_never_merged(tmp_path) -> None:
    store = RunStore(tmp_path / "runs.db")
    a = store.start("draft", {}, owner="ana", now=0)
    b = store.start("draft", {}, owner="ana", now=0)
    assert a.id != b.id


def test_two_racing_requests_with_one_key_get_one_run(tmp_path) -> None:
    path = tmp_path / "runs.db"
    RunStore(path).close()  # create the schema once
    ids: list[str] = []
    barrier = threading.Barrier(8)

    def request() -> None:
        store = RunStore(path)  # its own connection, like its own request
        barrier.wait()
        ids.append(store.start("draft", {}, owner="ana", now=0, idempotency_key="same").id)
        store.close()

    threads = [threading.Thread(target=request) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(ids) == 8 and len(set(ids)) == 1


def test_the_sweeper_fails_runs_whose_worker_stopped(tmp_path) -> None:
    store = RunStore(tmp_path / "runs.db")
    dead = store.start("draft", {}, owner="ana", now=0)
    alive = store.start("draft", {}, owner="ana", now=1)
    assert store.claim(now=10).id == dead.id
    assert store.claim(now=10).id == alive.id
    store.heartbeat(alive.id, now=1800)
    assert store.sweep(now=10 + 1800 + 1, stale_after_s=1800) == [dead.id]
    assert store.get(dead.id).status == "failed"
    assert store.get(alive.id).status == "running"


def test_keys_are_scoped_to_the_caller(tmp_path) -> None:
    store = RunStore(tmp_path / "runs.db")
    mine = store.start("draft", {}, owner="ana", now=0, idempotency_key="k-1")
    theirs = store.start("draft", {}, owner="bo", now=0, idempotency_key="k-1")
    assert mine.id != theirs.id  # the same key from another caller is a different request


def test_a_run_is_claimed_only_from_queued(tmp_path) -> None:
    store = RunStore(tmp_path / "runs.db")
    run = store.start("draft", {}, owner="ana", now=0)
    assert store.claim(now=1, run_id=run.id).id == run.id
    assert store.claim(now=2, run_id=run.id) is None  # a redelivered job claims nothing
    store.requeue(run.id)
    assert store.claim(now=3, run_id=run.id).attempts == 2  # a requeued run can be claimed again


def test_a_swept_slow_worker_cannot_overwrite_failed(tmp_path) -> None:
    store = RunStore(tmp_path / "runs.db")
    run = store.start("draft", {}, owner="ana", now=0)
    store.claim(now=0)
    assert store.sweep(now=1801, stale_after_s=1800) == [run.id]
    store.finish(run.id, result="a late draft")
    assert (store.get(run.id).status, store.get(run.id).result) == ("failed", None)
