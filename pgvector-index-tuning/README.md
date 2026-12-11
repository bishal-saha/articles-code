# pgvector Index Tuning

> Code for **[pgvector Index Tuning: HNSW vs IVFFlat, Recall, and the Filters That Break Them](https://iambishal.com/articles/pgvector-hnsw-vs-ivfflat-recall-filters)** on iambishal.com.
> Read the page first; this folder is its runnable companion.

| | |
|---|---|
| Type | Article |
| Tested with | Python 3.12 · PostgreSQL 18.7 · pgvector 0.8.1 · psycopg 3 · last verified 2026-12-11 |
| Run | `DATABASE_URL=… uv run python -m tuning.bench` |
| Tests | `DATABASE_URL=… uv run pytest` (they skip without a database) |
| Keys | none; a **throwaway** PostgreSQL database with the `vector` extension available |

## What's here

`tuning/bench.py` loads 20,000 clustered 64-dimension vectors with a `tenant` column (100
tenants, so `tenant = x` keeps about 1% of rows), then compares approximate results with an
exact scan of the same query (recall@10) for HNSW and IVFFlat at several settings, with and
without the filter, with and without iterative index scans, and with a B-tree on `tenant`.

Every setting is set explicitly per query (`SET LOCAL`), so the results don't depend on the
defaults, which pgvector 1.0 changed (iterative scans on by default for HNSW, `ivfflat.probes`
defaulting to `sqrt(lists)`).

Index builds are randomized, so recall moves by a few thousandths between runs; the tests
check directions and floors, not exact values. The numbers are for synthetic data on one
machine: use the method on your own data and queries.

## Run it

```bash
createdb pgvector_tuning   # throwaway; the benchmark creates and drops its own table
uv sync
DATABASE_URL=postgresql://user:pass@localhost:5432/pgvector_tuning uv run python -m tuning.bench
```

## Licence

MIT, see the repository's `LICENSE`.
