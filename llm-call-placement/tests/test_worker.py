from placement.retry import ProviderError
from placement.runs import RunStore
from placement.worker import work_one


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
