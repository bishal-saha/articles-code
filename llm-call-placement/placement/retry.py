"""Which model errors are worth retrying, and how long to wait before the next attempt."""

from __future__ import annotations

from dataclasses import dataclass

ATTEMPTS = 3  # the first try plus two retries
BASE_DELAY_S = 15.0
MAX_DELAY_S = 300.0
RETRYABLE_STATUS = {408, 409, 429, 500, 502, 503, 504, 529}  # 529 = overloaded


@dataclass
class ProviderError(Exception):
    """An error from the model provider: an HTTP status (0 = network) and its Retry-After."""

    status: int
    retry_after_s: float | None = None

    def __str__(self) -> str:
        return f"provider error {self.status or 'network'}"


def is_retryable(error: BaseException) -> bool:
    """Retry rate limits, overloads, timeouts, network errors and 5xx. Never a 400 or a 401:
    the same request will fail the same way, and every retry of a paid call costs money."""
    return isinstance(error, ProviderError) and (
        error.status == 0 or error.status in RETRYABLE_STATUS
    )


def retry_delay_s(attempts_made: int, error: BaseException | None = None) -> float:
    """The provider's Retry-After when it sent one, else 15 s, 30 s, 60 s... capped at 5 min."""
    if isinstance(error, ProviderError) and error.retry_after_s is not None:
        return min(error.retry_after_s, MAX_DELAY_S)
    return min(BASE_DELAY_S * 2 ** max(attempts_made - 1, 0), MAX_DELAY_S)
