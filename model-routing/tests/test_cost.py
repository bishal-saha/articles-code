import pytest
from routing.cost import (
    Call,
    Price,
    break_even_escalation,
    cascade_cost,
    classifier_break_even,
    classifier_cost,
    cost,
)

# Example prices only (USD per million tokens), a 5x gap like many small/large pairs.
# Cache writes at 1.25x input (a 5-minute cache), reads at 0.1x input.
# Use the provider's current pricing page for real numbers.
SMALL = Price(input=1.0, output=5.0, cache_read=0.1, cache_write=1.25)
LARGE = Price(input=5.0, output=25.0, cache_read=0.5, cache_write=6.25)
REQUEST = Call(input_tokens=6_500, output_tokens=300)  # 6,000-token shared prompt + 500 new
CACHED = Call(input_tokens=6_500, output_tokens=300, cached_tokens=6_000)  # warm cache
WRITTEN = Call(input_tokens=6_500, output_tokens=300, cache_write_tokens=6_000)  # cold: a miss


def test_cost_per_call() -> None:
    assert cost(LARGE, REQUEST) == pytest.approx(0.04)
    assert cost(SMALL, REQUEST) == pytest.approx(0.008)


def test_a_cached_large_call_costs_less_than_two_uncached_small_ones() -> None:
    # The cache is per model: traffic moved to the small model starts cold there.
    assert cost(LARGE, CACHED) == pytest.approx(0.013)
    assert cost(LARGE, CACHED) < 2 * cost(SMALL, REQUEST)
    assert cost(SMALL, CACHED) == pytest.approx(0.0026)


def test_a_miss_that_writes_the_cache_costs_more_than_an_uncached_call() -> None:
    assert cost(LARGE, WRITTEN) == pytest.approx(0.0475)
    assert cost(SMALL, WRITTEN) == pytest.approx(0.0095)
    assert cost(LARGE, WRITTEN) > cost(LARGE, REQUEST)


def test_escalations_pay_twice() -> None:
    small, large = cost(SMALL, REQUEST), cost(LARGE, REQUEST)
    assert cascade_cost(small, large, 0.0) == pytest.approx(0.008)
    assert cascade_cost(small, large, 0.3) == pytest.approx(0.02)  # half the large-only cost
    assert break_even_escalation(small, large) == pytest.approx(0.8)
    assert cascade_cost(small, large, 0.8) == pytest.approx(large)


def test_a_cascade_against_a_warm_large_baseline_depends_on_the_escalation_cache() -> None:
    baseline = cost(LARGE, CACHED)  # steady state: the route's traffic keeps the cache warm
    small_warm = cost(SMALL, CACHED)  # the small model sees every request, so it is warm too
    # Both warm: escalations still reach the large model often enough to find the entry.
    assert cascade_cost(small_warm, cost(LARGE, CACHED), 0.3) == pytest.approx(0.0065)
    # Small warm, escalations too rare to keep the large entry: each one writes the cache.
    assert cascade_cost(small_warm, cost(LARGE, WRITTEN), 0.3) == pytest.approx(0.01685)
    assert cascade_cost(small_warm, cost(LARGE, WRITTEN), 0.3) > baseline


def test_a_classifier_is_paid_on_every_request_and_misroutes_move_traffic() -> None:
    small, large = cost(SMALL, REQUEST), cost(LARGE, REQUEST)
    # Half the route is easy; 20% of easy requests go large and 10% of hard ones go small.
    total = classifier_cost(
        0.002, small, large, easy_share=0.5, easy_to_large=0.2, hard_to_small=0.1
    )
    assert total == pytest.approx(0.0276)
    assert classifier_cost(0.002, small, large, easy_share=0.5) == pytest.approx(0.026)
    assert classifier_break_even(0.002, small, large) == pytest.approx(0.0625)
