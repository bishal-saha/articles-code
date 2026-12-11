"""Cost per request, counting what simple routing maths leaves out: escalations pay twice,
and prompt caches are per model, so moving traffic off a model also moves its cache hits."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Price:
    """US dollars per million tokens. Take them from the provider's pricing page on the day."""

    input: float
    output: float
    cache_read: float  # cached input tokens, charged instead of `input`


@dataclass(frozen=True)
class Call:
    input_tokens: int
    output_tokens: int
    cached_tokens: int = 0  # part of input_tokens read from the cache


def cost(price: Price, call: Call) -> float:
    fresh = call.input_tokens - call.cached_tokens
    return (
        fresh * price.input
        + call.cached_tokens * price.cache_read
        + call.output_tokens * price.output
    ) / 1_000_000


def cascade_cost(small: float, large: float, escalation_rate: float) -> float:
    """Expected cost of trying the small model first: every request pays for the small call,
    and the escalated share pays for the large call on top."""
    return small + escalation_rate * large


def break_even_escalation(small: float, large: float) -> float:
    """The escalation rate above which the cascade costs more than always using the large model."""
    return 1 - small / large
