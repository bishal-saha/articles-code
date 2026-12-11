"""A small, repeatable recall benchmark for pgvector.

    DATABASE_URL=postgresql://.../pgvector_tuning uv run python -m tuning.bench

Loads N clustered vectors with a `tenant` column (100 tenants, so `tenant = x` keeps about 1%
of rows), then compares approximate results with an exact scan of the same query. Recall@k =
the share of the exact top k that the index query also returned. Numbers are for this
synthetic data on your machine; the point is the method and the direction of each change.
"""

from __future__ import annotations

import os
from collections.abc import Iterable
from dataclasses import dataclass

import numpy as np
import psycopg

DIM = 64
TENANTS = 100
K = 10


def vec(v: Iterable[float]) -> str:
    return "[" + ",".join(f"{x:.5f}" for x in v) + "]"


def make_data(n: int, seed: int = 7) -> tuple[np.ndarray, np.ndarray]:
    """Clustered unit vectors (real embeddings cluster too) and a tenant per row."""
    rng = np.random.default_rng(seed)
    centres = rng.normal(size=(400, DIM))
    rows = centres[rng.integers(0, 400, n)] + rng.normal(scale=0.6, size=(n, DIM))
    rows /= np.linalg.norm(rows, axis=1, keepdims=True)
    return rows.astype(np.float32), rng.integers(0, TENANTS, n)


def load(conn: psycopg.Connection, rows: np.ndarray, tenants: np.ndarray) -> None:
    conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
    conn.execute("DROP TABLE IF EXISTS items")
    conn.execute(
        f"CREATE TABLE items (id int PRIMARY KEY, tenant int NOT NULL, embedding vector({DIM}))"
    )
    with conn.cursor().copy("COPY items (id, tenant, embedding) FROM STDIN") as copy:
        for i, (row, tenant) in enumerate(zip(rows, tenants, strict=True)):
            copy.write_row((i, int(tenant), vec(row)))
    conn.execute("ANALYZE items")


def build_index(conn: psycopg.Connection, kind: str, **params: int) -> None:
    conn.execute("DROP INDEX IF EXISTS items_embedding_idx")
    opts = ", ".join(f"{k} = {v}" for k, v in params.items())
    conn.execute(
        f"CREATE INDEX items_embedding_idx ON items USING {kind} (embedding vector_cosine_ops)"
        + (f" WITH ({opts})" if opts else "")
    )


def search(
    conn: psycopg.Connection, q: np.ndarray, tenant: int | None, settings: dict[str, str]
) -> list[int]:
    """One query, in its own transaction so SET LOCAL settings apply to it alone."""
    where = "WHERE tenant = %(t)s" if tenant is not None else ""
    with conn.transaction():
        for name, value in settings.items():
            conn.execute(f"SET LOCAL {name} = {value}")
        rows = conn.execute(
            f"SELECT id FROM items {where} ORDER BY embedding <=> %(q)s::vector LIMIT {K}",
            {"q": vec(q), "t": tenant},
        ).fetchall()
    return [r[0] for r in rows]


def exact(conn: psycopg.Connection, q: np.ndarray, tenant: int | None) -> list[int]:
    return search(conn, q, tenant, {"enable_indexscan": "off", "enable_bitmapscan": "off"})


@dataclass(frozen=True)
class Result:
    recall: float  # mean recall@K over the queries
    rows: float  # mean rows returned (K when the query filled its LIMIT)


def measure(conn, queries, tenants, settings, truth) -> Result:
    recalls, counts = [], []
    for q, t, want in zip(queries, tenants, truth, strict=True):
        got = search(conn, q, t, settings)
        counts.append(len(got))
        recalls.append(len(set(got) & set(want)) / len(want) if want else 1.0)
    return Result(round(float(np.mean(recalls)), 3), round(float(np.mean(counts)), 2))


def uses_index(conn: psycopg.Connection, q: np.ndarray, tenant: int | None) -> bool:
    where = f"WHERE tenant = {int(tenant)}" if tenant is not None else ""
    plan = conn.execute(
        f"EXPLAIN SELECT id FROM items {where} ORDER BY embedding <=> %s::vector LIMIT {K}",
        (vec(q),),
    ).fetchall()
    return any("items_embedding_idx" in line[0] for line in plan)


