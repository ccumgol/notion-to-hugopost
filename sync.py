"""Notion → Obsidian 동기화 메인 스크립트."""
from __future__ import annotations

import argparse
import logging
import os
import subprocess
import sys

from dotenv import load_dotenv
from notion_client import Client

from src.notion_fetcher import (
    get_ready_pages,
    get_page_blocks,
    extract_page_metadata,
    extract_subpath,
    mark_page_done,
)
from src.converter import blocks_to_markdown, build_context
from src.file_writer import save_page, sanitize_filename, sanitize_subpath
from src.image_downloader import extract_thumbnail_url, download_thumbnail, download_content_images

load_dotenv()

logger = logging.getLogger("nobsync")


def setup_logging(verbose: bool = False, quiet: bool = False) -> None:
    """로그 레벨을 설정한다. --verbose=DEBUG, --quiet=WARNING, 기본=INFO."""
    if verbose:
        level = logging.DEBUG
    elif quiet:
        level = logging.WARNING
    else:
        level = logging.INFO
    logging.basicConfig(level=level, format="%(message)s")


def load_config() -> dict:
    """환경변수에서 설정을 로드한다."""
    token = os.environ.get("NOTION_TOKEN", "")
    database_id = os.environ.get("DATABASE_ID", "")
    status_property = os.environ.get("STATUS_PROPERTY_NAME", "Obsidian_status")
    thumbnail_property = os.environ.get("THUMBNAIL_PROPERTY_NAME", "Thumbnail")
    path_property = os.environ.get("PATH_PROPERTY_NAME", "Path")

    errors = []
    if not token:
        errors.append("NOTION_TOKEN이 설정되지 않았습니다.")
    if not database_id:
        errors.append("DATABASE_ID가 설정되지 않았습니다.")

    if errors:
        logger.error("[오류] .env 파일을 확인하세요:")
        for err in errors:
            logger.error("  - %s", err)
        sys.exit(1)

    return {
        "token": token,
        "database_id": database_id,
        "status_property": status_property,
        "thumbnail_property": thumbnail_property,
        "path_property": path_property,
    }


def pick_vault_folder() -> str:
    """macOS 네이티브 Finder 폴더 선택 대화창을 열어 저장 경로를 반환한다.

    osascript의 choose folder는 화면 중앙에 최상위로 표시되며 크기 조절이 가능하다.
    """
    script = (
        'tell application "System Events" to activate\n'
        'set chosenFolder to choose folder with prompt "Obsidian에 저장할 폴더를 선택하세요"\n'
        "return POSIX path of chosenFolder"
    )
    result = subprocess.run(
        ["osascript", "-e", script],
        capture_output=True,
        text=True,
    )

    # 사용자가 취소(-128) 했거나 오류가 난 경우
    if result.returncode != 0:
        logger.info("[취소] 폴더를 선택하지 않아 종료합니다.")
        sys.exit(0)

    vault_path = result.stdout.strip().rstrip("/")
    if not vault_path:
        logger.info("[취소] 폴더를 선택하지 않아 종료합니다.")
        sys.exit(0)

    return vault_path


def resolve_vault_path(
    cli_vault: str | None,
    env_vault: str | None,
    picker=None,
    platform: str = sys.platform,
) -> str:
    """저장할 Vault 경로를 결정한다.

    우선순위: --vault 인자 > VAULT_PATH 환경변수 > (macOS 한정) Finder 대화창.
    비 macOS 환경에서 경로가 없으면 명확한 오류로 종료해 자동화/서버 실행을 돕는다.
    """
    candidate = (cli_vault or env_vault or "").strip()
    if candidate:
        path = os.path.expanduser(candidate).rstrip("/")
        if not os.path.isdir(path):
            logger.error("[오류] Vault 경로가 존재하지 않거나 폴더가 아닙니다: %s", path)
            sys.exit(1)
        return path

    if platform == "darwin":
        logger.info("[NobSync] 저장 폴더 선택 창을 엽니다...")
        return (picker or pick_vault_folder)()

    logger.error("[오류] Vault 경로가 필요합니다.")
    logger.error("       --vault <경로> 인자를 주거나 VAULT_PATH 환경변수를 설정하세요.")
    logger.error("       (macOS에서는 인자 없이 실행하면 폴더 선택 창이 열립니다.)")
    sys.exit(1)


def build_arg_parser() -> argparse.ArgumentParser:
    """CLI 인자 파서를 생성한다."""
    parser = argparse.ArgumentParser(
        prog="nobsync",
        description="Notion 데이터베이스의 글을 Hugo용 Markdown으로 변환합니다.",
    )
    parser.add_argument(
        "--vault",
        default=None,
        help="저장할 Vault 폴더 경로 (미지정 시 VAULT_PATH 환경변수, macOS는 선택 창)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="파일은 로컬에 저장하되 Notion 상태를 Done으로 바꾸지 않는다(안전 미리보기)",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="처리할 페이지 최대 개수 (테스트/부분 실행용)",
    )
    verbosity = parser.add_mutually_exclusive_group()
    verbosity.add_argument(
        "-v", "--verbose", action="store_true",
        help="상세 로그 + 실패 시 전체 스택트레이스 출력",
    )
    verbosity.add_argument(
        "-q", "--quiet", action="store_true",
        help="경고/오류만 출력",
    )
    return parser


