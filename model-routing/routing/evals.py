"""'Can handle it' is a measured property: a model handles a route when it passes the route's
eval set at the agreed bar. Pick the cheapest model that does."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

Model = Callable[[str], str]


@dataclass(frozen=True)
class Case:
    prompt: str
    check: Callable[[str], bool]  # does this answer pass?


@dataclass(frozen=True)
class Candidate:
    name: str
    model: Model
    cost_per_call: float


def pass_rate(model: Model, cases: Sequence[Case]) -> float:
    return sum(case.check(model(case.prompt)) for case in cases) / len(cases)


def cheapest_passing(
    candidates: Sequence[Candidate], cases: Sequence[Case], bar: float
) -> tuple[Candidate | None, dict[str, float]]:
    """Return the cheapest candidate whose pass rate reaches the bar, and every pass rate."""
    rates = {c.name: pass_rate(c.model, cases) for c in candidates}
    passing = [c for c in candidates if rates[c.name] >= bar]
    return (min(passing, key=lambda c: c.cost_per_call) if passing else None), rates
