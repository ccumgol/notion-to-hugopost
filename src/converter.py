"""Notion 블록을 Markdown으로 변환하는 모듈."""
from __future__ import annotations

import os
import re

# 토글 변환 방식:
#   "details" (기본) → 접이식 <details>/<summary> HTML (네이티브 ►/▼ 마커)
#   "expand"         → 제목(굵게) + 내용을 펼쳐서 렌더링(구 방식)
# details 방식은 Hugo에서 markup.goldmark.renderer.unsafe=true 가 필요하다.
_TOGGLE_STYLE = os.environ.get("TOGGLE_STYLE", "details").strip().lower()


def _toggle_details(summary_text: str, children_md: str) -> str:
    """토글을 접이식 <details>/<summary>로 변환한다(기본 닫힘).

    goldmark가 내부 마크다운을 렌더링하도록 summary와 본문을 빈 줄로 구분한다.
    HTML 블록이 코드블록으로 오인되지 않도록 들여쓰기 없이 좌측 정렬로 출력한다.
    """
    summary = summary_text or "toggle"
    parts = ["<details>", f"<summary>{summary}</summary>"]
    if children_md:
        parts.append("")
        parts.append(children_md)
        parts.append("")
    parts.append("</details>")
    return "\n".join(parts)

_HEADING_LEVELS = {"heading_1": 1, "heading_2": 2, "heading_3": 3}
_LIST_TYPES = {"bulleted_list_item", "numbered_list_item", "to_do"}

# Notion 내부 링크의 fragment에 들어가는 블록 ID (32자리 hex, 대시 유무 모두)
_BLOCK_ID_FRAGMENT = re.compile(
    r"#([0-9a-fA-F]{32}|[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})"
)

# 임베드 URL → Hugo shortcode 변환용 패턴
_YOUTUBE_RE = re.compile(
    r"(?:youtube\.com/(?:watch\?(?:.*&)?v=|embed/|shorts/|live/|v/)|youtu\.be/)([A-Za-z0-9_-]{11})"
)
_VIMEO_RE = re.compile(r"vimeo\.com/(?:video/)?(\d+)")


# Notion 코드 언어 → Hugo(Chroma) 식별자 매핑. 값이 ''면 언어 표기 없는 코드블록.
_LANG_MAP = {
    "plain text": "",
    "plaintext": "",
    "c++": "cpp",
    "c#": "csharp",
    "objective-c": "objc",
    "f#": "fsharp",
    "visual basic": "vb",
    "vb.net": "vbnet",
    "docker": "dockerfile",
}


def _hugo_code_lang(notion_lang: str) -> str:
    """Notion 코드 언어를 Hugo(Chroma)가 인식하는 식별자로 변환한다."""
    lang = (notion_lang or "").strip().lower()
    if lang in _LANG_MAP:
        return _LANG_MAP[lang]
    # Chroma는 공백이 든 식별자를 인식하지 못하므로 일반 코드블록으로 처리
    if " " in lang:
        return ""
    return lang


def _embed_shortcode(url: str) -> str | None:
    """유튜브/비메오 URL이면 Hugo shortcode 문자열을, 아니면 None을 반환한다."""
    if not url:
        return None
    m = _YOUTUBE_RE.search(url)
    if m:
        return f"{{{{< youtube {m.group(1)} >}}}}"
    m = _VIMEO_RE.search(url)
    if m:
        return f"{{{{< vimeo {m.group(1)} >}}}}"
    return None


def build_context(blocks: list[dict], image_map: dict | None = None) -> dict:
    """변환에 필요한 컨텍스트(헤딩 앵커 + 본문 이미지 경로 매핑)를 만든다."""
    ctx = _build_heading_context(blocks)
    ctx["image_map"] = image_map or {}
    return ctx


def blocks_to_markdown(blocks: list[dict], depth: int = 0, ctx: dict | None = None) -> str:
    """블록 목록을 Markdown으로 변환한다.

    블록 사이는 빈 줄(\\n\\n)로 구분해 별도 문단이 되게 하고,
    인접한 같은 종류의 리스트 항목끼리는 단일 줄바꿈(\\n)으로 붙여 하나의 목록으로 만든다.
    """
    if ctx is None:
        ctx = build_context(blocks)

    rendered: list[tuple[str, str]] = []
    numbered_counter: dict[int, int] = {}

    for block in blocks:
        block_type = block.get("type", "")

        # 번호 목록 연속 구간이 끊기면 카운터를 리셋한다
        if block_type != "numbered_list_item":
            numbered_counter.pop(depth, None)

        md = _convert_block(block, block_type, depth, numbered_counter, ctx)
        if md is None:
            continue
        rendered.append((block_type, md))

    return _join_blocks(rendered)


