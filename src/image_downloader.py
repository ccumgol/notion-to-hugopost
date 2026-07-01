"""이미지(썸네일·본문)를 다운로드해서 Vault의 images/ 폴더에 저장하는 모듈."""
from __future__ import annotations

import os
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
WEBP_QUALITY = int(os.environ.get("WEBP_QUALITY", "80"))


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


def _filename_from_url(url: str) -> str:
    """URL 경로의 마지막 세그먼트(파일명)를 반환한다(서명 쿼리 제외)."""
    return os.path.basename(urllib.parse.urlparse(url).path)


def _save_image(url: str, vault_path: str, filename_base: str) -> str:
    """이미지를 내려받아 vault_path/images/ 에 저장하고 Markdown용 상대 경로를 반환한다.

    PNG/JPG는 webp로 변환해 용량을 줄이며, 변환이 불가하거나 실패하면 원본을 저장한다.
    """
    images_dir = os.path.join(vault_path, IMAGES_DIR)
    os.makedirs(images_dir, exist_ok=True)

    try:
        response = requests.get(url, timeout=30)
        response.raise_for_status()
        content = response.content
    except requests.RequestException as e:
        raise RuntimeError(f"이미지 다운로드 실패 ({url}): {e}") from e

    ext = _ext_from_url(url)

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
