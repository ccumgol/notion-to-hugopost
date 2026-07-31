# NobSync 사용 설명서 (한국어)

> Notion 데이터베이스의 글을 **Hugo 정적 웹사이트**용 Markdown으로 자동 변환·백업하는 프로그램입니다.

[English manual →](MANUAL.en.md)

---

## 1. 이 프로그램은 무엇을 하나요?

Notion에 글을 쓰고 특정 상태로 표시해 두면, `nobsync` 명령 한 번으로 그 글들을 Hugo 블로그에 바로 올릴 수 있는 Markdown 파일(`.md`)로 변환해 줍니다.

처리 과정을 한눈에 보면:

```
Notion 데이터베이스
   │   (Obsidian_status = "Ready" 인 글만 선택)
   ▼
NobSync 실행 (nobsync)
   │   ① 저장 폴더 선택 (Finder 창)
   │   ② 글 내용을 Hugo Markdown으로 변환
   │   ③ 썸네일·본문 이미지 다운로드 + webp 압축
   │   ④ 경로 속성에 따라 하위 폴더로 분류 저장
   ▼
Hugo content 폴더 (.md 파일 + images/)
   │   (변환 완료된 글은 Notion에서 자동으로 "Done" 으로 변경)
   ▼
Hugo 빌드 → 웹사이트 게시
```

### 주요 기능

| 기능 | 설명 |
|------|------|
| **선택적 백업** | `Obsidian_status` 속성이 `Ready`인 글만 변환합니다 |
| **자동 상태 변경** | 변환에 성공하면 해당 글을 `Done`으로 바꿔 중복 변환을 막습니다 |
| **폴더 분류** | `path` 속성값에 따라 선택한 폴더 아래 하위 폴더로 자동 정리합니다 |
| **이미지 최적화** | PNG/JPG를 **webp로 변환**해 용량을 크게 줄입니다 (보통 60~90% 절감) |
| **Hugo 전용 변환** | 유튜브 임베드, 이미지 캡션, 코드 블록 등을 Hugo 문법으로 변환합니다 |
| **메타데이터 자동 생성** | 제목·작성일·작성자·태그·요약 등을 Hugo frontmatter로 만듭니다 |

---

## 2. 처음 설치하기

### 준비물

- **Python 3.9 이상** (macOS에는 기본 설치되어 있습니다)
- **Notion 계정**과 글이 들어 있는 데이터베이스
- **Hugo로 운영 중인 웹사이트** (저장 대상 폴더)

### 설치 단계

```bash
# 1) 프로젝트를 내려받고 폴더로 이동 (경로는 본인 환경에 맞게)
git clone https://github.com/ccumgol/notion-to-hugopost.git
cd notion-to-hugopost

# 2) 가상환경 만들기 (한 번만)
python3 -m venv .venv

# 3) 필요한 라이브러리 설치
.venv/bin/pip install -r requirements.txt
```

---

## 3. Notion 연결 설정

### 3-1. Notion API 토큰 발급