def run(url: str, n: int = 20_000, n_queries: int = 50) -> dict[str, Result | bool]:
    # Queries come from the same distribution as the rows (then held out), as real
    # questions land near real documents. Queries from elsewhere make every index look bad.
    everything, all_tenants = make_data(n + n_queries)
    rows, tenants, queries = everything[:n], all_tenants[:n], everything[n:]
    qt = [int(t) for t in np.random.default_rng(3).integers(0, TENANTS, n_queries)]
    out: dict[str, Result | bool] = {}
    with psycopg.connect(url, autocommit=True) as conn:
        load(conn, rows, tenants)
        plain = [exact(conn, q, None) for q in queries]
        filtered = [exact(conn, q, t) for q, t in zip(queries, qt, strict=True)]
        none = [None] * n_queries

        build_index(conn, "hnsw", m=16, ef_construction=64)
        assert uses_index(conn, queries[0], qt[0]), "the planner must use the HNSW index here"
        for ef in (10, 40, 100):
            out[f"hnsw ef_search={ef}"] = measure(
                conn, queries, none, {"hnsw.ef_search": str(ef)}, plain
            )
        out["hnsw filtered, ef_search=40"] = measure(
            conn, queries, qt, {"hnsw.ef_search": "40"}, filtered
        )
        out["hnsw filtered, ef_search=100"] = measure(
            conn, queries, qt, {"hnsw.ef_search": "100"}, filtered
        )
        for mode in ("strict_order", "relaxed_order"):
            out[f"hnsw filtered, iterative {mode}"] = measure(
                conn, queries, qt, {"hnsw.ef_search": "40", "hnsw.iterative_scan": mode}, filtered
            )

        build_index(conn, "ivfflat", lists=n // 1000)  # rows / 1000 for up to 1M rows
        for probes in (1, 5, 20):
            out[f"ivfflat lists={n // 1000} probes={probes}"] = measure(
                conn, queries, none, {"ivfflat.probes": str(probes)}, plain
            )
        out["ivfflat filtered, probes=1"] = measure(
            conn, queries, qt, {"ivfflat.probes": "1"}, filtered
        )
        out["ivfflat filtered, iterative relaxed_order"] = measure(
            conn,
            queries,
            qt,
            {"ivfflat.probes": "1", "ivfflat.iterative_scan": "relaxed_order"},
            filtered,
        )
        out["ivfflat filtered, iterative relaxed_order, probes=5"] = measure(
            conn,
            queries,
            qt,
            {"ivfflat.probes": "5", "ivfflat.iterative_scan": "relaxed_order"},
            filtered,
        )

        # A selective filter with its own B-tree index: the planner can skip the vector index,
        # read that tenant's ~1% of rows and sort them exactly.
        conn.execute("CREATE INDEX items_tenant_idx ON items (tenant)")
        conn.execute("ANALYZE items")
        # Same query with both indexes present: whichever the planner picks. The flag line
        # says whether that was the vector index (if so, this row repeats an IVFFlat result).
        out["filtered, btree + ivfflat, planner's choice"] = measure(
            conn, queries, qt, {}, filtered
        )
        out["  ...planner used the ivfflat index"] = uses_index(conn, queries[0], qt[0])
        conn.execute("DROP INDEX items_embedding_idx")  # what the B-tree path gives
        out["btree on tenant + exact sort (no vector index)"] = measure(
            conn, queries, qt, {}, filtered
        )
        conn.execute("DROP TABLE items")
    return out


def line(name: str, r: Result | bool) -> str:
    """One output line: recall and rows for a measurement, yes/no for a planner flag."""
    if isinstance(r, bool):
        return f"{name:45} {'yes' if r else 'no'}"
    return f"{name:45} recall@{K} {r.recall:.3f}   rows {r.rows:5.2f}"


def main() -> None:
    url = os.environ["DATABASE_URL"]
    for name, r in run(url).items():
        print(line(name, r))


if __name__ == "__main__":
    main()
