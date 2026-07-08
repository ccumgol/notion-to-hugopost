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


# ---------- extract_page_metadata ----------

def test_extract_metadata_core_fields():
    page = {
        "id": "pid",
        "url": "https://n/pid",
        "created_time": "2024-01-02T03:04:05.000Z",
        "last_edited_time": "2024-02-03T04:05:06.000Z",
        "properties": {
            "Name": {"type": "title", "title": [{"plain_text": "Hello"}]},
            "tags": {"type": "multi_select", "multi_select": [{"name": "a"}, {"name": "b"}]},
            "Categories": {"type": "multi_select", "multi_select": [{"name": "c"}]},
            "Summary": {"type": "rich_text", "rich_text": [{"plain_text": "sum"}]},
            "Views": {"type": "number", "number": 5},
            "Pinned": {"type": "checkbox", "checkbox": True},
            "Kind": {"type": "select", "select": {"name": "post"}},
            "Obsidian_status": {"type": "select", "select": {"name": "Ready"}},
        },
    }
    md = nf.extract_page_metadata(page)
    assert md["title"] == "Hello"
    assert md["notion_id"] == "pid"
    assert md["created_time"] == "2024-01-02"
    assert md["last_edited_time"] == "2024-02-03"
    assert md["date"] == "2024-01-02T03:04:05.000Z"
    assert md["tags"] == ["a", "b"]
    assert md["Categories"] == ["c"]
    assert md["summary"] == "sum"
    assert md["Views"] == 5
    assert md["Pinned"] is True
    assert md["Kind"] == "post"
    # 관리용 상태 속성은 frontmatter에서 제외
    assert "Obsidian_status" not in md


def test_extract_metadata_created_by_and_time_props():
    page = {
        "id": "p", "url": "", "created_time": "", "last_edited_time": "",
        "properties": {
            "Name": {"type": "title", "title": [{"plain_text": "T"}]},
            "생성일시": {"type": "created_time", "created_time": "2025-05-05T00:00:00.000Z"},
            "생성자": {"type": "created_by", "created_by": {"name": "Kim"}},
        },
    }
    md = nf.extract_page_metadata(page)
    assert md["date"] == "2025-05-05T00:00:00.000Z"
    assert md["author"] == "Kim"


# ---------- extract_subpath ----------

def test_subpath_rich_text():
    page = {"properties": {"Path": {"type": "rich_text", "rich_text": [{"plain_text": "blog"}]}}}
    assert nf.extract_subpath(page, "Path") == "blog"


def test_subpath_multi_select_joined():
    page = {"properties": {"Path": {"type": "multi_select",
            "multi_select": [{"name": "class"}, {"name": "basic"}]}}}
    assert nf.extract_subpath(page, "Path") == "class/basic"


def test_subpath_select():
    page = {"properties": {"Path": {"type": "select", "select": {"name": "blog"}}}}
    assert nf.extract_subpath(page, "Path") == "blog"


def test_subpath_case_insensitive_lookup():
    page = {"properties": {"path": {"type": "rich_text", "rich_text": [{"plain_text": "x"}]}}}
    assert nf.extract_subpath(page, "Path") == "x"


def test_subpath_missing_returns_empty():
    assert nf.extract_subpath({"properties": {}}, "Path") == ""


# ---------- get_ready_pages / get_page_blocks (fake client) ----------

class _FakeDatabases:
    def __init__(self, pages):
        self._pages = pages

    def query(self, **kwargs):
        return {"results": self._pages, "has_more": False}


class _FakeBlocksChildren:
    def __init__(self, mapping):
        self._mapping = mapping

    def list(self, **kwargs):
        return {"results": self._mapping.get(kwargs["block_id"], []), "has_more": False}


class _FakeClient:
    def __init__(self, pages=None, block_map=None):
        self.databases = _FakeDatabases(pages or [])
        self.blocks = type("B", (), {"children": _FakeBlocksChildren(block_map or {})})()


def test_get_ready_pages_collects_results():
    client = _FakeClient(pages=[{"id": "1"}, {"id": "2"}])
    pages = nf.get_ready_pages(client, "db", "Obsidian_status")
    assert [p["id"] for p in pages] == ["1", "2"]


def test_get_page_blocks_recurses_children():
    block_map = {
        "root": [{"id": "b1", "type": "paragraph", "has_children": True}],
        "b1": [{"id": "b2", "type": "paragraph", "has_children": False}],
    }
    client = _FakeClient(block_map=block_map)
    blocks = nf.get_page_blocks(client, "root")
    assert blocks[0]["id"] == "b1"
    assert blocks[0]["children"][0]["id"] == "b2"
