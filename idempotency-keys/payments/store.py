"""The database: payments, idempotency keys and processed webhook events.

SQLite only; the tests run here and nowhere else. A PostgreSQL port changes three things:
`timestamptz` (or `double precision`) for the time columns, never a 4-byte `real`; the
driver's placeholders (`%s` in psycopg) instead of `?`; and nothing else in the SQL, which
already qualifies `orders_paid.paid_count` in the upsert. The claim token, not a timestamp,
is what the compare-and-set compares, so it is exact on both."""

from __future__ import annotations

import sqlite3
import threading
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
    claim_token TEXT NOT NULL,         -- random per attempt; whoever holds it may finish
    response_code INTEGER,
    response_body TEXT,
    locked_at REAL NOT NULL,           -- when the current claim was taken (for its age only)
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
    """One SQLite connection per thread: FastAPI runs plain `def` handlers in a threadpool."""

    def __init__(self, path: Path | str) -> None:
        self.path = path
        self._local = threading.local()
        self._all: list[sqlite3.Connection] = []
        self._lock = threading.Lock()
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript(SCHEMA)

    @property
    def db(self) -> sqlite3.Connection:
        conn = getattr(self._local, "conn", None)
        if conn is None:
            conn = sqlite3.connect(
                self.path, isolation_level=None, check_same_thread=False, timeout=10
            )
            self._local.conn = conn
            with self._lock:
                self._all.append(conn)
        return conn

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """BEGIN IMMEDIATE takes SQLite's write lock up front, so the transaction is the only
        writer from its first statement to COMMIT."""
        db = self.db
        db.execute("BEGIN IMMEDIATE")
        try:
            yield db
        except BaseException:
            db.execute("ROLLBACK")
            raise
        db.execute("COMMIT")

    def close(self) -> None:
        with self._lock:
            for conn in self._all:
                conn.close()
            self._all.clear()
