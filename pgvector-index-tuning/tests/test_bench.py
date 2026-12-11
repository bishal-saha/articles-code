"""Runs the benchmark against a real PostgreSQL with pgvector (DATABASE_URL), else skips.
Index builds are randomized, so the tests check directions and floors, not exact numbers."""

import os

import pytest
from tuning.bench import K, run

URL = os.environ.get("DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="set DATABASE_URL to a throwaway database")


@pytest.fixture(scope="module")
def results():
    return run(URL)


def test_more_ef_search_never_costs_recall(results) -> None:
    r = [results[f"hnsw ef_search={ef}"].recall for ef in (10, 40, 100)]
    assert r == sorted(r) and r[-1] >= 0.95


def test_a_selective_filter_starves_a_plain_hnsw_scan(results) -> None:
    # ef_search candidates come back from the index, then the WHERE removes ~99% of them.
    assert results["hnsw filtered, ef_search=40"].rows < 2
    assert results["hnsw filtered, ef_search=100"].rows < 3


def test_iterative_scans_fill_the_limit_and_restore_recall(results) -> None:
    for mode in ("strict_order", "relaxed_order"):
        r = results[f"hnsw filtered, iterative {mode}"]
        assert r.rows == K and r.recall >= 0.85


def test_iterative_ivfflat_fills_rows_but_recall_needs_probes(results) -> None:
    low = results["ivfflat filtered, iterative relaxed_order"]
    more = results["ivfflat filtered, iterative relaxed_order, probes=5"]
    assert low.rows == K and low.recall < 0.5 and more.recall > low.recall


def test_without_a_vector_index_the_filtered_query_is_exact(results) -> None:
    assert results["btree on tenant + exact sort (no vector index)"].recall == 1.0
