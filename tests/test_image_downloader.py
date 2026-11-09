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


# ---------- URL 유틸 ----------

def test_ext_from_url():
    assert dl._ext_from_url("https://x/a.PNG?sig=1") == ".png"
    assert dl._ext_from_url("https://x/a") == ".jpg"  # 확장자 없으면 기본값
    assert dl._ext_from_url("https://x/a.bmp") == ".jpg"  # 미허용 확장자 → 기본값


def test_filename_from_url_ignores_query():
    assert dl._filename_from_url("https://x/path/pic.png?token=abc") == "pic.png"


def test_media_url_file_and_external():
    assert dl._media_url({"type": "file", "file": {"url": "u1"}}) == "u1"
    assert dl._media_url({"type": "external", "external": {"url": "u2"}}) == "u2"
    assert dl._media_url({"type": "other"}) == ""


# ---------- extract_thumbnail_url ----------

def test_thumbnail_from_files_property():
    page = {"properties": {"Thumbnail": {"type": "files",
            "files": [{"type": "file", "file": {"url": "thumb.png"}}]}}}
    assert dl.extract_thumbnail_url(page, "Thumbnail") == "thumb.png"


def test_thumbnail_falls_back_to_cover():
    page = {"properties": {}, "cover": {"type": "external", "external": {"url": "cover.png"}}}
    assert dl.extract_thumbnail_url(page, "Thumbnail") == "cover.png"


def test_thumbnail_none_when_absent():
    assert dl.extract_thumbnail_url({"properties": {}}, "Thumbnail") is None


# ---------- download_content_images (저장은 목킹) ----------

def test_download_content_images_maps_and_dedups(monkeypatch, tmp_path):
    saved = []

    def fake_save(url, vault, base):
        saved.append((url, base))
        return f"images/{base}.webp"

    monkeypatch.setattr(dl, "_save_image", fake_save)

    blocks = [
        {"type": "image", "id": "keep",
         "image": {"type": "file", "file": {"url": "https://x/body.png"}}},
        {"type": "image", "id": "dup",
         "image": {"type": "file", "file": {"url": "https://x/thumb.png"}}},
    ]
    result = dl.download_content_images(
        blocks, str(tmp_path), "post", thumbnail_url="https://cdn/thumb.png"
    )
    # 썸네일과 같은 파일명(thumb.png)은 None으로 제거 표시
    assert result["dup"] is None
    # 본문 이미지는 저장되어 상대경로 매핑
    assert result["keep"] == "images/post-1.webp"


def test_download_content_images_keeps_url_on_failure(monkeypatch, tmp_path):
    def fail_save(url, vault, base):
        raise RuntimeError("boom")

    monkeypatch.setattr(dl, "_save_image", fail_save)
    blocks = [{"type": "image", "id": "i",
               "image": {"type": "file", "file": {"url": "https://x/a.png"}}}]
    result = dl.download_content_images(blocks, str(tmp_path), "post")
    # 실패 시 원본 URL 유지(콘텐츠 유실 방지)
    assert result["i"] == "https://x/a.png"


# ---------- 파일 종류 표시가 octet-stream인 그림 (Notion API로 올린 파일) ----------

_PNG_1PX = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00"
    b"\x1f\x15\xc4\x89\x00\x00\x00\rIDATx\x9cc\xf8\xcf\xc0\xf0\x1f\x00\x05\x00\x01\xff\x89\x99"
    b"=\x1d\x00\x00\x00\x00IEND\xaeB`\x82"
)


def test_sniff_image_ext():
    assert dl._sniff_image_ext(_PNG_1PX) == ".png"
    assert dl._sniff_image_ext(b"\xff\xd8\xff\xe0rest") == ".jpg"
    assert dl._sniff_image_ext(b"GIF89a....") == ".gif"
    assert dl._sniff_image_ext(b"RIFF\x00\x00\x00\x00WEBPVP8 ") == ".webp"
    assert dl._sniff_image_ext(b'<?xml version="1.0"?><svg xmlns="x"></svg>') == ".svg"
    assert dl._sniff_image_ext(b"<html><body>hi</body></html>") is None


@pytest.mark.parametrize("ctype", ["binary/octet-stream", "application/octet-stream"])
def test_octet_stream_png_is_accepted(_allow_all_urls, monkeypatch, tmp_path, ctype):
    monkeypatch.setattr(
        dl.requests, "get",
        lambda *a, **k: _FakeResp([_PNG_1PX], headers={"Content-Type": ctype}),
    )
    rel = dl._save_image("https://x/04.png", str(tmp_path), "thumb")
    saved = tmp_path / rel
    assert saved.exists()
    # 확장자와 실제 내용이 일치해야 한다 (Hugo 빌드 오류 방지)
    assert dl._sniff_image_ext(saved.read_bytes()) == saved.suffix


def test_octet_stream_non_image_is_rejected(_allow_all_urls, monkeypatch, tmp_path):
    monkeypatch.setattr(
        dl.requests, "get",
        lambda *a, **k: _FakeResp([b"<html>evil</html>"],
                                  headers={"Content-Type": "application/octet-stream"}),
    )
    with pytest.raises(RuntimeError, match="이미지"):
        dl._save_image("https://x/evil.png", str(tmp_path), "evil")
    assert not (tmp_path / "images").exists() or not any((tmp_path / "images").iterdir())


def test_extension_follows_content_not_url(_allow_all_urls, monkeypatch, tmp_path):
    # URL은 .webp인데 실제 내용은 PNG → .webp 이름에 PNG가 들어가면 안 된다
    monkeypatch.setattr(dl, "_PIL_AVAILABLE", False)  # 변환 없이 원본 저장 경로 확인
    monkeypatch.setattr(
        dl.requests, "get",
        lambda *a, **k: _FakeResp([_PNG_1PX], headers={"Content-Type": "image/png"}),
    )
    rel = dl._save_image("https://x/pic.webp", str(tmp_path), "pic")
    assert rel == "images/pic.png"
