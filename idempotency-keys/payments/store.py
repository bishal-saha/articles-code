"""The database: payments, idempotency keys and processed webhook events (SQLite here; the
statements carry over to PostgreSQL)."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS payments (
    id TEXT PRIMARY KEY,
    customer TEXT NOT NULL,
    amount_cents INTEGER NOT NULL,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS idempotency_keys (
    customer TEXT NOT NULL,            -- keys are scoped to whoever sent them
    key TEXT NOT NULL,
    fingerprint TEXT NOT NULL,         -- hash of method, path and body
    status TEXT NOT NULL,              -- in_progress | done
    response_code INTEGER,
    response_body TEXT,
    locked_at REAL NOT NULL,
    created_at REAL NOT NULL,
    PRIMARY KEY (customer, key)
);
CREATE TABLE IF NOT EXISTS processed_events (
    provider TEXT NOT NULL,
    event_id TEXT NOT NULL,
    processed_at REAL NOT NULL,
    PRIMARY KEY (provider, event_id)
);
CREATE TABLE IF NOT EXISTS orders_paid (
    order_id TEXT PRIMARY KEY,
    paid_count INTEGER NOT NULL DEFAULT 0
);
"""


class Store:
    def __init__(self, path: Path | str) -> None:
        self.db = sqlite3.connect(path, isolation_level=None, check_same_thread=False, timeout=10)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript(SCHEMA)

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield self.db
        except BaseException:
            self.db.execute("ROLLBACK")
            raise
        self.db.execute("COMMIT")

    def close(self) -> None:
        self.db.close()
