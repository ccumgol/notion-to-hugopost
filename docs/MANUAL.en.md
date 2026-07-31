# NobSync User Manual (English)

> A tool that automatically converts and backs up Notion database articles into Markdown for a **Hugo static website**.

[한국어 설명서 →](MANUAL.ko.md)

---

## 1. What does this program do?

Write articles in Notion, mark them with a specific status, and a single `nobsync` command converts them into Markdown (`.md`) files ready to publish on your Hugo blog.

The flow at a glance:

```
Notion database
   │   (only articles where Obsidian_status = "Ready")
   ▼
Run NobSync (nobsync)
   │   ① Pick a destination folder (Finder dialog)
   │   ② Convert article content to Hugo Markdown
   │   ③ Download thumbnail & body images + compress to webp
   │   ④ Sort into subfolders based on the path property
   ▼
Hugo content folder (.md files + images/)
   │   (converted articles are automatically set to "Done" in Notion)
   ▼
Hugo build → website published
```

### Key features

| Feature | Description |
|---------|-------------|
| **Selective backup** | Only converts articles whose `Obsidian_status` is `Ready` |
| **Auto status update** | On success, sets the article to `Done` to prevent re-conversion |
| **Folder sorting** | Organizes files into subfolders based on the `path` property |
| **Image optimization** | Converts PNG/JPG to **webp**, greatly reducing size (typically 60–90%) |
| **Hugo-specific conversion** | Converts YouTube embeds, image captions, code blocks, etc. into Hugo syntax |
| **Auto metadata** | Generates Hugo frontmatter: title, date, author, tags, summary, etc. |

---

## 2. First-time installation

### Requirements

- **Python 3.9+** (pre-installed on macOS)
- **A Notion account** with a database containing your articles
- **A Hugo website** (the destination folder)

### Installation steps

```bash
# 1) Clone the project and enter the folder (adjust the path to your setup)
git clone https://github.com/ccumgol/notion-to-hugopost.git
cd notion-to-hugopost

# 2) Create a virtual environment (once)
python3 -m venv .venv

# 3) Install the required libraries
.venv/bin/pip install -r requirements.txt
```

---

## 3. Connecting to Notion

### 3-1. Create a Notion API token

