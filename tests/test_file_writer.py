"""file_writer 모듈 회귀 테스트 — 현재 동작을 고정한다."""
from __future__ import annotations

from src.file_writer import (
    sanitize_filename,
    sanitize_subpath,
    _yaml_str,
    build_frontmatter,
    save_page,
)


# ---------- sanitize_filename ----------

def test_sanitize_filename_removes_illegal():
    assert sanitize_filename('a/b:c*?"<>|d') == "abcd"


def test_sanitize_filename_strips_dots_spaces():
    assert sanitize_filename("  hello.  ") == "hello"


def test_sanitize_filename_empty_fallback():
    assert sanitize_filename("///") == "Untitled"


# ---------- sanitize_subpath (경로 탈출 방어) ----------

def test_subpath_basic():
    assert sanitize_subpath("a/b/c") == "a/b/c"


def test_subpath_rejects_parent_traversal():
    # '..' 세그먼트는 제거되어 vault 밖으로 못 나간다
    assert sanitize_subpath("../../etc") == "etc"
    assert sanitize_subpath("a/../b") == "a/b"


def test_subpath_absolute_becomes_relative():
    assert sanitize_subpath("/abs/path") == "abs/path"


def test_subpath_backslash_normalized():
    assert sanitize_subpath("a\\b") == "a/b"


def test_subpath_empty():
    assert sanitize_subpath("") == ""


# ---------- _yaml_str ----------

def test_yaml_str_quotes():
    assert _yaml_str("hello") == '"hello"'


def test_yaml_str_escapes_quotes():
    assert _yaml_str('say "hi"') == '"say \\"hi\\""'


def test_yaml_str_escapes_backslash():
    assert _yaml_str("a\\b") == '"a\\\\b"'


def test_yaml_str_escapes_newline():
    # 개행이 그대로 들어가면 frontmatter가 깨지므로 \n 으로 이스케이프
    assert _yaml_str("line1\nline2") == '"line1\\nline2"'


def test_yaml_str_escapes_tab_and_cr():
    assert _yaml_str("a\tb\rc") == '"a\\tb\\rc"'


def test_yaml_str_escapes_other_control_chars():
    # 벨(0x07) 같은 기타 제어문자는 \xHH 로
    assert _yaml_str("a\x07b") == '"a\\x07b"'


# ---------- build_frontmatter ----------

def test_frontmatter_minimal():
    fm = build_frontmatter({"title": "My Post"})
    assert fm.startswith("---")
    assert fm.endswith("---")
    assert 'title: "My Post"' in fm
    assert "comments: false" in fm


def test_frontmatter_tags_and_date():
    fm = build_frontmatter({"title": "T", "date": "2024-01-01", "tags": ["x", "y"]})
    # date/notion_* 값도 안전하게 따옴표로 감싼다
    assert 'date: "2024-01-01"' in fm
    assert 'tags: ["x", "y"]' in fm


def test_frontmatter_url_is_quoted():
    fm = build_frontmatter({"title": "T", "notion_url": "https://notion.so/abc:1"})
    assert 'notion_url: "https://notion.so/abc:1"' in fm


def test_frontmatter_title_with_newline_does_not_break():
    fm = build_frontmatter({"title": "line1\nline2"})
    # frontmatter는 정확히 두 개의 '---' 구분선만 가져야 한다
    assert fm.count("\n---") == 1  # 닫는 구분선
    assert 'title: "line1\\nline2"' in fm


def test_frontmatter_summary_dual_output():
    fm = build_frontmatter({"title": "T", "summary": "hi"})
    assert 'summary: "hi"' in fm
    assert 'description: "hi"' in fm


def test_frontmatter_excludes_hugo_reserved_path():
    fm = build_frontmatter({"title": "T", "path": "should-not-appear"})
    assert "should-not-appear" not in fm


def test_frontmatter_bool_lowercase():
    fm = build_frontmatter({"title": "T", "featured": True})
    assert "featured: true" in fm


# ---------- save_page 파일명 충돌 방지 ----------

def test_save_page_creates_file(tmp_path):
    meta = {"title": "Post", "notion_id": "id-1"}
    path = save_page(str(tmp_path), meta, "body")
    assert path.endswith("Post.md")
    assert "body" in (tmp_path / "Post.md").read_text(encoding="utf-8")


def test_save_page_same_notion_id_overwrites(tmp_path):
    meta = {"title": "Post", "notion_id": "id-1"}
    path1 = save_page(str(tmp_path), meta, "first")
    # 같은 페이지 재변환 → 같은 파일 덮어쓰기(업데이트)
    meta2 = {"title": "Post", "notion_id": "id-1"}
    path2 = save_page(str(tmp_path), meta2, "second")
    assert path1 == path2
    assert "second" in (tmp_path / "Post.md").read_text(encoding="utf-8")


def test_save_page_different_notion_id_gets_suffix(tmp_path):
    save_page(str(tmp_path), {"title": "Post", "notion_id": "aaaaaaaa-1111"}, "a")
    # 제목은 같지만 다른 페이지 → 접미사가 붙어 덮어쓰기 방지
    path2 = save_page(str(tmp_path), {"title": "Post", "notion_id": "bbbbbbbb-2222"}, "b")
    assert path2 != str(tmp_path / "Post.md")
    assert (tmp_path / "Post.md").read_text(encoding="utf-8").count("a") >= 1
    assert "bbbbbbbb" in path2