def _join_blocks(rendered: list[tuple[str, str]]) -> str:
    """렌더링된 블록들을 종류에 맞는 구분자로 연결한다."""
    out: list[str] = []
    for i, (btype, md) in enumerate(rendered):
        if i == 0:
            out.append(md)
            continue
        prev_btype = rendered[i - 1][0]
        # 같은 종류의 리스트 항목이 이어지면 단일 줄바꿈(tight list)
        if btype in _LIST_TYPES and prev_btype == btype:
            out.append("\n" + md)
        else:
            out.append("\n\n" + md)
    return "".join(out)


def slugify(text: str) -> str:
    """헤딩 텍스트를 Hugo(goldmark)/GitHub 호환 앵커 슬러그로 변환한다."""
    slug = text.strip().lower()
    slug = re.sub(r"[^\w\s\-가-힣]", "", slug, flags=re.UNICODE)
    slug = re.sub(r"[\s_]+", "-", slug)
    slug = slug.strip("-")
    return slug if slug else "section"


def _build_heading_context(blocks: list[dict]) -> dict:
    """문서 전체 헤딩을 수집해 목차/앵커 변환용 컨텍스트를 만든다.

    반환: {"headings": [(level, text, slug), ...], "anchors": {block_id_nodash: slug}}
    """
    headings: list[tuple[int, str, str]] = []
    anchors: dict[str, str] = {}
    slug_counts: dict[str, int] = {}

    def walk(block_list: list[dict]) -> None:
        for block in block_list:
            block_type = block.get("type", "")
            if block_type in _HEADING_LEVELS:
                rich_texts = block[block_type].get("rich_text", [])
                plain = "".join(rt.get("plain_text", "") for rt in rich_texts)
                base_slug = slugify(plain)

                # 중복 헤딩은 goldmark/GitHub 규칙대로 -1, -2 suffix
                count = slug_counts.get(base_slug, 0)
                slug_counts[base_slug] = count + 1
                slug = base_slug if count == 0 else f"{base_slug}-{count}"

                headings.append((_HEADING_LEVELS[block_type], plain, slug))
                block_id = block.get("id", "").replace("-", "").lower()
                if block_id:
                    anchors[block_id] = slug

            if block.get("children"):
                walk(block["children"])

    walk(blocks)
    return {"headings": headings, "anchors": anchors}


def _resolve_internal_link(href: str, ctx: dict) -> str:
    """같은 문서의 헤딩을 가리키는 Notion 링크를 마크다운 앵커로 치환한다."""
    match = _BLOCK_ID_FRAGMENT.search(href)
    if not match:
        return href

    block_id = match.group(1).replace("-", "").lower()
    slug = ctx.get("anchors", {}).get(block_id)
    return f"#{slug}" if slug else href


def _convert_toc(ctx: dict) -> str:
    """table_of_contents 블록을 1단계(최상위) 헤딩만 담은 목차로 변환한다."""
    headings = ctx.get("headings", [])
    if not headings:
        return ""

    min_level = min(level for level, _, _ in headings)
    lines = [
        f"- [{text}](#{slug})"
        for level, text, slug in headings
        if level == min_level
    ]
    return "\n".join(lines)


