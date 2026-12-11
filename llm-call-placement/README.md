# Where the LLM Call Lives

> Code for **[Where the LLM Call Lives: In the Request, a Queue Worker or a Workflow Engine](https://iambishal.com/articles/llm-call-architecture-request-queue-workflow)** on iambishal.com.
> Read the page first; this folder is its runnable companion.

| | |
|---|---|
| Type | Article |
| Tested with | Python 3.12 · FastAPI 0.167 · Starlette 1.10 · SQLite · last verified 2026-12-11 |
| Tests | `uv run pytest` |
| Keys | none (the model is a fake; no network calls) |

## What's here

| File | What it shows |
|---|---|
| `placement/inline.py` | An LLM call inside the request, streamed as Server-Sent Events. Refusals (budget, validation) happen before the stream opens, so they get a real status code. |
| `placement/runs.py` | Run rows for queued LLM work: an idempotent start (key lookup, unique partial index, the winner returned on a race), a claim that only takes `queued` runs, heartbeat, requeue, a conditional finish and a sweeper for runs whose worker died. |
| `placement/retry.py` | Which provider errors to retry (rate limit, overload, timeout, network, 5xx) and how long to wait: Retry-After first, else 15 s, 30 s, 60 s… capped at 5 minutes. |
| `placement/worker.py` | `work_one`: claims a run, calls the model and retries in-process, at most 3 attempts. `handle_job`: the queue-job shape (BullMQ), which requeues the run and returns the delay for a delayed retry. Failures reach the row as a safe message, never raw exception text. |

SQLite keeps the folder dependency-free; the same schema and statements work in PostgreSQL
(`INSERT … RETURNING`, partial unique indexes).

## Run it

```bash
uv sync
uv run pytest
```

## Licence

MIT, see the repository's `LICENSE`.
