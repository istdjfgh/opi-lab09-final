"""Unit тести RateLimiter: фіксоване вікно, окремі ліміти для різних адрес, Retry-After."""
import pytest

import rate_limit
from rate_limit import RateLimiter

pytestmark = pytest.mark.unit


class FakeClock:
    """Керований годинник: тест сам «перемотує» час, без sleep()."""

    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def test_allows_up_to_limit_then_blocks():
    # Arrange
    limiter = RateLimiter(3, window=60, clock=FakeClock())
    # Act
    results = [limiter.hit('1.1.1.1')[0] for _ in range(4)]
    # Assert
    assert results == [True, True, True, False]


def test_retry_after_counts_down_to_window_end():
    # Arrange
    clock = FakeClock()
    limiter = RateLimiter(1, window=60, clock=clock)
    limiter.hit('ip')
    clock.now += 20.5
    # Act
    allowed, retry_after = limiter.hit('ip')
    # Assert
    assert (allowed, retry_after) == (False, 40)


def test_new_window_resets_counter():
    clock = FakeClock()
    limiter = RateLimiter(1, window=60, clock=clock)
    limiter.hit('ip')
    clock.now += 60
    assert limiter.hit('ip') == (True, 0)


def test_addresses_are_counted_separately():
    limiter = RateLimiter(1, window=60, clock=FakeClock())
    assert limiter.hit('a')[0] is True
    assert limiter.hit('b')[0] is True
    assert limiter.hit('a')[0] is False


def test_expired_keys_are_forgotten_when_too_many(monkeypatch):
    # Arrange: поріг очищення 2 ключі
    monkeypatch.setattr(rate_limit, 'MAX_TRACKED_KEYS', 2)
    clock = FakeClock()
    limiter = RateLimiter(5, window=60, clock=clock)
    limiter.hit('old-1')
    limiter.hit('old-2')
    clock.now += 61
    # Act: третій ключ перевищує поріг — прострочені записи видаляються
    limiter.hit('new')
    # Assert
    assert set(limiter._hits) == {'new'}