def _convert_block(
    block: dict, block_type: str, depth: int, numbered_counter: dict, ctx: dict
) -> str | None:
    indent = "  " * depth

    if block_type == "paragraph":
        text = _rich_texts_to_md(block["paragraph"]["rich_text"], ctx)
        children_md = _render_children(block, depth, ctx)
        if not text and not children_md:
            return None  # 빈 문단은 건너뛴다
        result = f"{indent}{text}" if text else ""
        if children_md:
            result = f"{result}\n\n{children_md}" if result else children_md
        return result

    elif block_type in _HEADING_LEVELS:
        level = _HEADING_LEVELS[block_type]
        text = _rich_texts_to_md(block[block_type]["rich_text"], ctx)
        result = f"{'#' * level} {text}"
        # 토글 헤딩(is_toggleable)은 children을 가지므로 헤딩 뒤 본문으로 펼쳐 렌더링
        children_md = _render_children(block, depth, ctx)
        if children_md:
            result += f"\n\n{children_md}"
        return result

    elif block_type == "bulleted_list_item":
        text = _rich_texts_to_md(block["bulleted_list_item"]["rich_text"], ctx)
        children_md = _render_children(block, depth + 1, ctx)
        result = f"{indent}- {text}"
        if children_md:
            result += "\n" + children_md
        return result

    elif block_type == "numbered_list_item":
        numbered_counter[depth] = numbered_counter.get(depth, 0) + 1
        num = numbered_counter[depth]
        text = _rich_texts_to_md(block["numbered_list_item"]["rich_text"], ctx)
        children_md = _render_children(block, depth + 1, ctx)
        result = f"{indent}{num}. {text}"
        if children_md:
            result += "\n" + children_md
        return result

    elif block_type == "to_do":
        checked = block["to_do"].get("checked", False)
        text = _rich_texts_to_md(block["to_do"]["rich_text"], ctx)
        checkbox = "[x]" if checked else "[ ]"
        children_md = _render_children(block, depth + 1, ctx)
        result = f"{indent}- {checkbox} {text}"
        if children_md:
            result += "\n" + children_md
        return result

    elif block_type == "toggle":
        text = _rich_texts_to_md(block["toggle"]["rich_text"], ctx)
        children_md = _render_children(block, depth, ctx)
        # 기본: 접이식 <details>(네이티브 ►/▼ 마커). "expand"면 펼쳐서 렌더링.
        if _TOGGLE_STYLE == "details":
            return _toggle_details(text, children_md)
        result = f"{indent}**{text}**" if text else ""
        if children_md:
            result = f"{result}\n\n{children_md}" if result else children_md
        return result or None

    elif block_type == "code":
        language = _hugo_code_lang(block["code"].get("language", ""))
        text = _rich_texts_to_plain(block["code"]["rich_text"])
        caption = _rich_texts_to_md(block["code"].get("caption", []), ctx)
        result = f"```{language}\n{text}\n```"
        if caption:
            result += f"\n*{caption}*"
        return result

    elif block_type == "quote":
        text = _rich_texts_to_md(block["quote"]["rich_text"], ctx)
        lines = [f"> {line}" for line in text.split("\n")]
        result = "\n".join(lines)
        children_md = _render_children(block, depth, ctx)
        if children_md:
            quoted = "\n".join(f"> {line}" for line in children_md.split("\n"))
            result += "\n>\n" + quoted
        return result

    elif block_type == "callout":
        icon = ""
        icon_data = block["callout"].get("icon")
        if icon_data and icon_data.get("type") == "emoji":
            icon = icon_data.get("emoji", "") + " "
        text = _rich_texts_to_md(block["callout"]["rich_text"], ctx)
        result = f"> {icon}{text}"
        children_md = _render_children(block, depth, ctx)
        if children_md:
            quoted = "\n".join(f"> {line}" for line in children_md.split("\n"))
            result += "\n>\n" + quoted
        return result

    elif block_type == "divider":
        return "---"

    elif block_type == "image":
        # 다운로드된 본문 이미지는 로컬 경로로, 썸네일과 중복되면 제거한다.
        image_map = ctx.get("image_map", {})
        block_id = block.get("id", "")
        caption_texts = block["image"].get("caption", [])
        caption = "".join(rt.get("plain_text", "") for rt in caption_texts)
        if block_id in image_map:
            local_path = image_map[block_id]
            if local_path is None:
                return None  # 썸네일과 동일 → 본문에서 제거
            return _image_markup(local_path, caption)
        # 매핑에 없으면(다운로드 단계를 거치지 않은 경우) 원본 URL로 폴백
        url = _media_url(block["image"])
        return _image_markup(url, caption) if url else None

    elif block_type == "video":
        media = block["video"]
        url = _media_url(media)
        # 유튜브/비메오는 Hugo shortcode로 임베드
        shortcode = _embed_shortcode(url)
        if shortcode:
            return shortcode
        caption = "".join(rt.get("plain_text", "") for rt in media.get("caption", []))
        return f"[{caption or 'video'}]({url})" if url else None

    elif block_type == "embed":
        url = block["embed"].get("url", "")
        shortcode = _embed_shortcode(url)
        if shortcode:
            return shortcode
        caption = _rich_texts_to_md(block["embed"].get("caption", []), ctx)
        return f"[{caption or url}]({url})" if url else None

    elif block_type == "file":
        return _convert_media(block["file"], default_label="file", as_image=False)

    elif block_type == "bookmark":
        url = block["bookmark"].get("url", "")
        caption = _rich_texts_to_md(block["bookmark"].get("caption", []), ctx)
        label = caption if caption else url
        return f"[{label}]({url})"

    elif block_type == "link_preview":
        url = block["link_preview"].get("url", "")
        return f"[{url}]({url})"

    elif block_type == "equation":
        expression = block["equation"].get("expression", "")
        return f"$$\n{expression}\n$$"

    elif block_type == "table":
        return _convert_table(block, ctx)

    elif block_type in ("column_list", "column", "synced_block"):
        # 구조 블록: 내부 내용만 펼쳐서 렌더링
        return _render_children(block, depth, ctx) or None

    elif block_type == "child_page":
        # Hugo는 Obsidian 위키링크([[ ]])를 지원하지 않으므로 제목을 굵게만 표시
        title = block["child_page"].get("title", "Untitled")
        return f"**{title}**"

    elif block_type == "table_of_contents":
        return _convert_toc(ctx) or None

    elif block_type in ("unsupported", "breadcrumb"):
        return None

    # 알 수 없는 블록이라도 children이 있으면 내용 유실을 막기 위해 렌더링
    return _render_children(block, depth, ctx) or None


