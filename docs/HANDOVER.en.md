# NobSync Project Handover Report (English)

> A document to help a successor developer understand the background, structure, and decisions of this project and continue development.
> Version at time of writing: right after the first public commit (`61c6b90`).

[한국어 버전 →](HANDOVER.ko.md) · [User Manual →](MANUAL.en.md)

---

## Table of Contents

1. [Project at a glance](#1-project-at-a-glance)
2. [Original intent and shifts in purpose (turning points)](#2-original-intent-and-shifts-in-purpose-turning-points)
3. [Overall architecture and module structure](#3-overall-architecture-and-module-structure)
4. [Data processing pipeline](#4-data-processing-pipeline)
5. [Feature implementation details](#5-feature-implementation-details)
6. [Notion property ↔ Hugo frontmatter mapping](#6-notion-property--hugo-frontmatter-mapping)
7. [Errors encountered and how they were solved](#7-errors-encountered-and-how-they-were-solved)
8. [Key design decisions and rationale](#8-key-design-decisions-and-rationale)
9. [Known limitations and future improvement ideas](#9-known-limitations-and-future-improvement-ideas)
10. [Dev environment, running, deployment](#10-dev-environment-running-deployment)

---

## 1. Project at a glance

**NobSync** is a CLI program that automatically converts and backs up articles written in a Notion database into Markdown for a **Hugo static website**.

- **Language/runtime**: Python 3.9+
- **Main dependencies**: `notion-client` (official SDK), `python-dotenv`, `requests`, `Pillow`
- **How to run**: `python sync.py` in the terminal (or the `nobsync` alias)
- **Input**: pages where `Obsidian_status = "Ready"` in the Notion database
- **Output**: `.md` files + `images/` (webp) in the Hugo `content/` folder
- **Repository**: https://github.com/ccumgol/notion-to-hugopost (MIT License)
- **Total code size**: ~1,100 lines (see module breakdown below)

> ⚠️ **A note on names**: the program is named "NobSync" (a remnant of Notion + Obsidian sync), the GitHub repo is "notion-to-hugopost", and the local dev folder is `NobSync`. The three-way naming stems from the purpose shifts described in [turning points](#2-original-intent-and-shifts-in-purpose-turning-points).

---

## 2. Original intent and shifts in purpose (turning points)

The direction of this project **changed twice significantly** during development. Traces remain throughout the code, so you must understand them.

### Turning point ① — Original plan: Notion → Obsidian backup

- **Original purpose**: back up Notion documents to an **Obsidian Vault** as Markdown.
- **Original trigger**: back up only pages whose **checkbox property** was checked.
- Traces: the status property's default name is still `Obsidian_status`, and the "Ob" in "NobSync" stands for Obsidian.

### Turning point ② — Trigger change: checkbox → 3-stage status (Select)

- A checkbox (true/false) couldn't distinguish "in progress / pending backup / done."
- Switched to an **`Obsidian_status` (Select) property** with three stages: `draft` / `Ready` / `Done`.
- Finalized the workflow: convert only `Ready` articles, and **automatically set them to `Done` on success** to prevent re-conversion. This is the core workflow today.
- The **Finder folder-selection dialog** was also added at this point (choose the destination each run).

### Turning point ③ — Final purpose: Hugo publishing only (most important)

- As the user began running a **Hugo (HugoPlate theme) blog**, the purpose fully shifted from "Obsidian backup" to "**publishing to a Hugo website**."
- This shift led to a **complete overhaul of the conversion rules for Hugo**:
  - YouTube/Vimeo → **Hugo shortcodes** (`{{< youtube >}}`)
  - Image captions → **Hugo figure shortcode**
  - **Removed** Obsidian wikilinks (`[[ ]]`) (unsupported in Hugo)
  - Excluded the Hugo-reserved key `path` from frontmatter
  - Mapped code language identifiers to Hugo (Chroma)-compatible ones
- **For the successor**: judge all future conversion rules by **"how does it render in Hugo."** Obsidian compatibility is no longer a goal.

---

## 3. Overall architecture and module structure

Split into 5 modules following the single-responsibility principle.

```
sync.py                    ← Main orchestrator (controls the whole flow)
└── src/
    ├── notion_fetcher.py  ← Notion API communication + page/property extraction
    ├── converter.py       ← Notion blocks → Hugo Markdown (largest, 450 lines)
    ├── image_downloader.py← Image download + webp conversion
    └── file_writer.py     ← Frontmatter generation + file saving + path sanitization
```

| Module | Lines | Key functions | Responsibility |
|--------|:-----:|---------------|----------------|
| `sync.py` | 173 | `sync()`, `load_config()`, `pick_vault_folder()` | Load config, pick folder, per-page loop, status update |
| `notion_fetcher.py` | 175 | `get_ready_pages()`, `get_page_blocks()`, `extract_page_metadata()`, `extract_subpath()`, `mark_page_done()` | Notion API calls and data normalization |
| `converter.py` | 450 | `blocks_to_markdown()`, `build_context()`, `_convert_block()` | Block tree → Markdown string |
| `image_downloader.py` | 162 | `download_thumbnail()`, `download_content_images()`, `_save_image()`, `_convert_to_webp()` | Image processing |
| `file_writer.py` | 133 | `build_frontmatter()`, `save_page()`, `sanitize_filename()`, `sanitize_subpath()` | Output file generation |

**Dependency direction**: `sync.py` composes the other 4. The 4 modules don't directly depend on each other (though `sync` passes `image_downloader`'s result to `converter.build_context`), making them easy to test and replace.

---

## 4. Data processing pipeline

The order performed by the `sync()` function ([sync.py](../sync.py)):

```
1. load_config()          Load token/DB ID/property names from .env, validate required values
2. pick_vault_folder()    Pick destination folder via macOS Finder dialog
3. get_ready_pages()      Query pages with Obsidian_status='Ready' (with pagination)
4. Per-page loop:
   a. extract_page_metadata()   Extract title, date, author, tags, summary, etc.
   b. extract_subpath()         path property → subfolder path
   c. target_dir = selected folder + subpath
   d. extract_thumbnail_url() + download_thumbnail()   thumbnail → webp
   e. get_page_blocks()         Recursively fetch body blocks (including children)
   f. download_content_images() Body images → webp, detect thumbnail duplicates
   g. build_context() + blocks_to_markdown()   Blocks → Hugo Markdown
   h. save_page()               Frontmatter + body → .md file
   i. mark_page_done()          Set Notion status to 'Done'
5. Print summary (N saved / N failed)
```

**Important design**: it computes `target_dir` (selected folder + `path` subpath) and **saves the md, thumbnail, and body images all in the same folder**. This keeps **relative paths** like `image: "images/..."` in the frontmatter always valid. (See [design decisions](#8-key-design-decisions-and-rationale) for why.)

---

## 5. Feature implementation details

### 5-1. Selective backup + automatic status transition

- `get_ready_pages()` queries the Notion API `databases.query` with a `select.equals = "Ready"` filter. It handles pagination (`has_more`/`next_cursor`).
- After each article is saved successfully, `mark_page_done()` updates the status to `Done` via `pages.update`.
- **Failed articles stay `Ready`** and are retried on the next run (exceptions are caught per-page so one article doesn't affect others).

### 5-2. Folder sorting (`path` property)

- `extract_subpath()` reads the `path` property value. Supports **multi-select / select / rich_text**.
  - For multi-select, it joins the selections in order with `/` to make a nested path (e.g. `class`, `computer-basic` → `class/computer-basic`).
- `sanitize_subpath()` sanitizes the path: blocks `..` (directory traversal), backslash→slash, removes empty segments.
- **Property name matching is case-insensitive** (see [error case ⑥](#7-errors-encountered-and-how-they-were-solved)).

### 5-3. Image processing + webp conversion

- Downloads both the thumbnail (`Thumbnail` files property) and body image blocks.
- **Notion S3 URLs are signed temporary links that expire over time.** So they must be downloaded locally.
- `_save_image()` converts PNG/JPG to **webp** (`Pillow`, quality 80, method 6). GIF (animation), SVG (vector), and webp are kept as-is.
- **Safety nets**:
  - If the webp result is larger than the original, keep the original (`_convert_to_webp` returns None).
  - If Pillow is missing or conversion fails, save the original.
  - If download fails, keep the original URL (prevents content loss).
- **Thumbnail deduplication**: if the first body image has the **same filename** as the thumbnail, it's removed from the body. (Uses the fact that when Notion uploads the same image separately for thumbnail and body, the S3 folders differ but the filename is the same. See [error case ④](#7-errors-encountered-and-how-they-were-solved).)

### 5-4. Block → Hugo Markdown conversion (`converter.py`)

`converter.py` is the most complex module. Core concepts:

- **`build_context(blocks, image_map)`**: before conversion, scans the whole document to pre-build a **heading anchor map** (for TOC/internal links) and an **image path map**. This `ctx` is passed to all conversion functions.
- **`blocks_to_markdown()`**: iterates the block list, converts each block, and joins them **with blank lines (`\n\n`) between blocks, and single newlines (`\n`) between adjacent list items of the same type**. (The key rule to prevent the merged-paragraph bug. [error case ③](#7-errors-encountered-and-how-they-were-solved))
- Supported blocks: headings (1–3), paragraph, lists (bullet/number/checkbox), toggle, **toggle heading**, quote, callout, code, table, divider, image, video, embed, bookmark, equation, TOC, columns, etc.

**Hugo-specific conversion (result of turning point ③):**

| Block | Result | Function |
|-------|--------|----------|
| YouTube/Vimeo video·embed | `{{< youtube ID >}}` / `{{< vimeo ID >}}` | `_embed_shortcode()` |
| Captioned image | `{{< figure src caption >}}` | `_image_markup()` |
| Uncaptioned image | `![image](path)` | `_image_markup()` |
| child_page | `**title**` (wikilink `[[ ]]` removed) | `_convert_block()` |
| Code block | ` ```lang ` (language identifier corrected) | `_hugo_code_lang()` |
| TOC | Anchor list of top-level (level 1) headings | `_convert_toc()` |

### 5-5. Frontmatter generation (`file_writer.py`)

- `build_frontmatter()` generates Hugo-compatible YAML.
- Fixed output: `title`, `date`, `author`, `lastmod`, `summary`+`description`, `tags`, `image`, `comments: false`, `notion_url`, `notion_id`.
- Other Notion properties (e.g. `Categories`) are appended automatically.
- **Excluded**: `Obsidian_status`, `Status` (internal management, `notion_fetcher._EXCLUDED_PROPERTIES`), and the **Hugo-reserved key `path`** (`file_writer._HUGO_RESERVED_KEYS`, to prevent build failure).
- YAML strings are quote-escaped via `_yaml_str()` (safe even if the title contains `"`).

---

## 6. Notion property ↔ Hugo frontmatter mapping

| Notion property | Type | → frontmatter / behavior |
|-----------------|------|--------------------------|
| `Title` | Title | `title`, filename |
| `Obsidian_status` | Select | Conversion trigger (`Ready`), set to `Done` on completion. **Excluded from frontmatter** |
| `Thumbnail` | Files | `image` (webp converted) |
| `path` | Multi-select/Text/Select | Subfolder sorting. **Excluded from frontmatter** (Hugo-reserved) |
| `Summary` | Rich text | `summary` + `description` |
| `tags` | Multi-select | `tags` |
| `Categories` | Multi-select | `Categories` (exposed as-is) |
| `생성 일시` (Created time) | Created time | `date` |
| `생성자` (Created by) | Created by | `author` |
| `Status` | Select | **Excluded from frontmatter** |

> `PATH_PROPERTY_NAME`, `STATUS_PROPERTY_NAME`, etc. can be renamed via `.env`, and `path` is matched case-insensitively.

---

## 7. Errors encountered and how they were solved

Recorded so the successor doesn't hit the same problems again.

### ① `str | None` type hint error on Python 3.9
- **Symptom**: `TypeError: unsupported operand type(s) for |: 'type' and 'NoneType'`
- **Cause**: the `X | Y` union syntax is Python 3.10+ only. The runtime is 3.9.
- **Fix**: add `from __future__ import annotations` at the top of each module. (Must stay in place.)

### ② Finder folder dialog hidden behind the screen
- **Symptom**: the tkinter `filedialog` appeared behind other windows / at the bottom and couldn't get focus (a chronic macOS issue).
- **Fix**: dropped tkinter and used the **macOS-native `osascript` `choose folder`**. Activating via `System Events` shows it centered and on top, and it's resizable. → `sync.py:pick_vault_folder()`

### ③ Multiple text blocks merged into one paragraph
- **Symptom**: separate paragraphs rendered as one.
- **Cause**: blocks joined with `\n` (single newline). In Markdown a single newline is the same paragraph.
- **Fix**: separate blocks with `\n\n` (blank line). But join adjacent list items of the same type with `\n` to keep tight lists. → `converter._join_blocks()`

### ④ Thumbnail shown 2–3 times
- **Symptom**: the same image appeared multiple times at the top of the article.
- **Cause**: (1) the theme renders the frontmatter `image` + (2) a `![thumbnail]` injected into the body + (3) an actual image block the user placed in the body = up to 3 times.
- **Fix**:
  - Removed the `![thumbnail]` body injection → thumbnail only in frontmatter.
  - Body images with the **same filename as the thumbnail** are auto-removed (`download_content_images` maps to `None`).

### ⑤ Toggle (heading) content disappears entirely
- **Symptom**: "only the toggle title shows large, and the inner content is gone."
- **Cause**: this is not a regular toggle but a **toggle heading** (heading + `is_toggleable`). The heading handler didn't render children, so content was lost.
- **Fix**: when converting a heading, render its children as body content after the heading. → the heading branch of `converter._convert_block()`.

### ⑥ `path` case mismatch → Hugo build failure (double fault)
- **Symptom**: (1) folder sorting didn't work and (2) the Hugo build failed entirely.
- **Cause**: the user's property name was lowercase `path` but the code default was `Path`. Due to the case mismatch: ① path extraction failed (no sorting), ② the `path` property wasn't removed so `path:` leaked into the frontmatter → **`path` is reserved front matter in Hugo v0.144+, breaking the build**.
- **Fix (triple defense)**:
  1. `extract_subpath()` — case-insensitive property name matching.
  2. `sync.py` — case-insensitive removal of the path property from frontmatter.
  3. `file_writer._HUGO_RESERVED_KEYS = {"path"}` — never output the `path` key via any route (safety net).
- **Lesson**: always watch for collisions between Hugo-reserved front matter keys (`path`, `slug`, `type`, etc.) and Notion property names.

### ⑦ Code block `plain text` breaks in Hugo
- **Symptom**: code highlighting failed or rendered oddly.
- **Cause**: Notion's language identifier `plain text` (contains a space) isn't recognized by Hugo's Chroma highlighter.
- **Fix**: map via `_hugo_code_lang()` + `_LANG_MAP` (`plain text`→empty, `c++`→`cpp`, etc.). Identifiers with spaces become plain code blocks.

### ⑧ Table not rendering as a table
- **Cause**: without a column header, the Markdown table lacked the required `|---|` separator row, so it wasn't recognized as a table. Cell `|` also broke the structure.
- **Fix**: always insert the separator row regardless of header, escape `|` in cells, convert newlines to `<br>`, and pad cell counts per row. → `converter._convert_table()`

---

## 8. Key design decisions and rationale

| Decision | Rationale |
|----------|-----------|
| **Status-based workflow (Ready/Done)** | Manages a 3-stage state (writing/pending/done) a checkbox can't express, and prevents re-conversion via automatic `Done` transition |
| **Local image download + webp** | Solves Notion S3 URL expiry + reduces Hugo site size (measured 66–96%) |
| **md and images/ in the same folder** | So **relative paths** in frontmatter/body stay valid regardless of folder sorting (`path`) |
| **Obsidian → Hugo shift** | The user began running a Hugo blog, making publishing the real purpose (turning point ③) |
| **Hard-exclude Hugo reserved keys** | Simply removing the property risks recurrence → permanently block `path` at the output stage |
| **`.env` property names + case-insensitive** | Flexibility so it works even when users have different Notion property names |
| **Per-page exception handling** | So one article's error doesn't stop the whole batch |

---

## 9. Known limitations and future improvement ideas

**Current limitations:**
- **Shared image folder**: multiple articles share one folder's `images/`. It's not Hugo's **page bundle** (a separate folder per article) approach. Since filenames are title-based, different articles with the same title could overwrite each other's images.
- **Equations (`$$ $$`)**: only output as-is; rendering depends on the theme's KaTeX/MathJax setup.
- **Attachments (file block), audio, PDF**: not downloaded like images, only linked (risk of Notion URL expiry).
- **Comment disabling**: it sets `comments: false`, but if the theme doesn't read this key, you must disable comments in the site-wide config separately.
- **No test code**: verification so far was done manually with throwaway scripts. There's a lot of room to introduce `pytest`.

**Improvement ideas (suggested priority):**
1. **Add automated tests** (`tests/`, pytest) — high priority since `converter.py`'s block conversion regressed often.
2. **Page bundle option** — a mode that saves each article in its own folder (`content/title/index.md` + images inside).
3. **Attachment download** — save file/pdf blocks locally too.
4. **Incremental sync log** — record which articles were converted and when.
5. **Auto-detect equations** — add `math: true` to frontmatter automatically when equations are present.

---

## 10. Dev environment, running, deployment

### Setup
```bash
git clone https://github.com/ccumgol/notion-to-hugopost.git
cd notion-to-hugopost
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env      # then enter your real token & DB ID in .env
```

### Run
```bash
.venv/bin/python3 sync.py       # or alias: nobsync
```

### Environment variables (`.env`)
`NOTION_TOKEN`, `DATABASE_ID` (required), `STATUS_PROPERTY_NAME`, `THUMBNAIL_PROPERTY_NAME`, `PATH_PROPERTY_NAME`, `WEBP_QUALITY`. See the table in [MANUAL.en.md](MANUAL.en.md).

### Verification tips
- Syntax check: `for f in sync.py src/*.py; do .venv/bin/python3 -c "import ast; ast.parse(open('$f').read())"; done`
- When verifying against real Notion data, use a script that writes to a temp folder (`tempfile.TemporaryDirectory`) and only prints results, instead of writing real files (this is how it was verified during development).

### Deployment/publishing
- The repo is already public on GitHub. `.gitignore` excludes `.env`, `.venv`, `.claude`.
- **Before every commit**, confirm `.env` is not staged (`git status`).

### ⚠️ Important: documentation-sync rule
This project has a rule: **"whenever a feature is added/changed, update both the Korean and English manuals (`docs/MANUAL.ko.md`, `docs/MANUAL.en.md`) together."** When conversion rules, `.env` settings, Notion properties, or the processing flow change, be sure to update the corresponding parts of both manuals. It's also good to update this handover report on major structural changes.
