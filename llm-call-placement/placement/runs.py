"""Run rows for LLM work done in a queue worker.

The HTTP request only creates a row and returns its id; a worker claims queued rows, keeps a
heartbeat while the model call runs, and writes the result. A sweeper fails runs whose
heartbeat stopped (the worker died mid-call), so nothing stays "running" forever.
"""

from __future__ import annotations

import json
import sqlite3
import uuid
from dataclasses import dataclass
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY,
    kind TEXT NOT NULL,
    input TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'queued',  -- queued | running | succeeded | failed
    attempts INTEGER NOT NULL DEFAULT 0,
    result TEXT,
    error TEXT,
    owner TEXT NOT NULL,                    -- the caller: user, API client or tenant
    idempotency_key TEXT,
    heartbeat_at REAL,
    created_at REAL NOT NULL
);
-- One run per caller and key; rows without a key are not constrained. Keys are scoped to the
-- caller, so one caller can't fetch another's run by guessing or reusing a key.
CREATE UNIQUE INDEX IF NOT EXISTS uq_runs_idempotency
    ON runs (owner, idempotency_key) WHERE idempotency_key IS NOT NULL;
"""


@dataclass(frozen=True)
class Run:
    id: str
    kind: str
    input: dict
    status: str
    attempts: int
    result: str | None
    error: str | None
    idempotency_key: str | None


class RunStore:
    def __init__(self, path: Path | str) -> None:
        # isolation_level=None: autocommit, so each statement is its own transaction.
        self.db = sqlite3.connect(path, isolation_level=None, check_same_thread=False, timeout=10)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript(SCHEMA)

    def close(self) -> None:
        self.db.close()

    def get(self, run_id: str) -> Run:
        row = self.db.execute(
            "SELECT id, kind, input, status, attempts, result, error, idempotency_key "
            "FROM runs WHERE id = ?",
            (run_id,),
        ).fetchone()
        if row is None:
            raise KeyError(run_id)
        return Run(row[0], row[1], json.loads(row[2]), *row[3:])

    def start(
        self,
        kind: str,
        input: dict,
        *,
        owner: str,
        now: float,
        idempotency_key: str | None = None,
    ) -> Run:
        """Create a queued run, or return the one this key already started.

        Lookup first for the common repeat; the unique index settles the race when two
        identical requests both miss the lookup: the loser's insert fails and it returns
        the winner's run.
        """
        if idempotency_key:
            existing = self._by_key(owner, idempotency_key)
            if existing:
                return existing
        run_id = f"run_{uuid.uuid4().hex[:12]}"
        try:
            self.db.execute(
                "INSERT INTO runs (id, kind, input, owner, idempotency_key, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (run_id, kind, json.dumps(input), owner, idempotency_key, now),
            )
        except sqlite3.IntegrityError:
            if idempotency_key:
                winner = self._by_key(owner, idempotency_key)
                if winner:
                    return winner
            raise
        return self.get(run_id)

    def _by_key(self, owner: str, key: str) -> Run | None:
        row = self.db.execute(
            "SELECT id FROM runs WHERE owner = ? AND idempotency_key = ?", (owner, key)
        ).fetchone()
        return self.get(row[0]) if row else None

    def claim(self, *, now: float, run_id: str | None = None) -> Run | None:
        """Move one queued run to running: the given one, else the oldest. None if none is queued.

        `status = 'queued'` is checked by the UPDATE itself, not only by the subquery, so two
        workers can never both claim one run. (In PostgreSQL, also add FOR UPDATE SKIP LOCKED
        to the subquery so concurrent workers pick different rows instead of colliding.)
        """
        oldest = "(SELECT id FROM runs WHERE status = 'queued' ORDER BY created_at LIMIT 1)"
        target = "?" if run_id else oldest
        row = self.db.execute(
            "UPDATE runs SET status = 'running', attempts = attempts + 1, heartbeat_at = ? "
            f"WHERE id = {target} AND status = 'queued' RETURNING id",
            (now, run_id) if run_id else (now,),
        ).fetchone()
        return self.get(row[0]) if row else None

    def heartbeat(self, run_id: str, *, now: float) -> None:
        self.db.execute(
            "UPDATE runs SET heartbeat_at = ? WHERE id = ? AND status = 'running'", (now, run_id)
        )

    def requeue(self, run_id: str) -> None:
        """Put a running run back to queued, so a delayed retry of its job can claim it."""
        self.db.execute(
            "UPDATE runs SET status = 'queued' WHERE id = ? AND status = 'running'", (run_id,)
        )

    def finish(self, run_id: str, *, result: str | None = None, error: str | None = None) -> None:
        """Record the outcome only while the run is still running: a slow worker whose run was
        swept can't overwrite the sweeper's `failed`."""
        status = "failed" if error else "succeeded"
        self.db.execute(
            "UPDATE runs SET status = ?, result = ?, error = ? WHERE id = ? AND status = 'running'",
            (status, result, error, run_id),
        )

    def sweep(self, *, now: float, stale_after_s: float) -> list[str]:
        """Fail running runs whose heartbeat is older than stale_after_s; return their ids."""
        rows = self.db.execute(
            "UPDATE runs SET status = 'failed', error = 'worker stopped responding' "
            "WHERE status = 'running' AND heartbeat_at < ? RETURNING id",
            (now - stale_after_s,),
        ).fetchall()
        return sorted(r[0] for r in rows)
