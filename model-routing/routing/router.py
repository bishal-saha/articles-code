"""Rules first, then a cascade: try the small model, validate its answer, escalate if it fails."""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field

Model = Callable[[str], str]


@dataclass
class Request:
    task: str  # e.g. "classify", "extract", "draft"
    text: str


@dataclass
class Router:
    small: Model
    large: Model
    validate: Callable[[Request, str], bool]
    # Rules decided by the eval: routes the small model passes go small; others go large.
    small_tasks: frozenset[str] = frozenset({"classify", "extract"})
    max_small_chars: int = 8000
    stats: Counter = field(default_factory=Counter)

    def __call__(self, request: Request) -> str:
        if request.task not in self.small_tasks or len(request.text) > self.max_small_chars:
            self.stats["large_by_rule"] += 1
            return self.large(request.text)
        answer = self.small(request.text)
        if self.validate(request, answer):
            self.stats["small"] += 1
            return answer
        self.stats["escalated"] += 1  # paid for the small call too
        return self.large(request.text)

    @property
    def escalation_rate(self) -> float:
        tried_small = self.stats["small"] + self.stats["escalated"]
        return self.stats["escalated"] / tried_small if tried_small else 0.0
