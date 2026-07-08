"""notion_fetcher의 재시도 로직 테스트."""
from __future__ import annotations

import pytest

import src.notion_fetcher as nf


class _FakeAPIError(Exception):
    """notion_client APIResponseError 흉내 (status 속성 보유)."""

    def __init__(self, status, headers=None):
        super().__init__(f"status {status}")
        self.status = status
        self.headers = headers or {}


# ---------- _is_retryable ----------

@pytest.mark.parametrize("status", [429, 500, 502, 503, 504])
def test_retryable_statuses(status):
    assert nf._is_retryable(_FakeAPIError(status)) is True


@pytest.mark.parametrize("status", [400, 401, 403, 404])
def test_non_retryable_statuses(status):
    assert nf._is_retryable(_FakeAPIError(status)) is False


def test_plain_exception_not_retryable():
    assert nf._is_retryable(ValueError("nope")) is False


# ---------- _retry_delay ----------

def test_delay_uses_exponential_backoff():
    exc = _FakeAPIError(429)
    assert nf._retry_delay(exc, attempt=0, base_delay=1.0) == 1.0
    assert nf._retry_delay(exc, attempt=1, base_delay=1.0) == 2.0
    assert nf._retry_delay(exc, attempt=2, base_delay=1.0) == 4.0


def test_delay_respects_retry_after_header():
    exc = _FakeAPIError(429, headers={"Retry-After": "7"})
    assert nf._retry_delay(exc, attempt=3, base_delay=1.0) == 7.0


def test_delay_is_capped():
    exc = _FakeAPIError(429)
    assert nf._retry_delay(exc, attempt=20, base_delay=1.0) <= nf._MAX_RETRY_DELAY


# ---------- _call_with_retry ----------

def test_returns_immediately_on_success():
    calls = {"n": 0}

    def fn():
        calls["n"] += 1
        return "ok"

    result = nf._call_with_retry(fn, sleep=lambda s: None)
    assert result == "ok"
    assert calls["n"] == 1


def test_retries_then_succeeds():
    calls = {"n": 0}
    slept = []

    def fn():
        calls["n"] += 1
        if calls["n"] < 3:
            raise _FakeAPIError(429)
        return "recovered"

    result = nf._call_with_retry(fn, base_delay=0.01, sleep=slept.append)
    assert result == "recovered"
    assert calls["n"] == 3
    assert len(slept) == 2  # 두 번 재시도 → 두 번 대기


def test_raises_after_max_retries():
    def fn():
        raise _FakeAPIError(503)

    with pytest.raises(_FakeAPIError):
        nf._call_with_retry(fn, max_retries=2, base_delay=0.01, sleep=lambda s: None)


def test_non_retryable_raises_immediately():
    calls = {"n": 0}

    def fn():
        calls["n"] += 1
        raise _FakeAPIError(400)

    with pytest.raises(_FakeAPIError):
        nf._call_with_retry(fn, sleep=lambda s: None)
    assert calls["n"] == 1  # 재시도 없음
