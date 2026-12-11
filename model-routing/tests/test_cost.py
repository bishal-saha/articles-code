import pytest
from routing.cost import Call, Price, break_even_escalation, cascade_cost, cost

# Example prices only (USD per million tokens), a 5x gap like many small/large pairs.
# Use the provider's current pricing page for real numbers.
SMALL = Price(input=1.0, output=5.0, cache_read=0.1)
LARGE = Price(input=5.0, output=25.0, cache_read=0.5)
REQUEST = Call(input_tokens=6_500, output_tokens=300)  # 6,000-token shared prompt + 500 new
CACHED = Call(input_tokens=6_500, output_tokens=300, cached_tokens=6_000)


def test_cost_per_call() -> None:
    assert cost(LARGE, REQUEST) == pytest.approx(0.04)
    assert cost(SMALL, REQUEST) == pytest.approx(0.008)


def test_a_cached_large_call_costs_less_than_two_uncached_small_ones() -> None:
    # The cache is per model: traffic moved to the small model starts cold there.
    assert cost(LARGE, CACHED) == pytest.approx(0.013)
    assert cost(LARGE, CACHED) < 2 * cost(SMALL, REQUEST)
    assert cost(SMALL, CACHED) == pytest.approx(0.0026)


def test_escalations_pay_twice() -> None:
    small, large = cost(SMALL, REQUEST), cost(LARGE, REQUEST)
    assert cascade_cost(small, large, 0.0) == pytest.approx(0.008)
    assert cascade_cost(small, large, 0.3) == pytest.approx(0.02)  # half the large-only cost
    assert break_even_escalation(small, large) == pytest.approx(0.8)
    assert cascade_cost(small, large, 0.8) == pytest.approx(large)
