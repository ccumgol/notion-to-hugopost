# NobSync

**Notion → Hugo** 자동 백업·변환 도구.
Notion 데이터베이스의 글을 Hugo 정적 웹사이트용 Markdown으로 변환합니다.

> A tool that converts Notion database articles into Markdown for a Hugo static website.

---

## 📖 사용 설명서 / Manuals

- 🇰🇷 **[한국어 설명서](docs/MANUAL.ko.md)** — 설치·설정·사용법 전체 안내
- 🇺🇸 **[English Manual](docs/MANUAL.en.md)** — full installation, setup, and usage guide

---

## ⚡ 빠른 시작 / Quick start

```bash
# 1) 설치 / install
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

# 2) .env 설정 (.env.example 참고) / configure .env (see .env.example)

# 3) 실행 / run
.venv/bin/python3 sync.py
```

Notion에서 `Obsidian_status`를 `Ready`로 바꾼 글들이 Hugo Markdown으로 변환됩니다.
자세한 내용은 위 설명서를 참고하세요.

> Articles with `Obsidian_status` set to `Ready` in Notion are converted to Hugo Markdown.
> See the manuals above for details.

---

## 📄 라이선스 / License

[MIT License](LICENSE) © 2026 Gihyun Park
