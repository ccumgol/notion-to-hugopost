"""converter 모듈 회귀 테스트 — 현재 동작을 고정한다."""
from __future__ import annotations

from src.converter import (
    slugify,
    _hugo_code_lang,
    _embed_shortcode,
    build_context,
    blocks_to_markdown,
)


# ---------- slugify ----------

def test_slugify_basic():
    assert slugify("Hello World") == "hello-world"


def test_slugify_keeps_hangul():
    assert slugify("한글 제목") == "한글-제목"


def test_slugify_strips_symbols():
    assert slugify("C++ Guide!") == "c-guide"


def test_slugify_empty_returns_section():
    assert slugify("   ") == "section"


# ---------- _hugo_code_lang ----------

def test_hugo_code_lang_maps_known():
    assert _hugo_code_lang("C++") == "cpp"
    assert _hugo_code_lang("Plain Text") == ""


def test_hugo_code_lang_passthrough():
    assert _hugo_code_lang("Python") == "python"


def test_hugo_code_lang_space_becomes_plain():
    assert _hugo_code_lang("some unknown lang") == ""


# ---------- _embed_shortcode ----------

def test_embed_youtube():
    sc = _embed_shortcode("https://youtu.be/dQw4w9WgXcQ")
    assert sc == "{{< youtube dQw4w9WgXcQ >}}"


def test_embed_vimeo():
    sc = _embed_shortcode("https://vimeo.com/123456")
    assert sc == "{{< vimeo 123456 >}}"


def test_embed_non_video_returns_none():
    assert _embed_shortcode("https://example.com") is None


# ---------- blocks_to_markdown ----------

def _para(text: str) -> dict:
    return {
        "type": "paragraph",
        "paragraph": {"rich_text": [{"plain_text": text, "annotations": {}}]},
    }


def test_paragraph():
    md = blocks_to_markdown([_para("Hello")])
    assert md == "Hello"


def test_heading_and_slug_anchor():
    blocks = [
        {
            "type": "heading_1",
            "id": "abc",
            "heading_1": {"rich_text": [{"plain_text": "Title", "annotations": {}}]},
        }
    ]
    md = blocks_to_markdown(blocks)
    assert md == "# Title"


def test_bulleted_list_tight():
    blocks = [
        {"type": "bulleted_list_item",
         "bulleted_list_item": {"rich_text": [{"plain_text": "a", "annotations": {}}]}},
        {"type": "bulleted_list_item",
         "bulleted_list_item": {"rich_text": [{"plain_text": "b", "annotations": {}}]}},
    ]
    md = blocks_to_markdown(blocks)
    assert md == "- a\n- b"


def test_numbered_list_counter():
    blocks = [
        {"type": "numbered_list_item",
         "numbered_list_item": {"rich_text": [{"plain_text": "x", "annotations": {}}]}},
        {"type": "numbered_list_item",
         "numbered_list_item": {"rich_text": [{"plain_text": "y", "annotations": {}}]}},
    ]
    md = blocks_to_markdown(blocks)
    assert md == "1. x\n2. y"


def test_rich_text_annotations():
    rich = {"plain_text": "bold", "annotations": {"bold": True}}
    md = blocks_to_markdown([{"type": "paragraph", "paragraph": {"rich_text": [rich]}}])
    assert md == "**bold**"


def test_code_block_language_mapping():
    blocks = [{
        "type": "code",
        "code": {
            "language": "C++",
            "rich_text": [{"plain_text": "int main(){}", "annotations": {}}],
        },
    }]
    md = blocks_to_markdown(blocks)
    assert md == "```cpp\nint main(){}\n```"


def test_divider():
    assert blocks_to_markdown([{"type": "divider", "divider": {}}]) == "---"


def test_table_with_separator_row():
    blocks = [{
        "type": "table",
        "table": {"has_column_header": True, "table_width": 2},
        "children": [
            {"table_row": {"cells": [
                [{"plain_text": "H1", "annotations": {}}],
                [{"plain_text": "H2", "annotations": {}}],
            ]}},
            {"table_row": {"cells": [
                [{"plain_text": "a", "annotations": {}}],
                [{"plain_text": "b", "annotations": {}}],
            ]}},
        ],
    }]
    md = blocks_to_markdown(blocks)
    assert md == "| H1 | H2 |\n| --- | --- |\n| a | b |"


def test_internal_link_resolves_to_anchor():
    heading_id = "1234567890abcdef1234567890abcdef"
    blocks = [
        {
            "type": "heading_2",
            "id": heading_id,
            "heading_2": {"rich_text": [{"plain_text": "Target", "annotations": {}}]},
        },
        {
            "type": "paragraph",
            "paragraph": {"rich_text": [{
                "plain_text": "link",
                "annotations": {},
                "href": f"https://notion.so/page#{heading_id}",
            }]},
        },
    ]
    ctx = build_context(blocks)
    md = blocks_to_markdown(blocks, ctx=ctx)
    assert "[link](#target)" in md


def test_image_from_map_local_path():
    blocks = [{
        "type": "image",
        "id": "img1",
        "image": {"type": "file", "file": {"url": "https://x/y.png"}, "caption": []},
    }]
    ctx = build_context(blocks, image_map={"img1": "images/pic.webp"})
    md = blocks_to_markdown(blocks, ctx=ctx)
    assert md == "![image](images/pic.webp)"


def test_image_dedup_none_removed():
    blocks = [{
        "type": "image",
        "id": "img1",
        "image": {"type": "file", "file": {"url": "https://x/y.png"}, "caption": []},
    }]
    ctx = build_context(blocks, image_map={"img1": None})
    md = blocks_to_markdown(blocks, ctx=ctx)
    assert md == ""