def sync(args: argparse.Namespace | None = None) -> None:
    if args is None:
        args = build_arg_parser().parse_args()

    setup_logging(verbose=args.verbose, quiet=args.quiet)

    config = load_config()

    vault_path = resolve_vault_path(args.vault, os.environ.get("VAULT_PATH"))
    logger.info("[NobSync] 저장 경로: %s", vault_path)
    if args.dry_run:
        logger.info("[NobSync] --dry-run: Notion 상태는 변경하지 않습니다.")

    client = Client(auth=config["token"])

    logger.info(
        "[NobSync] 데이터베이스 조회 중... (상태: Ready, 속성: %s)",
        config["status_property"],
    )

    try:
        pages = get_ready_pages(client, config["database_id"], config["status_property"])
    except Exception as e:
        logger.error("[오류] Notion API 호출 실패: %s", e)
        if args.verbose:
            logger.exception("상세:")
        sys.exit(1)

    if not pages:
        logger.info("[완료] 'Ready' 상태인 페이지가 없습니다.")
        return

    if args.limit is not None and args.limit >= 0:
        pages = pages[: args.limit]

    logger.info("[NobSync] 총 %d개 페이지 발견. 변환 시작...", len(pages))

    saved = 0
    failed = 0
    thumbnail_failed: list[str] = []  # 썸네일 없이 저장된 글 제목 (마지막에 모아서 알림)

    for page in pages:
        page_id = page["id"]
        title = "(제목 없음)"
        try:
            metadata = extract_page_metadata(page)
            title = metadata.get("title") or "Untitled"

            logger.info("  처리 중: %s", title)

            # 경로 속성값 → 선택한 폴더 아래 하위 폴더로 분류 저장
            subpath = sanitize_subpath(extract_subpath(page, config["path_property"]))
            # 경로 속성은 frontmatter에 노출하지 않는다 (대소문자 무관 제거)
            _path_lower = config["path_property"].lower()
            for _key in [k for k in metadata if k.lower() == _path_lower]:
                metadata.pop(_key, None)
            target_dir = os.path.join(vault_path, subpath) if subpath else vault_path
            if subpath:
                logger.info("  분류 경로 → %s", subpath)

            # 공백이 있으면 마크다운 이미지 링크가 깨지므로 하이픈으로 치환
            base_filename = sanitize_filename(title).replace(" ", "-")

            # 썸네일 다운로드 → frontmatter image
            thumbnail_url = extract_thumbnail_url(page, config["thumbnail_property"])
            if thumbnail_url:
                try:
                    image_rel_path = download_thumbnail(thumbnail_url, target_dir, base_filename)
                    metadata["image"] = image_rel_path
                    logger.info("  썸네일 저장 → %s", image_rel_path)
                except RuntimeError as e:
                    logger.warning("  [썸네일 경고] %s", e)
                    thumbnail_failed.append(title)

            blocks = get_page_blocks(client, page_id)

            # 본문 이미지 다운로드(썸네일과 동일한 그림은 제거) 후 변환
            image_map = download_content_images(blocks, target_dir, base_filename, thumbnail_url)
            n_saved = sum(1 for v in image_map.values() if v and v.startswith("images/"))
            n_skipped = sum(1 for v in image_map.values() if v is None)
            if n_saved:
                logger.info("  본문 이미지 %d개 저장", n_saved)
            if n_skipped:
                logger.info("  본문 내 썸네일 중복 이미지 %d개 제거", n_skipped)

            ctx = build_context(blocks, image_map)
            body_md = blocks_to_markdown(blocks, ctx=ctx)
            file_path = save_page(target_dir, metadata, body_md)
            logger.info("  저장 완료 → %s", file_path)

            # 저장 성공 후 Notion 상태를 Done으로 업데이트 (dry-run 시 건너뜀)
            if args.dry_run:
                logger.info("  [dry-run] Notion 상태 변경 건너뜀")
            else:
                mark_page_done(client, page_id, config["status_property"])
                logger.info("  Notion 상태 업데이트 → Done")
            saved += 1

        except Exception as e:
            logger.error("  [실패] %s: %s", title, e)
            if args.verbose:
                logger.exception("상세:")
            failed += 1

    logger.info("[완료] 저장: %d개 | 실패: %d개", saved, failed)
    if thumbnail_failed:
        logger.warning(
            "[썸네일 실패] %d개 글이 썸네일 없이 저장되었습니다. "
            "Notion에서 Thumbnail을 다시 올린 뒤 다시 동기화하세요:\n%s",
            len(thumbnail_failed),
            "\n".join(f"  - {t}" for t in thumbnail_failed),
        )
    logger.info("[경로] %s", vault_path)


if __name__ == "__main__":
    sync()
