"""이미지(썸네일·본문)를 다운로드해서 Vault의 images/ 폴더에 저장하는 모듈."""
from __future__ import annotations

import ipaddress
import os
import socket
import urllib.parse
from io import BytesIO

import requests

try:
    from PIL import Image

    _PIL_AVAILABLE = True
except ImportError:  # Pillow가 없으면 원본 그대로 저장
    _PIL_AVAILABLE = False

IMAGES_DIR = "images"
_VALID_EXT = (".jpg", ".jpeg", ".png", ".gif", ".webp", ".svg")
# webp로 변환할 래스터 포맷 (gif=애니메이션, svg=벡터, webp=이미 변환됨 → 제외)
_CONVERT_TO_WEBP = (".png", ".jpg", ".jpeg")

# Notion API로 올린 파일은 서버가 종류를 모른다는 뜻의 이 값으로 응답하기도 한다.
# 이때는 Content-Type 대신 파일 앞부분(매직 바이트)으로 그림인지 확인한다.
_GENERIC_CONTENT_TYPES = ("binary/octet-stream", "application/octet-stream")

_DOWNLOAD_TIMEOUT = 30
_DOWNLOAD_CHUNK = 64 * 1024  # 64KB 씩 스트리밍


def _env_int(name: str, default: int, minimum: int, maximum: int) -> int:
    """환경변수에서 정수를 읽되, 잘못된 값/범위 밖이면 안전하게 보정한다."""
    try:
        value = int(os.environ.get(name, str(default)))
    except (TypeError, ValueError):
        return default
    return max(minimum, min(maximum, value))


# webp 품질(1~100). 잘못된 값이면 기본 80으로 보정 → import 시 크래시 방지.
WEBP_QUALITY = _env_int("WEBP_QUALITY", 80, 1, 100)

# 다운로드 허용 최대 크기. 초과 시 거부해 메모리 고갈을 막는다.
MAX_IMAGE_BYTES = _env_int("MAX_IMAGE_MB", 25, 1, 1024) * 1024 * 1024


def _assert_safe_url(url: str) -> None:
    """SSRF 방어: http/https 스킴만 허용하고, 사설/루프백/예약 IP를 차단한다.

    Notion이 넘겨주는 external 이미지 URL은 페이지 편집자가 임의로 넣을 수 있으므로
    내부망(예: 클라우드 메타데이터 169.254.169.254, localhost)을 가리키지 못하게 한다.
    """
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise RuntimeError(f"허용되지 않은 URL 스킴입니다: {parsed.scheme or '(없음)'}")

    host = parsed.hostname
    if not host:
        raise RuntimeError("URL에 호스트가 없습니다.")

    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror as e:
        raise RuntimeError(f"호스트 확인 실패 ({host}): {e}") from e

    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_reserved
            or ip.is_multicast
            or ip.is_unspecified
        ):
            raise RuntimeError(f"내부/예약 IP로의 접근이 차단되었습니다: {ip}")


def _media_url(media: dict) -> str:
    """image/file 블록 또는 파일 속성 항목에서 URL을 추출한다."""
    if media.get("type") == "file":
        return media.get("file", {}).get("url", "")
    if media.get("type") == "external":
        return media.get("external", {}).get("url", "")
    return ""


def _ext_from_url(url: str) -> str:
    """URL 경로에서 이미지 확장자를 추출한다(없으면 .jpg)."""
    path = urllib.parse.urlparse(url).path
    _, ext = os.path.splitext(path)
    ext = ext.lower()
    return ext if ext in _VALID_EXT else ".jpg"


def _sniff_image_ext(content: bytes) -> str | None:
    """파일 앞부분(매직 바이트)으로 실제 이미지 형식을 판별해 확장자를 반환한다.

    판별할 수 없으면(이미지가 아니면) None.
    """
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if content.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if content[:6] in (b"GIF87a", b"GIF89a"):
        return ".gif"
    if content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return ".webp"
    head = content[:1024].lstrip().lower()
    if head.startswith(b"<svg") or (head.startswith(b"<?xml") and b"<svg" in head):
        return ".svg"
    return None


def _filename_from_url(url: str) -> str:
    """URL 경로의 마지막 세그먼트(파일명)를 반환한다(서명 쿼리 제외)."""
    return os.path.basename(urllib.parse.urlparse(url).path)


def _download_bounded(url: str) -> tuple[bytes, str]:
    """이미지를 스트리밍으로 내려받되, 크기 상한과 Content-Type을 검증한다.

    - Content-Length 헤더가 상한을 초과하면 즉시 거부한다.
    - 헤더가 없거나 거짓일 수 있으므로 실제 스트림 누적량도 함께 검사한다.
    - Content-Type이 image/* 도, 범용 바이너리(octet-stream)도 아니면 거부한다.
      범용 바이너리는 호출한 쪽에서 매직 바이트로 다시 확인한다.

    반환: (내용 바이트, 소문자 Content-Type — 없으면 빈 문자열)
    """
    try:
        with requests.get(
            url, stream=True, timeout=_DOWNLOAD_TIMEOUT
        ) as response:
            response.raise_for_status()

            content_type = response.headers.get("Content-Type", "").split(";")[0].strip().lower()
            if (
                content_type
                and not content_type.startswith("image/")
                and content_type not in _GENERIC_CONTENT_TYPES
            ):
                raise RuntimeError(
                    f"이미지가 아닌 Content-Type 응답입니다 ({content_type}): {url}"
                )

            declared = response.headers.get("Content-Length")
            if declared and declared.isdigit() and int(declared) > MAX_IMAGE_BYTES:
                raise RuntimeError(
                    f"이미지 크기가 상한({MAX_IMAGE_BYTES} bytes)을 초과합니다: {url}"
                )

            buffer = BytesIO()
            total = 0
            for chunk in response.iter_content(chunk_size=_DOWNLOAD_CHUNK):
                if not chunk:
                    continue
                total += len(chunk)
                if total > MAX_IMAGE_BYTES:
                    raise RuntimeError(
                        f"이미지 크기가 상한({MAX_IMAGE_BYTES} bytes)을 초과합니다: {url}"
                    )
                buffer.write(chunk)
            return buffer.getvalue(), content_type
    except requests.RequestException as e:
        raise RuntimeError(f"이미지 다운로드 실패 ({url}): {e}") from e


