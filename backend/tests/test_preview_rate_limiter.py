"""Per-session sharing-preview rate limit: bounded, with Retry-After, apply untouched."""

import pytest

from app.auth.errors import ConsoleAuthError
from app.auth.limiter import PreviewRateLimiter


def test_preview_limiter_allows_the_budget_then_refuses_with_retry_after() -> None:
    clock = [1000.0]
    limiter = PreviewRateLimiter(clock=lambda: clock[0])
    for _ in range(PreviewRateLimiter.MAX_PREVIEWS):
        limiter.reserve("session-digest")
    with pytest.raises(ConsoleAuthError) as caught:
        limiter.reserve("session-digest")
    assert caught.value.status == 429
    assert caught.value.code == "PREVIEW_RATE_LIMITED"
    assert caught.value.retry_after == PreviewRateLimiter.WINDOW_SECONDS
    # Another session has its own budget.
    limiter.reserve("other-session-digest")


def test_preview_limiter_window_expiry_restores_the_budget() -> None:
    clock = [1000.0]
    limiter = PreviewRateLimiter(clock=lambda: clock[0])
    for _ in range(PreviewRateLimiter.MAX_PREVIEWS):
        limiter.reserve("session-digest")
    clock[0] += PreviewRateLimiter.WINDOW_SECONDS
    limiter.reserve("session-digest")