1. [notion.so/my-integrations](https://www.notion.so/my-integrations) 접속
2. **New integration** 클릭 → 이름 입력 → 저장
3. **Internal Integration Token** 복사 (이것이 `NOTION_TOKEN`입니다)
4. **Capabilities** 탭에서 **Read content** 와 **Read user information** 을 켭니다
   - (작성자 이름을 가져오려면 user information 권한이 필요합니다)

### 3-2. 데이터베이스에 Integration 연결

1. Notion에서 사용할 데이터베이스 페이지를 엽니다
2. 우측 상단 `···` → **Connections(연결)** → 방금 만든 Integration을 추가합니다

### 3-3. 데이터베이스 ID 확인

데이터베이스 URL에서 32자리 ID를 복사합니다:

```
https://www.notion.so/workspace/  abc123def456...   ?v=...
                                  └─ 이 32자리가 DATABASE_ID ─┘
```

### 3-4. `.env` 파일 만들기

프로젝트 폴더에 `.env` 파일을 만들고 아래 내용을 채웁니다:

```bash
NOTION_TOKEN=secret_여기에_토큰_붙여넣기
DATABASE_ID=여기에_데이터베이스_ID_붙여넣기
STATUS_PROPERTY_NAME=Obsidian_status
THUMBNAIL_PROPERTY_NAME=Thumbnail
PATH_PROPERTY_NAME=path
```

> 💡 `.env` 파일에는 비밀 토큰이 들어 있으니 절대 외부에 공유하거나 Git에 올리지 마세요.

---

## 4. Notion 데이터베이스 속성 설정

NobSync는 아래 속성들을 읽어서 글을 변환합니다. 속성 이름과 타입을 맞춰 주세요.

| 속성 이름 | 타입 | 역할 | 필수 |
|----------|------|------|:---:|
| `Title` | 제목(Title) | 글 제목 → 파일명, frontmatter `title` | ✅ |
| `Obsidian_status` | 선택(Select) | `draft` / `Ready` / `Done` 중 하나. `Ready`만 변환 대상 | ✅ |
| `Thumbnail` | 파일(Files) | 대표 이미지 → frontmatter `image` (글목록 썸네일) | 선택 |
| `path` | 다중 선택 / 텍스트 / 선택 | 저장할 하위 폴더 경로 (예: `blog`, `class`) | 선택 |
| `Summary` | 텍스트(Rich text) | 글 요약 → frontmatter `summary` + `description` | 선택 |
| `tags` | 다중 선택(Multi-select) | 태그 → frontmatter `tags` | 선택 |
| `Categories` | 다중 선택(Multi-select) | 분류 → frontmatter `Categories` | 선택 |
| `생성 일시` | 생성 일시(Created time) | 발행일 → frontmatter `date` | 선택 |
| `생성자` | 생성자(Created by) | 작성자 → frontmatter `author` | 선택 |

> ⚠️ `Obsidian_status`, `Status` 속성은 내부 관리용이라 frontmatter에 **포함되지 않습니다**.
> `path` 속성도 Hugo 빌드 충돌을 막기 위해 frontmatter에 노출되지 않습니다.

### 폴더 분류(`path`) 사용법

`path` 속성을 **다중 선택**으로 만들고 태그를 순서대로 고르면, 그 순서대로 하위 폴더가 만들어집니다.

| `path` 속성값 | 저장 위치 (선택 폴더가 `content`일 때) |
|--------------|--------------------------------------|
| `blog` | `content/blog/글제목.md` |
| `class`, `computer-basic` | `content/class/computer-basic/글제목.md` |
| (비어 있음) | `content/글제목.md` |

---

## 5. 사용하기

### 글 쓰고 백업하는 흐름

1. **Notion에서 글 작성** — 데이터베이스에 새 페이지를 만들고 내용을 씁니다
2. **속성 채우기** — `Thumbnail`, `Summary`, `tags`, `path` 등을 입력합니다
3. **상태를 `Ready`로 변경** — `Obsidian_status`를 `Ready`로 바꿉니다
4. **실행**:

```bash
nobsync
```

> `nobsync`는 직접 등록하는 단축 명령(alias)입니다. 등록하지 않았다면 프로젝트 폴더에서 아래로 실행하세요:
> ```bash
> .venv/bin/python3 sync.py
> ```
> 어디서나 `nobsync` 한 단어로 실행하고 싶다면 `~/.zshrc`에 alias를 추가하세요 (`<프로젝트경로>`는 본인 경로로):
> ```bash
> alias nobsync='cd <프로젝트경로>/notion-to-hugopost && .venv/bin/python3 sync.py'
> ```

5. **저장 폴더 지정** — Hugo의 `content` 폴더(또는 원하는 하위 폴더)를 지정합니다
   - **macOS**: 인자 없이 실행하면 Finder 선택 창이 뜹니다
   - **모든 OS**: `--vault <경로>` 인자 또는 `VAULT_PATH` 환경변수로 지정 (Linux·Windows·자동화 실행에 필요)
6. **완료** — 변환된 글이 저장되고, Notion의 해당 글은 자동으로 `Done`이 됩니다

### 실행 옵션 (CLI)

| 옵션 | 설명 |
|------|------|
| `--vault <경로>` | 저장할 Vault 폴더 경로 지정 (미지정 시 `VAULT_PATH` → macOS 선택 창 순) |
| `--dry-run` | 파일은 로컬에 저장하되 **Notion 상태를 `Done`으로 바꾸지 않는** 안전 미리보기 |
| `--limit N` | 최대 N개 페이지만 처리 (테스트/부분 실행용) |
| `-v`, `--verbose` | 상세 로그 + 실패 시 전체 스택트레이스 출력 |
| `-q`, `--quiet` | 경고·오류만 출력 |

```bash
# 예: 특정 폴더에 최대 5개만, 상태 변경 없이 미리 변환해 확인
.venv/bin/python3 sync.py --vault ~/my-blog/content --dry-run --limit 5
```

> 💡 처음 사용하거나 변환 결과가 걱정될 때는 `--dry-run`으로 먼저 확인하세요.
> Notion 원본 상태를 건드리지 않아 안전하며, 결과 `.md`를 눈으로 검토할 수 있습니다.

### 실행 결과 예시

```
[NobSync] 저장 경로: /Users/me/my-blog/content
[NobSync] 총 3개 페이지 발견. 변환 시작...

  처리 중: 리포지터리란 무엇인가
  분류 경로 → class/computer-basic
  썸네일 저장 → images/리포지터리란-무엇인가.webp
  본문 이미지 2개 저장
  저장 완료 → .../content/class/computer-basic/리포지터리란 무엇인가.md
  Notion 상태 업데이트 → Done

[완료] 저장: 3개 | 실패: 0개
```

---

## 6. 변환 규칙 (Notion → Hugo)

### 블록 변환

| Notion 블록 | Hugo Markdown 결과 |
|------------|-------------------|
| 제목 1/2/3 | `#`, `##`, `###` |
| 문단 | 일반 텍스트 (문단 사이 빈 줄로 구분) |
| 글머리 기호 목록 | `- 항목` |
| 번호 목록 | `1. 항목` |
| 할 일(체크박스) | `- [ ]` / `- [x]` |
| 토글 | 접이식 `<details>`/`<summary>` (기본 닫힘, 네이티브 ►/▼ 버튼). `TOGGLE_STYLE=expand`면 펼쳐서 렌더링 |
| 토글 제목(heading) | 제목 + 펼쳐진 내용 (목차·앵커 유지를 위해 항상 펼침) |
| 인용 | `> 인용문` |
| 콜아웃 | `> 💡 내용` |
| 코드 | ` ```언어 ` 코드 블록 (언어 식별자 자동 보정) |
| 표 | Markdown 표 (헤더 구분선 자동) |
| 구분선 | `---` |
| 이미지 | webp 변환 후 `![]()` 또는 캡션 있으면 `{{< figure >}}` |
| **유튜브/비메오** | **`{{< youtube ID >}}` / `{{< vimeo ID >}}` (Hugo shortcode)** |
| 북마크/링크 미리보기 | `[제목](URL)` |
| 목차 | 최상위(1단계) 제목들의 앵커 링크 목록 |
| 수식 | `$$ ... $$` (테마에 KaTeX 설정 필요) |

### frontmatter 예시

변환된 `.md` 파일의 맨 위에는 아래와 같은 메타데이터가 자동 생성됩니다:

```yaml
---
title: "리포지터리란 무엇인가"
date: 2026-06-17T04:13:00.000Z
author: "Gihyun Park"
lastmod: 2026-06-17
summary: "리포지터리는 코드와 파일을 보관하는 저장소이다."
description: "리포지터리는 코드와 파일을 보관하는 저장소이다."
tags: ["잎새 35호"]
image: "images/리포지터리란-무엇인가.webp"
comments: false
notion_url: https://www.notion.so/...
notion_id: 382091c2-...
Categories: ["컴퓨터 기초"]
---
```

### 이미지 처리

- 본문·썸네일의 PNG/JPG는 **webp로 자동 변환**되어 `images/` 폴더에 저장됩니다
- 만료되는 Notion 임시 링크(amazonaws) 대신 **로컬 파일**로 저장되어 안전합니다
- **썸네일과 같은 이미지가 본문 맨 위에 중복**되면 본문에서 자동 제거됩니다
- GIF·SVG는 변환하지 않고 원본을 유지합니다
- webp 변환 결과가 원본보다 크면 원본을 유지합니다
- **보안**: 외부 이미지 URL은 내부망 접근(SSRF)을 막기 위해 검증하고, `MAX_IMAGE_MB`를 초과하는 이미지나 이미지가 아닌 응답은 거부합니다

---

## 7. 설정 항목 (`.env`)

| 변수 | 기본값 | 설명 |
|------|--------|------|
| `NOTION_TOKEN` | (필수) | Notion API 토큰 |
| `DATABASE_ID` | (필수) | 대상 데이터베이스 ID |
| `STATUS_PROPERTY_NAME` | `Obsidian_status` | 상태 속성 이름 |
| `THUMBNAIL_PROPERTY_NAME` | `Thumbnail` | 썸네일 속성 이름 |
| `PATH_PROPERTY_NAME` | `Path` | 폴더 분류 속성 이름 (대소문자 무관) |
| `VAULT_PATH` | (없음) | 저장 폴더 경로. `--vault` 인자가 없을 때 사용 (자동화·비 macOS 실행에 유용) |
| `WEBP_QUALITY` | `80` | webp 압축 품질 (1~100, 낮을수록 용량↓ 품질↓). 범위를 벗어나면 자동 보정 |
| `MAX_IMAGE_MB` | `25` | 다운로드 허용 최대 이미지 크기(MB). 초과 이미지는 거부해 메모리 고갈 방지 |
| `TOGGLE_STYLE` | `details` | 토글 변환 방식. `details`=접이식(닫힘), `expand`=펼쳐서 렌더링 |

> ⚠️ **토글 접이식(`<details>`)을 쓰려면** Hugo 설정에서 HTML 렌더링을 허용해야 합니다.
> `hugo.toml`(또는 `config.toml`)에 아래를 추가하세요. 없으면 `<details>` 태그가 그대로 글자로 보입니다.
> ```toml
> [markup.goldmark.renderer]
>   unsafe = true
> ```

### 토글 버튼 모양 다듬기 (선택)

`<details>`는 브라우저 기본 삼각형 버튼(닫힘 ▶ / 열림 ▼)으로 열림·닫힘을 표시합니다.
정확히 `►` 글리프로 바꾸고 싶으면 Hugo 테마의 CSS에 아래를 추가하세요:

```css
details > summary {
  list-style: none;      /* 기본 마커 제거 */
  cursor: pointer;
}
details > summary::-webkit-details-marker { display: none; }  /* Safari/Chrome 기본 마커 제거 */
details > summary::before { content: "► "; }   /* 닫힘 상태 */
details[open] > summary::before { content: "▼ "; }  /* 열림 상태 */
```

---

## 8. 자주 묻는 질문 / 문제 해결

**Q. 글목록에 태그/요약이 안 나와요.**
해당 글의 `tags`/`Summary` 속성이 비어 있는지 확인하세요. 값이 있어야 frontmatter에 출력됩니다.

**Q. 작성자(author)가 비어 있어요.**
Notion Integration의 **Capabilities → Read user information** 권한을 켜야 작성자 이름을 가져올 수 있습니다.

**Q. 이미 `Done`이 된 글을 다시 변환하고 싶어요.**
Notion에서 그 글의 `Obsidian_status`를 다시 `Ready`로 바꾸고 `nobsync`를 실행하세요.

**Q. Hugo 빌드가 실패해요.**
`path` 같은 Hugo 예약어가 frontmatter에 들어가면 빌드가 깨집니다. 최신 버전의 NobSync는 이를 자동으로 제외합니다. 그래도 문제가 있으면 `.md` 파일의 frontmatter를 확인하세요.

**Q. 저장 폴더 선택 창이 안 보여요.**
다른 창 뒤에 숨었을 수 있습니다. macOS 네이티브 창이라 화면 중앙에 뜨며, 모서리를 드래그해 크기를 조절할 수 있습니다.
macOS가 아니거나 창을 쓰고 싶지 않으면 `--vault` 인자나 `VAULT_PATH` 환경변수로 경로를 지정하세요.

**Q. 제목이 같은 글이 여러 개예요. 서로 덮어쓰나요?**
아니요. 같은 폴더에 제목이 같은 **다른** 글이 있으면 파일명 뒤에 `notion_id` 일부가 붙어 충돌을 피합니다.
반대로 **같은** 글을 다시 변환하면 기존 파일을 그대로 업데이트(덮어쓰기)합니다.

**Q. Notion 요청이 많으면 실패하나요?**
많은 페이지·이미지를 한 번에 처리하면 Notion이 일시적으로 요청을 제한(429)할 수 있습니다.
NobSync는 이런 일시적 오류를 자동으로 지수 백오프 재시도하므로 대부분 스스로 회복합니다.

---

## 9. 폴더 구조

```
NobSync/
├── .env                    # 개인 설정 (직접 만듦, 공유 금지)
├── .env.example            # 설정 예시
├── requirements.txt        # 실행에 필요한 라이브러리
├── requirements-dev.txt    # 개발/테스트 의존성 (pytest 등)
├── pyproject.toml          # 패키징·pytest 설정
├── sync.py                 # 메인 실행 파일 (CLI)
├── conftest.py             # pytest 경로 설정
├── docs/
│   ├── MANUAL.ko.md        # 한국어 설명서 (이 문서)
│   └── MANUAL.en.md        # 영문 설명서
├── src/
│   ├── notion_fetcher.py   # Notion API 통신·데이터 추출·재시도
│   ├── converter.py        # 블록 → Hugo Markdown 변환
│   ├── image_downloader.py # 이미지 다운로드·webp 변환·보안 검증
│   └── file_writer.py      # frontmatter 생성·파일 저장
└── tests/                  # pytest 테스트 (커버리지 85%)
```

### 개발자용: 테스트 실행

```bash
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python3 -m pytest                       # 전체 테스트
.venv/bin/python3 -m pytest --cov=src --cov=sync  # 커버리지 포함
```
