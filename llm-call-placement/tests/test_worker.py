from placement.retry import ProviderError
from placement.runs import RunStore
from placement.worker import handle_job, work_one


def flaky(failures: list[BaseException]):
    calls = []

    def model(input: dict) -> str:
        calls.append(input)
        if failures:
            raise failures.pop(0)
        return "a draft"

    return model, calls


def test_an_overload_is_retried_after_the_providers_delay(tmp_path) -> None:
    store = RunStore(tmp_path / "runs.db")
    store.start("draft", {"item": 1}, owner="ana", now=0)
    model, calls = flaky([ProviderError(529, retry_after_s=20)])
    waits: list[float] = []
    run = work_one(store, model, now=lambda: 0, sleep=waits.append)
    assert (run.status, run.result, len(calls), waits) == ("succeeded", "a draft", 2, [20])


def test_a_bad_request_fails_at_once_and_costs_one_call(tmp_path) -> None:
    store = RunStore(tmp_path / "runs.db")
    store.start("draft", {}, owner="ana", now=0)
    model, calls = flaky([ProviderError(400)])
    run = work_one(store, model, now=lambda: 0, sleep=lambda s: None)
    assert (run.status, len(calls)) == ("failed", 1)


def test_retries_stop_after_three_attempts(tmp_path) -> None:
    store = RunStore(tmp_path / "runs.db")
    store.start("draft", {}, owner="ana", now=0)
    model, calls = flaky([ProviderError(503) for _ in range(5)])
    waits: list[float] = []
    run = work_one(store, model, now=lambda: 0, sleep=waits.append)
    assert (run.status, len(calls), waits) == ("failed", 3, [15, 30])


def test_an_empty_queue_does_nothing(tmp_path) -> None:
    assert work_one(RunStore(tmp_path / "r.db"), lambda i: "x", now=lambda: 0, sleep=print) is None


def test_a_queue_job_asks_for_a_delayed_retry_and_the_retry_can_claim_the_run(tmp_path) -> None:
    store = RunStore(tmp_path / "runs.db")
    run = store.start("draft", {}, owner="ana", now=0)
    model, calls = flaky([ProviderError(529, retry_after_s=20)])
    assert handle_job(store, model, run.id, now=lambda: 0) == 20
    assert store.get(run.id).status == "queued"
    assert handle_job(store, model, run.id, now=lambda: 20) is None
    assert (store.get(run.id).status, len(calls)) == ("succeeded", 2)


def test_a_redelivered_job_for_a_running_run_makes_no_call(tmp_path) -> None:
    store = RunStore(tmp_path / "runs.db")
    run = store.start("draft", {}, owner="ana", now=0)
    store.claim(now=0, run_id=run.id)  # the first delivery is still calling the model
    model, calls = flaky([])
    assert handle_job(store, model, run.id, now=lambda: 5) is None
    assert calls == []


def test_unexpected_errors_reach_the_row_without_their_text(tmp_path) -> None:
    store = RunStore(tmp_path / "runs.db")
    run = store.start("draft", {}, owner="ana", now=0)
    model, _ = flaky([RuntimeError("password=hunter2 at db-internal:5432")])
    handle_job(store, model, run.id, now=lambda: 0)
    assert store.get(run.id).error == "unexpected error (details in the server log)"
