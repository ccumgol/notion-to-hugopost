"""sync 모듈의 순수 로직(vault 경로 결정, CLI 파싱) 테스트."""
from __future__ import annotations

import pytest

import sync


# ---------- resolve_vault_path ----------

def test_cli_vault_takes_priority(tmp_path):
    path = sync.resolve_vault_path(
        cli_vault=str(tmp_path), env_vault=None, picker=None, platform="linux"
    )
    assert path == str(tmp_path)


def test_env_vault_used_when_no_cli(tmp_path):
    path = sync.resolve_vault_path(
        cli_vault=None, env_vault=str(tmp_path), picker=None, platform="linux"
    )
    assert path == str(tmp_path)


def test_cli_beats_env(tmp_path):
    other = tmp_path / "cli"
    other.mkdir()
    path = sync.resolve_vault_path(
        cli_vault=str(other), env_vault=str(tmp_path), picker=None, platform="linux"
    )
    assert path == str(other)


def test_nonexistent_path_exits(tmp_path):
    missing = tmp_path / "does-not-exist"
    with pytest.raises(SystemExit):
        sync.resolve_vault_path(
            cli_vault=str(missing), env_vault=None, picker=None, platform="linux"
        )


def test_macos_falls_back_to_picker(tmp_path):
    called = {"n": 0}

    def fake_picker():
        called["n"] += 1
        return str(tmp_path)

    path = sync.resolve_vault_path(
        cli_vault=None, env_vault=None, picker=fake_picker, platform="darwin"
    )
    assert path == str(tmp_path)
    assert called["n"] == 1


def test_non_macos_without_path_exits():
    with pytest.raises(SystemExit):
        sync.resolve_vault_path(
            cli_vault=None, env_vault=None, picker=None, platform="linux"
        )


def test_trailing_slash_and_user_expansion(tmp_path):
    path = sync.resolve_vault_path(
        cli_vault=str(tmp_path) + "/", env_vault=None, picker=None, platform="linux"
    )
    assert path == str(tmp_path)


# ---------- build_arg_parser ----------

def test_parser_defaults():
    args = sync.build_arg_parser().parse_args([])
    assert args.vault is None
    assert args.dry_run is False
    assert args.limit is None


def test_parser_flags():
    args = sync.build_arg_parser().parse_args(
        ["--vault", "/tmp/v", "--dry-run", "--limit", "3"]
    )
    assert args.vault == "/tmp/v"
    assert args.dry_run is True
    assert args.limit == 3


# ---------- sync() 통합 (fake client/함수 주입) ----------

def _wire_fakes(monkeypatch, page, blocks, marked):
    monkeypatch.setenv("NOTION_TOKEN", "t")
    monkeypatch.setenv("DATABASE_ID", "d")
    monkeypatch.setattr(sync, "Client", lambda auth: object())
    monkeypatch.setattr(sync, "get_ready_pages", lambda c, d, s: [page] if page else [])
    monkeypatch.setattr(sync, "get_page_blocks", lambda c, pid: blocks)
    monkeypatch.setattr(sync, "extract_thumbnail_url", lambda p, t: None)
    monkeypatch.setattr(sync, "download_content_images", lambda *a, **k: {})
    monkeypatch.setattr(sync, "mark_page_done", lambda c, pid, s: marked.append(pid))


_PAGE = {
    "id": "p1", "url": "https://n/p1",
    "created_time": "2024-01-01T00:00:00.000Z",
    "last_edited_time": "2024-01-02T00:00:00.000Z",
    "properties": {"Name": {"type": "title", "title": [{"plain_text": "Hello"}]}},
}
_BLOCKS = [{"type": "paragraph",
            "paragraph": {"rich_text": [{"plain_text": "body", "annotations": {}}]}}]


def test_sync_end_to_end_writes_and_marks(monkeypatch, tmp_path):
    marked = []
    _wire_fakes(monkeypatch, _PAGE, _BLOCKS, marked)
    args = sync.build_arg_parser().parse_args(["--vault", str(tmp_path)])
    sync.sync(args)
    out = tmp_path / "Hello.md"
    assert out.exists()
    assert "body" in out.read_text(encoding="utf-8")
    assert marked == ["p1"]  # 저장 후 Done 처리


def test_sync_dry_run_does_not_mark(monkeypatch, tmp_path):
    marked = []
    _wire_fakes(monkeypatch, _PAGE, _BLOCKS, marked)
    args = sync.build_arg_parser().parse_args(["--vault", str(tmp_path), "--dry-run"])
    sync.sync(args)
    assert (tmp_path / "Hello.md").exists()
    assert marked == []  # dry-run: Notion 상태 불변


def test_sync_no_pages_returns_early(monkeypatch, tmp_path):
    marked = []
    _wire_fakes(monkeypatch, None, _BLOCKS, marked)
    args = sync.build_arg_parser().parse_args(["--vault", str(tmp_path)])
    sync.sync(args)
    assert list(tmp_path.iterdir()) == []


def test_sync_missing_token_exits(monkeypatch, tmp_path):
    monkeypatch.delenv("NOTION_TOKEN", raising=False)
    monkeypatch.delenv("DATABASE_ID", raising=False)
    args = sync.build_arg_parser().parse_args(["--vault", str(tmp_path)])
    with pytest.raises(SystemExit):
        sync.sync(args)


def test_sync_reports_thumbnail_failures(monkeypatch, tmp_path, caplog):
    marked = []
    _wire_fakes(monkeypatch, _PAGE, _BLOCKS, marked)
    monkeypatch.setattr(sync, "extract_thumbnail_url", lambda p, t: "https://x/04.png")

    def boom(*a, **k):
        raise RuntimeError("이미지가 아닌 파일입니다")

    monkeypatch.setattr(sync, "download_thumbnail", boom)
    args = sync.build_arg_parser().parse_args(["--vault", str(tmp_path)])
    with caplog.at_level("WARNING", logger="nobsync"):
        sync.sync(args)
    summary = [r.getMessage() for r in caplog.records if "썸네일 실패" in r.getMessage()]
    assert summary and "Hello" in "\n".join(r.getMessage() for r in caplog.records)
