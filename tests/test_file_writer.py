"""file_writer 모듈 회귀 테스트 — 현재 동작을 고정한다."""
from __future__ import annotations

from src.file_writer import (
    sanitize_filename,
    sanitize_subpath,
    _yaml_str,
    build_frontmatter,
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


# ---------- build_frontmatter ----------

def test_frontmatter_minimal():
    fm = build_frontmatter({"title": "My Post"})
    assert fm.startswith("---")
    assert fm.endswith("---")
    assert 'title: "My Post"' in fm
    assert "comments: false" in fm


def test_frontmatter_tags_and_date():
    fm = build_frontmatter({"title": "T", "date": "2024-01-01", "tags": ["x", "y"]})
    assert "date: 2024-01-01" in fm
    assert 'tags: ["x", "y"]' in fm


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
