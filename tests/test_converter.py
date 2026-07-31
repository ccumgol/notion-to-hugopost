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


# ---------- 추가 블록 타입 커버리지 ----------

def _rt(text, **ann):
    return {"plain_text": text, "annotations": ann}


def test_quote():
    b = {"type": "quote", "quote": {"rich_text": [_rt("hi")]}}
    assert blocks_to_markdown([b]) == "> hi"


def test_callout_with_emoji():
    b = {"type": "callout", "callout": {
        "rich_text": [_rt("note")],
        "icon": {"type": "emoji", "emoji": "💡"},
    }}
    assert blocks_to_markdown([b]) == "> 💡 note"


def test_toggle_details_default_closed():
    # 기본(TOGGLE_STYLE=details): 접힌 <details>/<summary>로 변환
    b = {"type": "toggle", "toggle": {"rich_text": [_rt("T")]},
         "children": [{"type": "paragraph", "paragraph": {"rich_text": [_rt("body")]}}]}
    md = blocks_to_markdown([b])
    assert md == "<details>\n<summary>T</summary>\n\nbody\n\n</details>"


def test_toggle_details_without_children():
    b = {"type": "toggle", "toggle": {"rich_text": [_rt("empty")]}}
    md = blocks_to_markdown([b])
    assert md == "<details>\n<summary>empty</summary>\n</details>"


def test_toggle_expand_style_via_env(monkeypatch):
    # TOGGLE_STYLE=expand 로 되돌리면 기존 펼침 방식
    import src.converter as c
    monkeypatch.setattr(c, "_TOGGLE_STYLE", "expand")
    b = {"type": "toggle", "toggle": {"rich_text": [_rt("T")]},
         "children": [{"type": "paragraph", "paragraph": {"rich_text": [_rt("body")]}}]}
    md = blocks_to_markdown([b])
    assert "**T**" in md and "body" in md
    assert "<details>" not in md


def test_code_with_caption():
    b = {"type": "code", "code": {
        "language": "python", "rich_text": [_rt("x=1")], "caption": [_rt("cap")],
    }}
    assert blocks_to_markdown([b]) == "```python\nx=1\n```\n*cap*"


def test_equation_block():
    b = {"type": "equation", "equation": {"expression": "E=mc^2"}}
    assert blocks_to_markdown([b]) == "$$\nE=mc^2\n$$"


def test_bookmark_url_only():
    b = {"type": "bookmark", "bookmark": {"url": "https://x.com", "caption": []}}
    assert blocks_to_markdown([b]) == "[https://x.com](https://x.com)"


def test_bookmark_with_caption():
    b = {"type": "bookmark", "bookmark": {"url": "https://x.com", "caption": [_rt("label")]}}
    assert blocks_to_markdown([b]) == "[label](https://x.com)"


def test_link_preview():
    b = {"type": "link_preview", "link_preview": {"url": "https://x.com"}}
    assert blocks_to_markdown([b]) == "[https://x.com](https://x.com)"


def test_video_youtube_shortcode():
    b = {"type": "video", "video": {
        "type": "external", "external": {"url": "https://youtu.be/abcdefghijk"}, "caption": [],
    }}
    assert blocks_to_markdown([b]) == "{{< youtube abcdefghijk >}}"


def test_video_plain_link():
    b = {"type": "video", "video": {
        "type": "file", "file": {"url": "https://x/v.mp4"}, "caption": [],
    }}
    assert blocks_to_markdown([b]) == "[video](https://x/v.mp4)"


def test_image_external_fallback_when_no_map():
    b = {"type": "image", "id": "i", "image": {
        "type": "external", "external": {"url": "https://x/y.png"}, "caption": [],
    }}
    assert blocks_to_markdown([b]) == "![image](https://x/y.png)"


def test_image_with_caption_becomes_figure():
    b = {"type": "image", "id": "i", "image": {
        "type": "file", "file": {"url": "u"}, "caption": [_rt("cap")],
    }}
    ctx = build_context([b], image_map={"i": "images/p.webp"})
    md = blocks_to_markdown([b], ctx=ctx)
    assert md == '{{< figure src="images/p.webp" caption="cap" >}}'


def test_child_page_bold_title():
    b = {"type": "child_page", "child_page": {"title": "Sub"}}
    assert blocks_to_markdown([b]) == "**Sub**"


def test_column_list_flattens_content():
    inner = {"type": "paragraph", "paragraph": {"rich_text": [_rt("c")]}}
    col = {"type": "column", "column": {}, "children": [inner]}
    cl = {"type": "column_list", "column_list": {}, "children": [col]}
    assert blocks_to_markdown([cl]) == "c"


def test_todo_checked():
    b = {"type": "to_do", "to_do": {"rich_text": [_rt("done")], "checked": True}}
    assert blocks_to_markdown([b]) == "- [x] done"


def test_todo_unchecked():
    b = {"type": "to_do", "to_do": {"rich_text": [_rt("todo")], "checked": False}}
    assert blocks_to_markdown([b]) == "- [ ] todo"


def test_toc_lists_top_level_headings():
    blocks = [
        {"type": "heading_1", "id": "h1", "heading_1": {"rich_text": [_rt("First")]}},
        {"type": "table_of_contents", "table_of_contents": {}},
        {"type": "heading_1", "id": "h2", "heading_1": {"rich_text": [_rt("Second")]}},
    ]
    ctx = build_context(blocks)
    md = blocks_to_markdown(blocks, ctx=ctx)
    assert "- [First](#first)" in md
    assert "- [Second](#second)" in md


def test_table_without_header_still_valid():
    b = {"type": "table", "table": {"has_column_header": False, "table_width": 1},
         "children": [{"table_row": {"cells": [[_rt("only")]]}}]}
    assert blocks_to_markdown([b]) == "| only |\n| --- |"


def test_cell_escapes_pipe_and_newline():
    b = {"type": "table", "table": {"table_width": 1},
         "children": [{"table_row": {"cells": [[_rt("a|b\nc")]]}}]}
    md = blocks_to_markdown([b])
    assert "a\\|b<br>c" in md


def test_link_annotation_external():
    rt = {"plain_text": "site", "annotations": {}, "href": "https://ext.com"}
    md = blocks_to_markdown([{"type": "paragraph", "paragraph": {"rich_text": [rt]}}])
    assert md == "[site](https://ext.com)"


def test_strikethrough_and_italic():
    md = blocks_to_markdown([{"type": "paragraph", "paragraph": {"rich_text": [
        _rt("s", strikethrough=True),
    ]}}])
    assert md == "~~s~~"
