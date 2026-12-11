"""A queue worker: claim a run, call the model, retry only what is worth retrying."""

from __future__ import annotations

from collections.abc import Callable

from placement.retry import ATTEMPTS, is_retryable, retry_delay_s
from placement.runs import Run, RunStore

Model = Callable[[dict], str]


def work_one(
    store: RunStore,
    model: Model,
    *,
    now: Callable[[], float],
    sleep: Callable[[float], None],
) -> Run | None:
    """Process one queued run to the end. Returns the finished run, or None if none was queued.

    A real queue (BullMQ, Celery, SQS) would schedule the retry as a delayed job instead of
    sleeping in the worker; the decision of *whether* to retry and *how long* to wait is the same.
    """
    run = store.claim(now=now())
    if run is None:
        return None
    attempts = run.attempts
    while True:
        try:
            text = model(run.input)
        except Exception as error:  # noqa: BLE001 - every failure is recorded on the run
            if is_retryable(error) and attempts < ATTEMPTS:
                sleep(retry_delay_s(attempts, error))
                attempts += 1
                store.heartbeat(run.id, now=now())
                continue
            store.finish(run.id, error=str(error))
            return store.get(run.id)
        store.finish(run.id, result=text)
        return store.get(run.id)
