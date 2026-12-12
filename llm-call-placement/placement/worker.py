"""A queue worker: claim a run, call the model, retry only what is worth retrying."""

from __future__ import annotations

import logging
from collections.abc import Callable

from placement.retry import ATTEMPTS, ProviderError, is_retryable, retry_delay_s
from placement.runs import Run, RunStore

log = logging.getLogger(__name__)

Model = Callable[[dict], str]


def public_error(error: BaseException) -> str:
    """What the run row (and so the UI) may show: a provider status, never raw exception text."""
    if isinstance(error, ProviderError):
        return str(error)
    log.error("run failed", exc_info=error)
    return "unexpected error (details in the server log)"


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
            store.finish(run.id, error=public_error(error))
            return store.get(run.id)
        store.finish(run.id, result=text)
        return store.get(run.id)


def handle_job(
    store: RunStore, model: Model, run_id: str, *, now: Callable[[], float]
) -> float | None:
    """One delivery of a queue job that carries a run id (the BullMQ shape).

    Returns the delay after which the queue should deliver the job again, or None when the
    job is done. A redelivered job whose run is already running or finished claims nothing.
    Before asking for a delayed retry, the run goes back to `queued`, so that retry can claim it.
    """
    run = store.claim(now=now(), run_id=run_id)
    if run is None:
        return None
    try:
        text = model(run.input)
    except Exception as error:  # noqa: BLE001 - every failure is recorded on the run
        if is_retryable(error) and run.attempts < ATTEMPTS:
            store.requeue(run.id)
            return retry_delay_s(run.attempts, error)
        store.finish(run.id, error=public_error(error))
        return None
    store.finish(run.id, result=text)
    return None