def _save_image(url: str, vault_path: str, filename_base: str) -> str:
    """이미지를 내려받아 vault_path/images/ 에 저장하고 Markdown용 상대 경로를 반환한다.

    PNG/JPG는 webp로 변환해 용량을 줄이며, 변환이 불가하거나 실패하면 원본을 저장한다.
    """
    images_dir = os.path.join(vault_path, IMAGES_DIR)
    os.makedirs(images_dir, exist_ok=True)

    _assert_safe_url(url)
    content, content_type = _download_bounded(url)

    # 확장자는 URL 이름이 아니라 실제 내용으로 정한다 (이름은 .webp인데 PNG 같은 불일치 방지)
    sniffed = _sniff_image_ext(content)
    if sniffed is None and content_type in _GENERIC_CONTENT_TYPES:
        raise RuntimeError(
            f"이미지가 아닌 파일입니다 (Content-Type {content_type}, 형식 판별 불가): {url}"
        )
    ext = sniffed or _ext_from_url(url)

    # PNG/JPG → webp 변환
    if _PIL_AVAILABLE and ext in _CONVERT_TO_WEBP:
        webp_rel = _convert_to_webp(content, images_dir, filename_base)
        if webp_rel:
            return webp_rel

    # 변환 대상이 아니거나 변환 실패 → 원본 저장
    filename = f"{filename_base}{ext}"
    with open(os.path.join(images_dir, filename), "wb") as f:
        f.write(content)
    return f"{IMAGES_DIR}/{filename}"


def _convert_to_webp(content: bytes, images_dir: str, filename_base: str) -> str | None:
    """이미지 바이트를 webp로 변환해 저장하고 상대 경로를 반환한다.

    webp 결과가 원본보다 크면(작은 단순 이미지 등) 이득이 없으므로 None을 반환해
    원본을 저장하게 한다. 변환 자체가 실패해도 None을 반환한다.
    """
    try:
        img = Image.open(BytesIO(content))
        # 팔레트/부분 모드는 알파를 보존하도록 RGBA로 변환
        if img.mode in ("P", "LA"):
            img = img.convert("RGBA")
        buffer = BytesIO()
        img.save(buffer, "WEBP", quality=WEBP_QUALITY, method=6)
        webp_bytes = buffer.getvalue()

        if len(webp_bytes) >= len(content):
            return None  # 용량 이득이 없으면 원본 유지

        filename = f"{filename_base}.webp"
        with open(os.path.join(images_dir, filename), "wb") as f:
            f.write(webp_bytes)
        return f"{IMAGES_DIR}/{filename}"
    except Exception:
        return None


def extract_thumbnail_url(page: dict, thumbnail_property: str) -> str | None:
    """Notion 페이지의 파일 속성(또는 페이지 커버)에서 썸네일 URL을 추출한다."""
    props = page.get("properties", {})
    prop = props.get(thumbnail_property)
    if prop and prop.get("type") == "files":
        files = prop.get("files", [])
        if files:
            url = _media_url(files[0])
            if url:
                return url

    cover = page.get("cover")
    if cover:
        url = _media_url(cover)
        if url:
            return url

    return None


def download_thumbnail(url: str, vault_path: str, base_filename: str) -> str:
    """썸네일 이미지를 다운로드한다. 실패 시 RuntimeError."""
    return _save_image(url, vault_path, base_filename)


def download_content_images(
    blocks: list[dict],
    vault_path: str,
    base_filename: str,
    thumbnail_url: str | None = None,
) -> dict[str, str | None]:
    """본문 image 블록들을 다운로드하고 {block_id: 상대경로} 매핑을 반환한다.

    - 썸네일과 파일명이 같은 이미지는 중복으로 보고 값에 None을 넣어 본문에서 제거되게 한다.
    - 다운로드에 실패한 경우 원본 URL을 그대로 넣어 콘텐츠 유실을 막는다.
    """
    thumb_name = _filename_from_url(thumbnail_url) if thumbnail_url else None
    result: dict[str, str | None] = {}
    index = [0]  # 클로저에서 증가시키기 위해 리스트로 감쌈

    def walk(block_list: list[dict]) -> None:
        for block in block_list:
            if block.get("type") == "image":
                url = _media_url(block.get("image", {}))
                block_id = block.get("id", "")
                if url and block_id:
                    if thumb_name and _filename_from_url(url) == thumb_name:
                        result[block_id] = None  # 썸네일과 동일 → 본문에서 제거
                    else:
                        index[0] += 1
                        try:
                            result[block_id] = _save_image(
                                url, vault_path, f"{base_filename}-{index[0]}"
                            )
                        except RuntimeError:
                            result[block_id] = url  # 실패 시 원본 URL 유지
            if block.get("children"):
                walk(block["children"])

    walk(blocks)
    return result
