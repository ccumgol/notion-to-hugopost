"""Obsidian Vault에 Markdown 파일을 저장하는 모듈."""
from __future__ import annotations

import os
import re

# frontmatter 상단에 고정 순서로 출력되는 키 (일반 속성 루프에서 제외)
_RESERVED_KEYS = (
    "title",
    "date",
    "author",
    "summary",
    "created_time",
    "last_edited_time",
    "tags",
    "notion_url",
    "notion_id",
    "image",
)

# Hugo가 예약한 front matter 키 — 값으로 출력하면 빌드가 실패하므로 절대 내보내지 않는다.
# (Hugo v0.144.0+ 부터 'path'는 페이지 논리 경로 예약어)
_HUGO_RESERVED_KEYS = {"path"}


def sanitize_filename(title: str) -> str:
    """파일 시스템에서 사용 불가능한 문자를 제거한다."""
    sanitized = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", title)
    sanitized = sanitized.strip(". ")
    return sanitized if sanitized else "Untitled"


def sanitize_subpath(raw: str) -> str:
    """경로 속성값을 안전한 상대 하위경로로 변환한다.

    '/' 와 '\\' 를 구분자로 보고 각 세그먼트를 정리하며,
    빈 세그먼트·'.'·'..' 는 제거해 vault 밖으로 탈출하지 못하게 한다.
    """
    if not raw:
        return ""
    raw = raw.replace("\\", "/")
    parts = []
    for seg in raw.split("/"):
        seg = seg.strip()
        if not seg or seg in (".", ".."):
            continue
        parts.append(sanitize_filename(seg))
    return os.path.join(*parts) if parts else ""


# double-quoted YAML 스칼라에서 이스케이프가 필요한 문자
_YAML_ESCAPES = {
    "\\": "\\\\",
    '"': '\\"',
    "\n": "\\n",
    "\r": "\\r",
    "\t": "\\t",
}


def _yaml_str(value: str) -> str:
    """YAML 문자열 값을 안전하게 큰따옴표로 감싼다.

    역슬래시/따옴표뿐 아니라 개행·탭·기타 제어문자까지 이스케이프해
    frontmatter 블록이 깨지는 것을 방지한다.
    """
    out = []
    for ch in str(value):
        if ch in _YAML_ESCAPES:
            out.append(_YAML_ESCAPES[ch])
        elif ord(ch) < 0x20:  # 그 외 제어문자 → \xHH
            out.append(f"\\x{ord(ch):02x}")
        else:
            out.append(ch)
    return '"' + "".join(out) + '"'


def build_frontmatter(metadata: dict) -> str:
    """Hugo 호환 YAML frontmatter 문자열을 생성한다."""
    lines = ["---"]

    lines.append(f"title: {_yaml_str(metadata.get('title', 'Untitled'))}")

    # Hugo 발행일: Notion '생성일시' (전체 타임스탬프)
    if metadata.get("date"):
        lines.append(f"date: {_yaml_str(metadata['date'])}")

    # Hugo 작성자: Notion '생성자'
    if metadata.get("author"):
        lines.append(f"author: {_yaml_str(metadata['author'])}")

    if metadata.get("last_edited_time"):
        lines.append(f"lastmod: {_yaml_str(metadata['last_edited_time'])}")

    # Hugo 글목록 요약: Notion 'Summary' 속성.
    # summary는 Hugo 내장 .Summary가, description은 대부분의 테마 카드가 사용한다.
    if metadata.get("summary"):
        summary_yaml = _yaml_str(metadata["summary"])
        lines.append(f"summary: {summary_yaml}")
        lines.append(f"description: {summary_yaml}")

    tags = metadata.get("tags", [])
    if tags:
        tag_str = ", ".join(_yaml_str(t) for t in tags)
        lines.append(f"tags: [{tag_str}]")

    if metadata.get("image"):
        lines.append(f"image: {_yaml_str(metadata['image'])}")

    # 게시글 댓글 기능 비활성화
    lines.append("comments: false")

    if metadata.get("notion_url"):
        lines.append(f"notion_url: {_yaml_str(metadata['notion_url'])}")

    if metadata.get("notion_id"):
        lines.append(f"notion_id: {_yaml_str(metadata['notion_id'])}")

    for key, value in metadata.items():
        if key in _RESERVED_KEYS:
            continue
        if key.lower() in _HUGO_RESERVED_KEYS:
            continue  # Hugo 예약어(path 등)는 빌드를 깨뜨리므로 제외
        if value is None or value == "" or value == []:
            continue
        if isinstance(value, bool):
            lines.append(f"{key}: {str(value).lower()}")
        elif isinstance(value, list):
            items = ", ".join(_yaml_str(v) for v in value)
            lines.append(f"{key}: [{items}]")
        else:
            lines.append(f"{key}: {_yaml_str(value)}")

    lines.append("---")
    return "\n".join(lines)


# frontmatter 앞부분에서 notion_id 값을 읽기 위한 패턴
_NOTION_ID_RE = re.compile(r'^notion_id:\s*"?([0-9A-Za-z-]+)"?', re.MULTILINE)


def _existing_notion_id(file_path: str) -> str:
    """이미 저장된 파일의 frontmatter에서 notion_id를 읽는다(없으면 빈 문자열)."""
    try:
        with open(file_path, "r", encoding="utf-8") as f:
            head = f.read(2048)
    except OSError:
        return ""
    match = _NOTION_ID_RE.search(head)
    return match.group(1) if match else ""


def _resolve_output_path(file_path: str, notion_id: str) -> str:
    """제목이 같은 다른 페이지가 기존 파일을 덮어쓰지 않도록 경로를 조정한다.

    - 파일이 없으면 그대로.
    - 같은 notion_id면 동일 페이지의 재변환이므로 덮어쓴다(업데이트).
    - 다른 페이지면 notion_id 일부를 접미사로 붙여 충돌을 피한다.
    """
    if not os.path.exists(file_path):
        return file_path

    existing = _existing_notion_id(file_path)
    if existing and notion_id and existing == notion_id:
        return file_path

    base, ext = os.path.splitext(file_path)
    suffix = (notion_id or "").replace("-", "")[:8] or "dup"
    return f"{base}-{suffix}{ext}"


def save_page(vault_path: str, metadata: dict, body_md: str) -> str:
    """페이지를 Obsidian Vault에 저장하고 저장된 파일 경로를 반환한다."""
    os.makedirs(vault_path, exist_ok=True)

    filename = sanitize_filename(metadata.get("title", "Untitled")) + ".md"
    file_path = _resolve_output_path(
        os.path.join(vault_path, filename), metadata.get("notion_id", "")
    )

    frontmatter = build_frontmatter(metadata)

    # 썸네일은 frontmatter의 image 키(Hugo 대표 이미지)로만 노출한다.
    # 본문에 ![thumbnail]을 따로 넣으면 테마가 렌더링하는 대표 이미지와 중복되므로 넣지 않는다.
    content = f"{frontmatter}\n\n{body_md.strip()}\n"

    with open(file_path, "w", encoding="utf-8") as f:
        f.write(content)

    return file_path
