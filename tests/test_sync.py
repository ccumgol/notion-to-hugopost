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
