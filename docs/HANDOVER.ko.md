# NobSync 프로젝트 인수인계 보고서 (한국어)

> 후임 개발자가 이 프로젝트의 배경·구조·의사결정을 이해하고 개발을 이어갈 수 있도록 정리한 문서입니다.
> 작성 시점 기준 버전: 최초 공개 커밋(`61c6b90`) 직후.

[English version →](HANDOVER.en.md) · [사용 설명서 →](MANUAL.ko.md)

---

## 목차

1. [프로젝트 한눈에 보기](#1-프로젝트-한눈에-보기)
2. [기획 의도와 목적의 변화 (변곡점)](#2-기획-의도와-목적의-변화-변곡점)
3. [전체 아키텍처와 모듈 구조](#3-전체-아키텍처와-모듈-구조)
4. [데이터 처리 파이프라인](#4-데이터-처리-파이프라인)
5. [기능별 구현 상세](#5-기능별-구현-상세)
6. [Notion 속성 ↔ Hugo frontmatter 매핑](#6-notion-속성--hugo-frontmatter-매핑)
7. [발생했던 에러와 해결 과정](#7-발생했던-에러와-해결-과정)
8. [주요 설계 결정과 이유](#8-주요-설계-결정과-이유)
9. [알려진 제약과 향후 개선 아이디어](#9-알려진-제약과-향후-개선-아이디어)
10. [개발 환경·실행·배포](#10-개발-환경실행배포)

---

## 1. 프로젝트 한눈에 보기

**NobSync**는 Notion 데이터베이스에 작성한 글을 **Hugo 정적 웹사이트**용 Markdown으로 자동 변환·백업하는 CLI 프로그램입니다.

- **언어/런타임**: Python 3.9+
- **주요 의존성**: `notion-client`(공식 SDK), `python-dotenv`, `requests`, `Pillow`
- **실행 방식**: 터미널에서 `python sync.py` (또는 alias `nobsync`)
- **입력**: Notion 데이터베이스에서 `Obsidian_status = "Ready"` 인 페이지
- **출력**: Hugo `content/` 폴더에 `.md` 파일 + `images/` (webp 이미지)
- **저장소**: https://github.com/ccumgol/notion-to-hugopost (MIT License)
- **전체 코드 규모**: 약 1,100줄 (아래 모듈 구성 참고)

> ⚠️ **이름에 대한 주의**: 프로그램 이름은 "NobSync"(Notion + Obsidian sync의 잔재)이고, GitHub 저장소 이름은 "notion-to-hugopost"입니다. 로컬 개발 폴더는 `NobSync`입니다. 이름이 세 갈래인 것은 아래 [변곡점](#2-기획-의도와-목적의-변화-변곡점)에서 설명하는 목적 변화 때문입니다.

---

## 2. 기획 의도와 목적의 변화 (변곡점)

이 프로젝트의 방향은 개발 도중 **두 번 크게 바뀌었습니다.** 코드 곳곳에 그 흔적이 남아 있으므로 반드시 이해하고 넘어가야 합니다.

### 변곡점 ① — 최초 기획: Notion → Obsidian 백업

- **원래 목적**: Notion에 작성한 문서를 **Obsidian Vault**에 Markdown으로 백업.
- **원래 트리거**: 데이터베이스의 **체크박스 속성**이 체크된 페이지만 백업.
- 이 흔적: 상태 속성의 기본 이름이 아직도 `Obsidian_status`이고, 프로그램 이름 "NobSync"의 "Ob"가 Obsidian입니다.

### 변곡점 ② — 트리거 변경: 체크박스 → 3단계 상태(Select)

- 체크박스(true/false)로는 "작업 중 / 백업 대기 / 백업 완료"를 구분하기 어려웠습니다.
- **`Obsidian_status`(Select) 속성**으로 바꾸고 `draft` / `Ready` / `Done` 3단계를 도입.
- `Ready`인 글만 변환하고, **성공 시 자동으로 `Done`으로 바꿔** 중복 변환을 막는 방식으로 확정. 이것이 지금의 핵심 워크플로우입니다.
- 이때 **Finder 폴더 선택 대화상자**도 추가되었습니다(매번 저장 위치를 고르도록).

### 변곡점 ③ — 최종 목적: Obsidian → Hugo 게시 전용 (가장 중요)

- 사용자가 **Hugo(HugoPlate 테마) 블로그**를 운영하게 되면서, 목적이 "Obsidian 백업"에서 "**Hugo 웹사이트 게시**"로 완전히 전환되었습니다.
- 이 전환으로 **변환 규칙 전체가 Hugo 기준으로 재정비**되었습니다:
  - 유튜브/비메오 → **Hugo shortcode** (`{{< youtube >}}`)
  - 이미지 캡션 → **Hugo figure shortcode**
  - Obsidian 위키링크(`[[ ]]`) **제거** (Hugo 미지원)
  - Hugo 예약어(`path`) frontmatter에서 제외
  - 코드 언어 식별자를 Hugo(Chroma) 호환으로 매핑
- **후임에게**: 앞으로의 모든 변환 규칙은 **"Hugo에서 어떻게 렌더링되는가"** 를 기준으로 판단하면 됩니다. Obsidian 호환성은 더 이상 목표가 아닙니다.

---

## 3. 전체 아키텍처와 모듈 구조

단일 책임 원칙에 따라 5개 모듈로 분리되어 있습니다.

```
sync.py                    ← 메인 오케스트레이터 (전체 흐름 제어)
└── src/
    ├── notion_fetcher.py  ← Notion API 통신 + 페이지/속성 데이터 추출
    ├── converter.py       ← Notion 블록 → Hugo Markdown 변환 (가장 큼, 450줄)
    ├── image_downloader.py← 이미지 다운로드 + webp 변환
    └── file_writer.py     ← frontmatter 생성 + 파일 저장 + 경로 안전화
```

| 모듈 | 라인 수 | 핵심 함수 | 책임 |
|------|:------:|----------|------|
| `sync.py` | 173 | `sync()`, `load_config()`, `pick_vault_folder()` | 설정 로드, 폴더 선택, 페이지별 처리 루프, 상태 업데이트 |
| `notion_fetcher.py` | 175 | `get_ready_pages()`, `get_page_blocks()`, `extract_page_metadata()`, `extract_subpath()`, `mark_page_done()` | Notion API 호출과 데이터 정규화 |
| `converter.py` | 450 | `blocks_to_markdown()`, `build_context()`, `_convert_block()` | 블록 트리 → Markdown 문자열 |
| `image_downloader.py` | 162 | `download_thumbnail()`, `download_content_images()`, `_save_image()`, `_convert_to_webp()` | 이미지 처리 |
| `file_writer.py` | 133 | `build_frontmatter()`, `save_page()`, `sanitize_filename()`, `sanitize_subpath()` | 출력 파일 생성 |

**의존 방향**: `sync.py`가 나머지 4개를 조합합니다. 4개 모듈은 서로 직접 의존하지 않아(단, `sync`가 `converter.build_context`에 `image_downloader`의 결과를 넘김) 테스트와 교체가 쉽습니다.

---

## 4. 데이터 처리 파이프라인

`sync()` 함수([sync.py](../sync.py))가 수행하는 순서입니다:

```
1. load_config()          .env에서 토큰·DB ID·속성 이름 로드, 필수값 검증
2. pick_vault_folder()    macOS Finder 대화상자로 저장 폴더 선택
3. get_ready_pages()      DB에서 Obsidian_status='Ready' 페이지 쿼리 (페이지네이션)
4. 페이지별 루프:
   a. extract_page_metadata()   제목·날짜·작성자·태그·요약 등 추출
   b. extract_subpath()         path 속성 → 하위 폴더 경로
   c. target_dir = 선택폴더 + 하위경로
   d. extract_thumbnail_url() + download_thumbnail()   썸네일 → webp
   e. get_page_blocks()         본문 블록 재귀 조회 (children 포함)
   f. download_content_images() 본문 이미지 → webp, 썸네일 중복 감지
   g. build_context() + blocks_to_markdown()   블록 → Hugo Markdown
   h. save_page()               frontmatter + 본문 → .md 파일 저장
   i. mark_page_done()          Notion 상태를 'Done'으로 변경
5. 요약 출력 (저장 N개 / 실패 N개)
```

**중요한 설계**: `target_dir`(선택 폴더 + `path` 하위경로)을 계산해서 **md·썸네일·본문 이미지를 모두 같은 폴더에 저장**합니다. 그래서 frontmatter의 `image: "images/..."` 같은 **상대 경로가 항상 유효**합니다. (자세한 이유는 [설계 결정](#8-주요-설계-결정과-이유) 참고)

---

## 5. 기능별 구현 상세

### 5-1. 선택적 백업 + 자동 상태 전환

- `get_ready_pages()`는 Notion API `databases.query`에 `select.equals = "Ready"` 필터를 걸어 조회합니다. 페이지네이션(`has_more`/`next_cursor`)을 처리합니다.
- 각 글을 성공적으로 저장한 뒤 `mark_page_done()`이 `pages.update`로 상태를 `Done`으로 바꿉니다.
- **실패한 글은 `Ready`로 남아** 다음 실행 때 재시도됩니다 (예외를 페이지 단위로 잡아 다른 글에 영향을 주지 않음).

### 5-2. 폴더 분류 (`path` 속성)

- `extract_subpath()`가 `path` 속성값을 읽습니다. **multi-select / select / rich_text** 3가지 타입 지원.
  - multi-select면 선택 순서대로 `/`로 이어 중첩 경로로 만듭니다 (예: `class`, `computer-basic` → `class/computer-basic`).
- `sanitize_subpath()`가 경로를 안전화합니다: `..`(디렉토리 탈출) 차단, 백슬래시→슬래시, 빈 세그먼트 제거.
- **속성 이름은 대소문자 무관 매칭** (아래 [에러 사례 ⑥](#7-발생했던-에러와-해결-과정) 참고).

### 5-3. 이미지 처리 + webp 변환

- 썸네일(`Thumbnail` files 속성)과 본문 image 블록을 모두 다운로드합니다.
- **Notion S3 URL은 서명된 임시 링크라 시간이 지나면 만료**됩니다. 그래서 반드시 로컬로 다운로드해야 합니다.
- `_save_image()`가 PNG/JPG를 **webp로 변환**(`Pillow`, quality 80, method 6). GIF(애니메이션)·SVG(벡터)·webp는 원본 유지.
- **안전장치들**:
  - webp 결과가 원본보다 크면 원본 유지 (`_convert_to_webp` 반환 None).
  - Pillow 미설치 또는 변환 실패 시 원본 저장.
  - 다운로드 실패 시 원본 URL 유지 (콘텐츠 유실 방지).
- **썸네일 중복 제거**: 본문 첫 이미지가 썸네일과 **같은 파일명**이면 본문에서 제거합니다. (Notion이 같은 그림을 썸네일용·본문용으로 각각 업로드하면 S3 폴더는 달라도 파일명은 같다는 점을 이용. [에러 사례 ④](#7-발생했던-에러와-해결-과정) 참고.)

### 5-4. 블록 → Hugo Markdown 변환 (`converter.py`)

`converter.py`는 가장 복잡한 모듈입니다. 핵심 개념:

- **`build_context(blocks, image_map)`**: 변환 전에 문서 전체를 훑어 **헤딩 앵커 맵**(목차·내부 링크용)과 **이미지 경로 맵**을 미리 만듭니다. 이 `ctx`를 모든 변환 함수에 전달합니다.
- **`blocks_to_markdown()`**: 블록 리스트를 순회하며 각 블록을 변환하고, **블록 사이는 빈 줄(`\n\n`)로, 인접한 같은 종류 리스트 항목끼리는 단일 줄바꿈(`\n`)으로** 연결합니다. (문단이 합쳐지는 버그를 막기 위한 핵심 규칙. [에러 사례 ③](#7-발생했던-에러와-해결-과정))
- 지원 블록: 제목(1~3), 문단, 목록(글머리/번호/체크박스), 토글, **토글 헤딩**, 인용, 콜아웃, 코드, 표, 구분선, 이미지, 비디오, 임베드, 북마크, 수식, 목차, 컬럼 등.

**Hugo 특화 변환 (변곡점 ③의 결과):**

| 블록 | 변환 결과 | 함수 |
|------|----------|------|
| 유튜브/비메오 video·embed | `{{< youtube ID >}}` / `{{< vimeo ID >}}` | `_embed_shortcode()` |
| 캡션 있는 이미지 | `{{< figure src caption >}}` | `_image_markup()` |
| 캡션 없는 이미지 | `![image](경로)` | `_image_markup()` |
| child_page | `**제목**` (위키링크 `[[ ]]` 제거) | `_convert_block()` |
| 코드 블록 | ` ```언어 ` (언어 식별자 보정) | `_hugo_code_lang()` |
| 목차 | 최상위(1단계) 헤딩 앵커 목록 | `_convert_toc()` |

### 5-5. frontmatter 생성 (`file_writer.py`)

- `build_frontmatter()`가 Hugo 호환 YAML을 생성합니다.
- 고정 출력: `title`, `date`, `author`, `lastmod`, `summary`+`description`, `tags`, `image`, `comments: false`, `notion_url`, `notion_id`.
- 그 외 Notion 속성(예: `Categories`)은 자동으로 뒤에 붙습니다.
- **제외 대상**: `Obsidian_status`, `Status`(내부 관리용, `notion_fetcher._EXCLUDED_PROPERTIES`), 그리고 **Hugo 예약어 `path`**(`file_writer._HUGO_RESERVED_KEYS`, 빌드 실패 방지).
- YAML 문자열은 `_yaml_str()`로 따옴표 이스케이프 처리 (제목에 `"`가 있어도 안전).

---

## 6. Notion 속성 ↔ Hugo frontmatter 매핑

| Notion 속성 | 타입 | → frontmatter / 동작 |
|------------|------|---------------------|
| `Title` | Title | `title`, 파일명 |
| `Obsidian_status` | Select | 변환 트리거(`Ready`), 완료 시 `Done`. **frontmatter 제외** |
| `Thumbnail` | Files | `image` (webp 변환) |
| `path` | Multi-select/Text/Select | 하위 폴더 분류. **frontmatter 제외** (Hugo 예약어) |
| `Summary` | Rich text | `summary` + `description` |
| `tags` | Multi-select | `tags` |
| `Categories` | Multi-select | `Categories` (그대로 노출) |
| `생성 일시` | Created time | `date` |
| `생성자` | Created by | `author` |
| `Status` | Select | **frontmatter 제외** |

> `PATH_PROPERTY_NAME`, `STATUS_PROPERTY_NAME` 등은 `.env`로 이름을 바꿀 수 있고, `path`는 대소문자 무관하게 매칭됩니다.

---

## 7. 발생했던 에러와 해결 과정

후임이 비슷한 문제를 다시 겪지 않도록, 실제로 발생했던 문제와 원인·해결을 기록합니다.

### ① Python 3.9에서 `str | None` 타입 힌트 오류
- **증상**: `TypeError: unsupported operand type(s) for |: 'type' and 'NoneType'`
- **원인**: `X | Y` 유니온 문법은 Python 3.10+ 전용. 실행 환경은 3.9.
- **해결**: 각 모듈 맨 위에 `from __future__ import annotations` 추가. (지금도 유지되어야 함)

### ② Finder 폴더 선택 대화상자가 화면 뒤에 숨음
- **증상**: tkinter `filedialog`가 다른 창 뒤/화면 하단에 뜨고 포커스를 못 받음 (macOS 고질적 문제).
- **해결**: tkinter를 버리고 **macOS 네이티브 `osascript`의 `choose folder`** 사용. `System Events`로 활성화해 화면 중앙 최상위에 표시, 크기 조절도 가능. → `sync.py:pick_vault_folder()`

### ③ 여러 텍스트 블록이 한 문단으로 합쳐짐
- **증상**: 별개 문단들이 이어 붙어 하나로 렌더링됨.
- **원인**: 블록을 `\n`(단일 줄바꿈)으로 연결. Markdown에서 단일 줄바꿈은 같은 문단.
- **해결**: 블록 사이를 `\n\n`(빈 줄)로 구분. 단, 인접한 같은 종류 리스트 항목은 `\n`으로 붙여 tight list 유지. → `converter._join_blocks()`

### ④ 썸네일이 2~3번 중복 표시
- **증상**: 글 상단에 같은 이미지가 여러 번.
- **원인**: (1) frontmatter `image`를 테마가 렌더링 + (2) 본문에 `![thumbnail]` 주입 + (3) 사용자가 본문에 넣은 실제 이미지 블록 = 최대 3번.
- **해결**:
  - 본문 `![thumbnail]` 주입 제거 → 썸네일은 frontmatter만.
  - 본문 이미지 중 **썸네일과 파일명이 같은 것**은 자동 제거 (`download_content_images`가 `None` 매핑).

### ⑤ 토글(헤딩)의 내용이 통째로 사라짐
- **증상**: "토글 제목만 크게 나오고 내부 내용이 사라짐."
- **원인**: 이는 일반 토글이 아니라 **토글 헤딩**(heading + `is_toggleable`). heading 처리부가 children을 렌더링하지 않아 내용 유실.
- **해결**: heading 변환 시 children을 헤딩 뒤 본문으로 펼쳐 렌더링. → `converter._convert_block()`의 heading 분기.

### ⑥ `path` 대소문자 불일치 → Hugo 빌드 실패 (이중 장애)
- **증상**: (1) 폴더 분류가 안 되고 (2) Hugo 빌드가 통째로 실패.
- **원인**: 사용자의 속성 이름은 소문자 `path`인데 코드 기본값은 `Path`. 대소문자 불일치로 ① 경로 추출 실패(분류 안 됨), ② `path` 속성이 제거되지 않아 frontmatter에 `path:` 노출 → **Hugo v0.144+에서 `path`는 예약 front matter라 빌드 실패**.
- **해결 (3중 방어)**:
  1. `extract_subpath()` — 속성 이름 대소문자 무관 매칭.
  2. `sync.py` — frontmatter에서 경로 속성 제거도 대소문자 무관.
  3. `file_writer._HUGO_RESERVED_KEYS = {"path"}` — 어떤 경로로든 `path` 키는 절대 출력 안 함 (안전망).
- **교훈**: Hugo 예약 front matter 키(`path`, `slug`, `type` 등)와 Notion 속성 이름이 겹치지 않는지 항상 주의.

### ⑦ 코드 블록 `plain text`가 Hugo에서 깨짐
- **증상**: 코드 하이라이팅이 안 되거나 렌더링 이상.
- **원인**: Notion의 언어 식별자 `plain text`(공백 포함)를 Hugo의 Chroma 하이라이터가 인식 못 함.
- **해결**: `_hugo_code_lang()` + `_LANG_MAP`으로 매핑 (`plain text`→빈 값, `c++`→`cpp` 등). 공백 든 식별자는 일반 코드블록으로 처리.

### ⑧ 표가 표로 렌더링되지 않음
- **원인**: 컬럼 헤더가 없으면 Markdown 표에 필수인 `|---|` 구분행이 없어 표로 인식 안 됨. 셀 안의 `|`도 구조를 깸.
- **해결**: 헤더 유무와 무관하게 구분행 자동 삽입, 셀 안 `|` 이스케이프, 줄바꿈→`<br>`, 행별 셀 개수 맞춤. → `converter._convert_table()`

---

## 8. 주요 설계 결정과 이유

| 결정 | 이유 |
|------|------|
| **상태 기반 워크플로우(Ready/Done)** | 체크박스로는 표현 못 하는 3단계(작성중/대기/완료)를 관리하고, 자동 `Done` 전환으로 중복 변환 방지 |
| **이미지를 로컬 다운로드 + webp** | Notion S3 URL 만료 문제 해결 + Hugo 사이트 용량 절감 (실측 66~96%) |
| **md와 images/를 같은 폴더에** | frontmatter·본문의 **상대 경로**가 폴더 분류(`path`)와 무관하게 항상 유효하도록 |
| **Obsidian → Hugo 전환** | 사용자가 Hugo 블로그를 운영하게 되어 게시가 실질 목적이 됨 (변곡점 ③) |
| **Hugo 예약어 하드 제외** | 단순 속성 제거만으로는 재발 위험 → 출력 단계에서 `path` 영구 차단 |
| **`.env`로 속성 이름 설정 + 대소문자 무관** | 사용자마다 Notion 속성 이름이 달라도 동작하도록 유연성 확보 |
| **페이지 단위 예외 처리** | 한 글의 오류가 전체 배치를 멈추지 않도록 |

---

## 9. 알려진 제약과 향후 개선 아이디어

**현재 제약:**
- **이미지 폴더 공유 방식**: 여러 글이 한 폴더의 `images/`를 공유합니다. Hugo의 **페이지 번들(글마다 독립 폴더)** 방식은 아닙니다. 파일명이 제목 기반이라 서로 다른 글이 같은 제목이면 이미지가 덮일 수 있습니다.
- **수식(`$$ $$`)**: 그대로 출력만 하며, 렌더링은 테마의 KaTeX/MathJax 설정에 의존합니다.
- **첨부 파일(file 블록)·오디오·PDF**: 이미지처럼 다운로드하지 않고 링크만 남깁니다 (Notion URL 만료 위험).
- **댓글 비활성화**: `comments: false`를 넣지만, 테마가 이 키를 읽지 않으면 사이트 전역 설정을 따로 꺼야 합니다.
- **테스트 코드 없음**: 지금까지 검증은 임시 스크립트로 수동 실행했습니다. `pytest` 도입 여지가 큽니다.

**개선 아이디어 (우선순위 제안):**
1. **자동화 테스트 추가** (`tests/`, pytest) — 특히 `converter.py`의 블록 변환은 회귀가 잦았으므로 우선순위 높음.
2. **페이지 번들 옵션** — 글마다 독립 폴더로 저장하는 모드 (`content/글제목/index.md` + 그 안 이미지).
3. **첨부 파일 다운로드** — file/pdf 블록도 로컬 저장.
4. **증분 동기화 로그** — 어떤 글을 언제 변환했는지 기록.
5. **수식 자동 감지** — 수식이 있으면 frontmatter에 `math: true` 자동 추가.

---

## 10. 개발 환경·실행·배포

### 환경 구성
```bash
git clone https://github.com/ccumgol/notion-to-hugopost.git
cd notion-to-hugopost
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env      # 그리고 .env에 실제 토큰·DB ID 입력
```

### 실행
```bash
.venv/bin/python3 sync.py       # 또는 alias: nobsync
```

### 환경 변수 (`.env`)
`NOTION_TOKEN`, `DATABASE_ID`(필수), `STATUS_PROPERTY_NAME`, `THUMBNAIL_PROPERTY_NAME`, `PATH_PROPERTY_NAME`, `WEBP_QUALITY`. 자세한 표는 [MANUAL.ko.md](MANUAL.ko.md) 참고.

### 검증 팁
- 구문 검사: `for f in sync.py src/*.py; do .venv/bin/python3 -c "import ast; ast.parse(open('$f').read())"; done`
- 실제 Notion 데이터로 확인할 때는 파일을 쓰지 말고 임시 폴더(`tempfile.TemporaryDirectory`)에 저장해 결과만 출력하는 스크립트를 쓰면 안전합니다 (개발 중 이 방식으로 검증했습니다).

### 배포/공개
- 저장소는 이미 GitHub에 공개되어 있습니다. `.gitignore`가 `.env`·`.venv`·`.claude`를 제외합니다.
- **커밋 전 반드시** `.env`가 스테이징되지 않는지 확인하세요 (`git status`).

### ⚠️ 중요: 문서 동기화 규칙
이 프로젝트에는 **"기능을 추가/변경하면 한국어·영문 매뉴얼(`docs/MANUAL.ko.md`, `docs/MANUAL.en.md`)을 함께 갱신한다"** 는 규칙이 있습니다. 변환 규칙·`.env` 설정·Notion 속성·처리 흐름이 바뀌면 두 매뉴얼의 해당 부분을 반드시 같이 수정하세요. 이 인수인계 보고서도 큰 구조 변경 시 갱신하는 것이 좋습니다.