def _media_url(media: dict) -> str:
    """image/video/file 블록에서 URL을 추출한다."""
    if media.get("type") == "external":
        return media.get("external", {}).get("url", "")
    if media.get("type") == "file":
        return media.get("file", {}).get("url", "")
    return ""


def _image_markup(src: str, caption: str) -> str:
    """이미지를 Markdown으로 변환한다.

    캡션이 있으면 Hugo의 figure shortcode로 캡션을 함께 표시하고,
    없으면 표준 Markdown 이미지로 출력한다.
    """
    if caption:
        safe = caption.replace('"', "&quot;")
        return f'{{{{< figure src="{src}" caption="{safe}" >}}}}'
    return f"![image]({src})"


def _convert_media(media: dict, default_label: str, as_image: bool) -> str:
    url = _media_url(media)
    caption_texts = media.get("caption", [])
    caption = "".join(rt.get("plain_text", "") for rt in caption_texts)
    label = caption if caption else default_label
    prefix = "!" if as_image else ""
    return f"{prefix}[{label}]({url})"


def _render_children(block: dict, depth: int, ctx: dict) -> str:
    children = block.get("children", [])
    if not children:
        return ""
    return blocks_to_markdown(children, depth, ctx)


def _convert_table(block: dict, ctx: dict) -> str:
    rows = block.get("children", [])
    if not rows:
        return ""

    has_column_header = block.get("table", {}).get("has_column_header", False)
    col_count = block.get("table", {}).get("table_width", 0)

    rendered_rows: list[list[str]] = []
    for row in rows:
        cells = row.get("table_row", {}).get("cells", [])
        cell_texts = [_cell_to_md(cell, ctx) for cell in cells]
        rendered_rows.append(cell_texts)
        col_count = max(col_count, len(cell_texts))

    if not rendered_rows:
        return ""

    lines: list[str] = []
    for i, cells in enumerate(rendered_rows):
        # 모든 행의 셀 개수를 맞춰 표 구조가 깨지지 않게 한다
        padded = cells + [""] * (col_count - len(cells))
        lines.append("| " + " | ".join(padded) + " |")

        # 마크다운 표는 헤더 다음에 반드시 구분행이 필요하다.
        # 컬럼 헤더가 없어도 첫 행을 헤더로 삼아 구분행을 넣어 유효한 표로 만든다.
        if i == 0:
            lines.append("| " + " | ".join(["---"] * col_count) + " |")

    return "\n".join(lines)


def _cell_to_md(rich_texts: list[dict], ctx: dict) -> str:
    """표 셀 내용을 변환한다. 셀 안의 파이프/줄바꿈은 표가 깨지지 않게 처리한다."""
    text = _rich_texts_to_md(rich_texts, ctx)
    text = text.replace("|", "\\|")
    text = text.replace("\n", "<br>")
    return text


def _rich_texts_to_plain(rich_texts: list[dict]) -> str:
    """코드 블록 등 서식 없이 원문 그대로 필요한 경우."""
    return "".join(rt.get("plain_text", "") for rt in rich_texts)


def _rich_texts_to_md(rich_texts: list[dict], ctx: dict) -> str:
    parts = []
    for rt in rich_texts:
        text = rt.get("plain_text", "")
        annotations = rt.get("annotations", {})
        href = rt.get("href")

        if annotations.get("code"):
            text = f"`{text}`"
        if annotations.get("bold"):
            text = f"**{text}**"
        if annotations.get("italic"):
            text = f"*{text}*"
        if annotations.get("strikethrough"):
            text = f"~~{text}~~"
        if href:
            href = _resolve_internal_link(href, ctx)
            text = f"[{text}]({href})"

        parts.append(text)

    return "".join(parts)