1. Go to [notion.so/my-integrations](https://www.notion.so/my-integrations)
2. Click **New integration** → enter a name → save
3. Copy the **Internal Integration Token** (this is your `NOTION_TOKEN`)
4. Under the **Capabilities** tab, enable **Read content** and **Read user information**
   - (user information permission is required to fetch the author's name)

### 3-2. Connect the integration to your database

1. Open the Notion database you want to use
2. Top-right `···` → **Connections** → add the integration you just created

### 3-3. Find the database ID

Copy the 32-character ID from the database URL:

```
https://www.notion.so/workspace/  abc123def456...   ?v=...
                                  └─ this 32-char string is DATABASE_ID ─┘
```

### 3-4. Create a `.env` file

Create a `.env` file in the project folder and fill in:

```bash
NOTION_TOKEN=secret_paste_your_token_here
DATABASE_ID=paste_your_database_id_here
STATUS_PROPERTY_NAME=Obsidian_status
THUMBNAIL_PROPERTY_NAME=Thumbnail
PATH_PROPERTY_NAME=path
```

> 💡 The `.env` file contains a secret token. Never share it or commit it to Git.

---

## 4. Notion database properties

NobSync reads the following properties to convert articles. Match the names and types.

| Property name | Type | Role | Required |
|--------------|------|------|:--------:|
| `Title` | Title | Article title → filename, frontmatter `title` | ✅ |
| `Obsidian_status` | Select | One of `draft` / `Ready` / `Done`. Only `Ready` is converted | ✅ |
| `Thumbnail` | Files | Cover image → frontmatter `image` (list thumbnail) | Optional |
| `path` | Multi-select / Text / Select | Destination subfolder path (e.g. `blog`, `class`) | Optional |
| `Summary` | Rich text | Article summary → frontmatter `summary` + `description` | Optional |
| `tags` | Multi-select | Tags → frontmatter `tags` | Optional |
| `Categories` | Multi-select | Categories → frontmatter `Categories` | Optional |
| `생성 일시` (Created time) | Created time | Publish date → frontmatter `date` | Optional |
| `생성자` (Created by) | Created by | Author → frontmatter `author` | Optional |

> ⚠️ The `Obsidian_status` and `Status` properties are for internal management and are **not** included in the frontmatter.
> The `path` property is also excluded from the frontmatter to avoid Hugo build conflicts.

### Using folder sorting (`path`)

Make the `path` property a **multi-select** and choose tags in order; subfolders are created in that order.

| `path` value | Destination (when the selected folder is `content`) |
|-------------|------------------------------------------------------|
| `blog` | `content/blog/Title.md` |
| `class`, `computer-basic` | `content/class/computer-basic/Title.md` |
| (empty) | `content/Title.md` |

---

## 5. Usage

### The write-and-backup workflow

1. **Write in Notion** — create a new page in the database and write content
2. **Fill in properties** — `Thumbnail`, `Summary`, `tags`, `path`, etc.
3. **Set status to `Ready`** — change `Obsidian_status` to `Ready`
4. **Run**:

```bash
nobsync
```

> `nobsync` is a shortcut (alias) you set up yourself. If you haven't, run this from the project folder:
> ```bash
> .venv/bin/python3 sync.py
> ```
> To run it anywhere with a single `nobsync` word, add an alias to `~/.zshrc` (replace `<project-path>` with yours):
> ```bash
> alias nobsync='cd <project-path>/notion-to-hugopost && .venv/bin/python3 sync.py'
> ```

5. **Specify the destination folder** — your Hugo `content` folder (or a subfolder)
   - **macOS**: run with no argument to open a Finder picker
   - **Any OS**: use `--vault <path>` or the `VAULT_PATH` environment variable (required on Linux/Windows/automation)
6. **Done** — converted articles are saved, and each one is automatically set to `Done` in Notion

### CLI options

| Option | Description |
|--------|-------------|
| `--vault <path>` | Destination vault folder (falls back to `VAULT_PATH`, then macOS picker) |
| `--dry-run` | Save files locally but **do not** flip Notion status to `Done` (safe preview) |
| `--limit N` | Process at most N pages (testing / partial runs) |
| `-v`, `--verbose` | Verbose logging + full stack trace on failure |
| `-q`, `--quiet` | Warnings/errors only |

```bash
# e.g. preview up to 5 pages into a folder without changing Notion status
.venv/bin/python3 sync.py --vault ~/my-blog/content --dry-run --limit 5
```

> 💡 On first use, or when unsure about the output, run with `--dry-run` first.
> It never touches your Notion status, so you can review the resulting `.md` files safely.

### Example output

```
[NobSync] Save path: /Users/me/my-blog/content
[NobSync] Found 3 pages. Starting conversion...

  Processing: What is a repository
  Sort path → class/computer-basic
  Thumbnail saved → images/what-is-a-repository.webp
  2 body images saved
  Saved → .../content/class/computer-basic/What is a repository.md
  Notion status updated → Done

[Done] Saved: 3 | Failed: 0
```

---

## 6. Conversion rules (Notion → Hugo)

### Block conversion

| Notion block | Hugo Markdown result |
|-------------|---------------------|
| Heading 1/2/3 | `#`, `##`, `###` |
| Paragraph | Plain text (separated by blank lines) |
| Bulleted list | `- item` |
| Numbered list | `1. item` |
| To-do (checkbox) | `- [ ]` / `- [x]` |
| Toggle | Collapsible `<details>`/`<summary>` (closed by default, native ►/▼ button). `TOGGLE_STYLE=expand` renders it expanded |
| Toggle heading | Heading + expanded content (always expanded to preserve TOC/anchors) |
| Quote | `> quote` |
| Callout | `> 💡 content` |
| Code | ` ```lang ` code block (language identifier auto-corrected) |
| Table | Markdown table (header separator added automatically) |
| Divider | `---` |
| Image | Converted to webp, then `![]()` or `{{< figure >}}` if captioned |
| **YouTube / Vimeo** | **`{{< youtube ID >}}` / `{{< vimeo ID >}}` (Hugo shortcode)** |
| Bookmark / link preview | `[title](URL)` |
| Table of contents | Anchor links to top-level (level 1) headings |
| Equation | `$$ ... $$` (requires KaTeX setup in your theme) |

### frontmatter example

The top of each converted `.md` file gets metadata like this:

```yaml
---
title: "What is a repository"
date: 2026-06-17T04:13:00.000Z
author: "Gihyun Park"
lastmod: 2026-06-17
summary: "A repository is a storage space for code and files."
description: "A repository is a storage space for code and files."
tags: ["Leafsae 35"]
image: "images/what-is-a-repository.webp"
comments: false
notion_url: https://www.notion.so/...
notion_id: 382091c2-...
Categories: ["Computer Basics"]
---
```

### Image handling

- Body and thumbnail PNG/JPG are **automatically converted to webp** and saved in the `images/` folder
- Saved as **local files** instead of expiring Notion temporary links (amazonaws), so they stay valid
- If **the same image as the thumbnail** appears at the top of the body, it is removed from the body automatically
- GIF and SVG are kept as-is (not converted)
- **Security**: external image URLs are validated to block internal-network access (SSRF); images over `MAX_IMAGE_MB` or non-image responses are rejected
- If the webp result is larger than the original, the original is kept

---

## 7. Configuration (`.env`)

| Variable | Default | Description |
|----------|---------|-------------|
| `NOTION_TOKEN` | (required) | Notion API token |
| `DATABASE_ID` | (required) | Target database ID |
| `STATUS_PROPERTY_NAME` | `Obsidian_status` | Status property name |
| `THUMBNAIL_PROPERTY_NAME` | `Thumbnail` | Thumbnail property name |
| `PATH_PROPERTY_NAME` | `Path` | Folder-sorting property name (case-insensitive) |
| `VAULT_PATH` | (none) | Destination folder, used when `--vault` is not given (handy for automation / non-macOS) |
| `WEBP_QUALITY` | `80` | webp compression quality (1–100; lower = smaller & lower quality). Out-of-range values are auto-clamped |
| `MAX_IMAGE_MB` | `25` | Max allowed image download size (MB). Larger images are rejected to prevent memory exhaustion |
| `TOGGLE_STYLE` | `details` | Toggle rendering: `details` = collapsible (closed), `expand` = rendered expanded |

> ⚠️ **To use collapsible toggles (`<details>`)**, Hugo must be allowed to render raw HTML.
> Add the following to `hugo.toml` (or `config.toml`); otherwise `<details>` tags show up as literal text.
> ```toml
> [markup.goldmark.renderer]
>   unsafe = true
> ```

### Customizing the toggle button (optional)

`<details>` shows open/closed state with the browser's default triangle (closed ▶ / open ▼).
To use the exact `►` glyph, add this CSS to your Hugo theme:

```css
details > summary {
  list-style: none;      /* remove default marker */
  cursor: pointer;
}
details > summary::-webkit-details-marker { display: none; }  /* remove Safari/Chrome marker */
details > summary::before { content: "► "; }   /* closed */
details[open] > summary::before { content: "▼ "; }  /* open */
```

---

## 8. FAQ / Troubleshooting

**Q. Tags/summary don't show in the article list.**
Check whether that article's `tags`/`Summary` property is empty. They must have values to appear in the frontmatter.

**Q. The author is empty.**
Enable **Capabilities → Read user information** in your Notion integration to fetch the author's name.

**Q. I want to re-convert an article that's already `Done`.**
Change its `Obsidian_status` back to `Ready` in Notion and run `nobsync`.

**Q. The Hugo build fails.**
Hugo-reserved keys like `path` in the frontmatter break the build. The latest NobSync excludes these automatically. If problems persist, check the frontmatter of the `.md` file.

**Q. The folder-selection dialog doesn't appear.**
It may be hidden behind other windows. It's a native macOS dialog that appears centered and can be resized by dragging its corners.
On non-macOS systems, or if you prefer no dialog, specify the path with `--vault` or the `VAULT_PATH` environment variable.

**Q. I have multiple articles with the same title. Do they overwrite each other?**
No. If a **different** article with the same title exists in the same folder, part of its `notion_id` is appended to avoid collisions.
Re-converting the **same** article simply updates (overwrites) its existing file.

**Q. Do large batches fail due to Notion rate limits?**
Processing many pages/images at once may trigger Notion's rate limit (429). NobSync automatically retries such transient errors with exponential backoff, so it usually recovers on its own.

---

## 9. Folder structure

```
NobSync/
├── .env                    # Personal settings (create yourself, do not share)
├── .env.example            # Settings example
├── requirements.txt        # Runtime libraries
├── requirements-dev.txt    # Dev/test dependencies (pytest, etc.)
├── pyproject.toml          # Packaging & pytest config
├── sync.py                 # Main entry point (CLI)
├── conftest.py             # pytest path setup
├── docs/
│   ├── MANUAL.ko.md        # Korean manual
│   └── MANUAL.en.md        # English manual (this document)
├── src/
│   ├── notion_fetcher.py   # Notion API communication, extraction & retry
│   ├── converter.py        # Block → Hugo Markdown conversion
│   ├── image_downloader.py # Image download, webp conversion & security checks
│   └── file_writer.py      # Frontmatter generation & file saving
└── tests/                  # pytest suite (85% coverage)
```

### For developers: running tests

```bash
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python3 -m pytest                       # all tests
.venv/bin/python3 -m pytest --cov=src --cov=sync  # with coverage
```
