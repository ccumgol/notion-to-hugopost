"""image_downloader 하드닝 테스트 — SSRF/크기/타입 방어."""
from __future__ import annotations

import pytest
import requests

import src.image_downloader as dl


# ---------- URL 안전성 (SSRF 방어) ----------

def test_rejects_non_http_scheme():
    with pytest.raises(RuntimeError):
        dl._assert_safe_url("file:///etc/passwd")
    with pytest.raises(RuntimeError):
        dl._assert_safe_url("ftp://example.com/x.png")


def test_rejects_loopback():
    with pytest.raises(RuntimeError):
        dl._assert_safe_url("http://127.0.0.1/x.png")


def test_rejects_cloud_metadata_ip():
    # 링크로컬(클라우드 메타데이터 엔드포인트)
    with pytest.raises(RuntimeError):
        dl._assert_safe_url("http://169.254.169.254/latest/meta-data")


def test_allows_public_host(monkeypatch):
    # 공인 IP로 resolve된다고 가정
    monkeypatch.setattr(
        dl.socket, "getaddrinfo",
        lambda *a, **k: [(0, 0, 0, "", ("93.184.216.34", 0))],
    )
    dl._assert_safe_url("https://example.com/pic.png")  # 예외 없음


# ---------- 다운로드 크기/타입 제한 ----------

class _FakeResp:
    def __init__(self, chunks, headers=None, status=200):
        self._chunks = chunks
        self.headers = headers or {}
        self.status_code = status

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"status {self.status_code}")

    def iter_content(self, chunk_size=8192):
        yield from self._chunks

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


@pytest.fixture
def _allow_all_urls(monkeypatch):
    # SSRF 검증은 위에서 따로 테스트하므로, 다운로드 테스트에서만 통과시킨다
    monkeypatch.setattr(dl, "_assert_safe_url", lambda url: None)


def test_download_rejects_oversize_by_stream(_allow_all_urls, monkeypatch, tmp_path):
    # Content-Length 없이 스트림으로 상한을 넘기면 거부
    big_chunk = b"x" * (dl.MAX_IMAGE_BYTES + 1)
    monkeypatch.setattr(
        dl.requests, "get",
        lambda *a, **k: _FakeResp([big_chunk], headers={"Content-Type": "image/png"}),
    )
    with pytest.raises(RuntimeError, match="크기|large|초과"):
        dl._save_image("https://x/big.png", str(tmp_path), "big")


def test_download_rejects_oversize_by_content_length(_allow_all_urls, monkeypatch, tmp_path):
    monkeypatch.setattr(
        dl.requests, "get",
        lambda *a, **k: _FakeResp(
            [b"tiny"],
            headers={"Content-Type": "image/png",
                     "Content-Length": str(dl.MAX_IMAGE_BYTES + 1)},
        ),
    )
    with pytest.raises(RuntimeError):
        dl._save_image("https://x/big.png", str(tmp_path), "big")


def test_download_rejects_non_image_content_type(_allow_all_urls, monkeypatch, tmp_path):
    monkeypatch.setattr(
        dl.requests, "get",
        lambda *a, **k: _FakeResp([b"<html>"], headers={"Content-Type": "text/html"}),
    )
    with pytest.raises(RuntimeError, match="이미지|image|type"):
        dl._save_image("https://x/evil.png", str(tmp_path), "evil")


def test_download_saves_small_image(_allow_all_urls, monkeypatch, tmp_path):
    # PIL 변환은 건너뛰도록 SVG(변환 대상 아님)로 저장 경로 확인
    monkeypatch.setattr(
        dl.requests, "get",
        lambda *a, **k: _FakeResp([b"<svg></svg>"], headers={"Content-Type": "image/svg+xml"}),
    )
    rel = dl._save_image("https://x/logo.svg", str(tmp_path), "logo")
    assert rel == "images/logo.svg"
    assert (tmp_path / "images" / "logo.svg").read_bytes() == b"<svg></svg>"


# ---------- WEBP_QUALITY 파싱 방어 ----------

def test_webp_quality_is_clamped():
    assert 1 <= dl.WEBP_QUALITY <= 100
