"""Cost per request, counting what simple routing maths leaves out: escalations pay twice,
a classifier is paid on every request, and prompt caches are per model, so moving traffic off a
model also moves its cache hits (and a miss that writes the cache costs more than plain input)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Price:
    """US dollars per million tokens. Take them from the provider's pricing page on the day."""

    input: float
    output: float
    cache_read: float  # cached input tokens, charged instead of `input`
    cache_write: float  # input tokens written to the cache on a miss, charged instead of `input`


@dataclass(frozen=True)
class Call:
    input_tokens: int
    output_tokens: int
    cached_tokens: int = 0  # part of input_tokens read from the cache
    cache_write_tokens: int = 0  # part of input_tokens written to the cache (a miss)


def cost(price: Price, call: Call) -> float:
    fresh = call.input_tokens - call.cached_tokens - call.cache_write_tokens
    return (
        fresh * price.input
        + call.cached_tokens * price.cache_read
        + call.cache_write_tokens * price.cache_write
        + call.output_tokens * price.output
    ) / 1_000_000


def cascade_cost(small: float, large: float, escalation_rate: float) -> float:
    """Expected cost of trying the small model first: every request pays for the small call,
    and the escalated share pays for the large call on top."""
    return small + escalation_rate * large


def break_even_escalation(small: float, large: float) -> float:
    """The escalation rate above which the cascade costs more than always using the large model."""
    return 1 - small / large


def classifier_cost(
    classifier: float,
    small: float,
    large: float,
    easy_share: float,
    easy_to_large: float = 0.0,
    hard_to_small: float = 0.0,
) -> float:
    """Expected cost when a classifier picks the model: every request pays for the classifier,
    then one call. Misroutes move traffic: easy requests sent large cost more; hard requests sent
    small cost less but lose quality, so check the route's pass rate on the eval separately."""
    sent_small = easy_share * (1 - easy_to_large) + (1 - easy_share) * hard_to_small
    return classifier + sent_small * small + (1 - sent_small) * large


def classifier_break_even(classifier: float, small: float, large: float) -> float:
    """The share of requests that must go small for a classifier to beat always using large."""
    return classifier / (large - small)
