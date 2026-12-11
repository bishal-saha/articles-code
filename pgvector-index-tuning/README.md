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

`results-2026-12-11.txt` is the 2026-12-11 run (PostgreSQL 18.7, pgvector 0.8.1). After that run,
two output labels were corrected by hand and in `bench.py`; no number was changed and the
benchmark was not rerun. The old `btree on tenant + exact sort (planner's choice)` line is now
`filtered, btree + ivfflat, planner's choice` (the planner used the IVFFlat index, so the row
repeats the IVFFlat probes=1 result), and the planner flag, once printed as a fake
`recall@10 1.000 rows 0.00`, now prints `yes`/`no`.

Not measured: index build time, index size or memory, query latency, writes after the build,
other `m`/`ef_construction`/`lists` values, and the filtered `ef_search=100` + `strict_order`
combination.

## Run it

```bash
createdb pgvector_tuning   # throwaway; the benchmark creates and drops its own table
uv sync
DATABASE_URL=postgresql://user:pass@localhost:5432/pgvector_tuning uv run python -m tuning.bench
```

## Licence

MIT, see the repository's `LICENSE`.
