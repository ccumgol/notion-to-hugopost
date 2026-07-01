"""Notion API 통신 및 데이터 수집 모듈."""
from __future__ import annotations
from notion_client import Client


def get_ready_pages(client: Client, database_id: str, status_property: str) -> list[dict]:
    """Obsidian_status가 'Ready'인 페이지 목록을 반환한다."""
    results = []
    cursor = None

    while True:
        kwargs: dict = dict(
            database_id=database_id,
            filter={
                "property": status_property,
                "select": {"equals": "Ready"},
            },
        )
        if cursor:
            kwargs["start_cursor"] = cursor

        response = client.databases.query(**kwargs)
        results.extend(response["results"])

        if not response.get("has_more"):
            break
        cursor = response["next_cursor"]

    return results


def mark_page_done(client: Client, page_id: str, status_property: str) -> None:
    """페이지의 Obsidian_status를 'Done'으로 업데이트한다."""
    client.pages.update(
        page_id=page_id,
        properties={
            status_property: {
                "select": {"name": "Done"},
            }
        },
    )


def get_page_blocks(client: Client, block_id: str) -> list[dict]:
    """페이지의 모든 블록을 재귀적으로 가져온다."""
    blocks = []
    cursor = None

    while True:
        kwargs: dict = dict(block_id=block_id)
        if cursor:
            kwargs["start_cursor"] = cursor

        response = client.blocks.children.list(**kwargs)
        for block in response["results"]:
            blocks.append(block)
            if block.get("has_children"):
                block["children"] = get_page_blocks(client, block["id"])
        if not response.get("has_more"):
            break
        cursor = response["next_cursor"]

    return blocks


# frontmatter로 내보내지 않을 Notion 속성 (백업/관리 전용, 소문자로 비교)
_EXCLUDED_PROPERTIES = {"obsidian_status", "status"}


def extract_page_metadata(page: dict) -> dict:
    """페이지에서 메타데이터(제목, 날짜, 태그 등)를 추출한다."""
    props = page.get("properties", {})
    metadata = {
        "notion_id": page["id"],
        "notion_url": page.get("url", ""),
        # Hugo 발행일 기본값: 페이지 생성 시각 (전체 타임스탬프)
        "date": page.get("created_time", ""),
        "created_time": page.get("created_time", "")[:10],
        "last_edited_time": page.get("last_edited_time", "")[:10],
        "title": "",
        "tags": [],
        "author": "",
    }

    for prop_name, prop_value in props.items():
        # 백업/관리 전용 속성은 frontmatter에서 제외
        if prop_name.lower() in _EXCLUDED_PROPERTIES:
            continue

        prop_type = prop_value.get("type")

        if prop_type == "title":
            rich_texts = prop_value.get("title", [])
            metadata["title"] = _extract_plain_text(rich_texts)

        elif prop_type == "multi_select":
            options = prop_value.get("multi_select", [])
            if prop_name.lower() in ("tags", "tag", "태그"):
                metadata["tags"] = [opt["name"] for opt in options]
            else:
                metadata[prop_name] = [opt["name"] for opt in options]

        elif prop_type == "select":
            selected = prop_value.get("select")
            if selected:
                metadata[prop_name] = selected["name"]

        elif prop_type == "date":
            date_val = prop_value.get("date")
            if date_val:
                metadata[prop_name] = date_val.get("start", "")

        elif prop_type == "rich_text":
            rich_texts = prop_value.get("rich_text", [])
            text = _extract_plain_text(rich_texts)
            if text:
                # 'Summary'(요약) 속성 → Hugo 글목록 요약(summary/description)
                if prop_name.lower() in ("summary", "요약", "description", "설명"):
                    metadata["summary"] = text
                else:
                    metadata[prop_name] = text

        elif prop_type == "number":
            metadata[prop_name] = prop_value.get("number")

        elif prop_type == "checkbox":
            metadata[prop_name] = prop_value.get("checkbox", False)

        # '생성일시' 속성 → Hugo 발행일 (date)
        elif prop_type == "created_time":
            created = prop_value.get("created_time", "")
            if created:
                metadata["date"] = created

        # '생성자' 속성 → Hugo 작성자 (author)
        elif prop_type == "created_by":
            user = prop_value.get("created_by", {})
            name = user.get("name", "")
            if name:
                metadata["author"] = name

    return metadata


def extract_subpath(page: dict, path_property: str) -> str:
    """경로 속성값을 추출한다(rich_text/select/multi_select 지원).

    multi_select는 선택한 옵션들을 '/'로 이어 중첩 폴더 경로로 본다.
    """
    # 속성 이름을 대소문자 무관하게 찾는다 ('path' vs 'Path' 불일치 방지)
    props = page.get("properties", {})
    prop = props.get(path_property)
    if prop is None:
        target = path_property.lower()
        for name, value in props.items():
            if name.lower() == target:
                prop = value
                break
    if not prop:
        return ""

    prop_type = prop.get("type")
    if prop_type == "rich_text":
        return _extract_plain_text(prop.get("rich_text", []))
    if prop_type == "select":
        selected = prop.get("select")
        return selected["name"] if selected else ""
    if prop_type == "multi_select":
        options = prop.get("multi_select", [])
        return "/".join(opt["name"] for opt in options)
    return ""


def _extract_plain_text(rich_texts: list[dict]) -> str:
    return "".join(rt.get("plain_text", "") for rt in rich_texts)
