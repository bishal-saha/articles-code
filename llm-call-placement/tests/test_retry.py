from placement.retry import ProviderError, is_retryable, retry_delay_s


def test_only_provider_hiccups_are_retried() -> None:
    for status in (0, 429, 500, 503, 529):
        assert is_retryable(ProviderError(status))
    for status in (400, 401, 403, 404):
        assert not is_retryable(ProviderError(status))
    assert not is_retryable(ValueError("bug in our code"))


def test_retry_after_wins_and_everything_is_capped() -> None:
    assert retry_delay_s(1, ProviderError(429, retry_after_s=7)) == 7
    assert retry_delay_s(1, ProviderError(429, retry_after_s=3600)) == 300
    assert [retry_delay_s(n) for n in (1, 2, 3, 4, 10)] == [15, 30, 60, 120, 300]
