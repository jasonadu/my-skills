---
name: md-book-index
description: Turn a folder of Markdown files (a course, column, book, or notes collection) into one modern, self-contained index.html reading site. Use when the user wants a browsable offline HTML library with grouped shelves, full-text search, a reader view with TOC, copyable code blocks, light/dark themes, font-size controls, and automatic links to same-named PDF/MP3 files. Includes a configurable builder, a polished single-file template, a real-world preset, and headless-browser verification.
---

# Markdown → Modern Index Site

Produce a single `index.html` from a folder of `.md` files: no server, no CDN, no build step at runtime — double-click to read.

## What you get

- **Home**: hero with live doc/word counts and configurable highlight stats, grouped "shelves" of cards (number badge, title, 1–2 line summary, reading time, audio/PDF pills), module filter chips, full-text search across title + summary + headings + body, empty states, and "continue reading".
- **Reader**: title, summary lead, metadata, PDF/audio action buttons, rendered Markdown (GFM tables wrapped for horizontal scroll, code blocks with language label + copy button, lazy remote images that hide on error), right-hand TOC with scroll highlighting, top progress bar, prev/next pager, font-size controls (15–21 px), back-to-top.
- **Chrome**: hash routing (`#/home`, `#/doc/<id>`), remembered last document, sticky audio dock, light/dark theme following `prefers-color-scheme` with `localStorage` override and a flash-free inline init, mobile drawer navigation, no horizontal overflow down to 390 px.
- **Offline-first**: all content is pre-rendered HTML embedded as JSON in the page; only PDFs, MP3s (kept next to `index.html`) and remote images (hidden when unavailable) are external.

## Prerequisites

- Node.js ≥ 18 for the build (verified on v24.8.0); Node.js ≥ 22 for `verify.js` (needs global `WebSocket`).
- `npm install` once inside this skill folder (installs `marked@12.0.2`; ~0.9 MB).
- A Chromium browser (Edge or Chrome) for verification only.
- Windows PowerShell notes: prefer `cmd /c "node ... > log 2>&1"` for redirected output or read the log as UTF-8; `npm.ps1` may be blocked — use `npm.cmd`; output is UTF-8.

## Workflow

### 1. Survey the source folder

Before writing any config, look at the actual files. From this skill folder run the bundled survey script (adjust `--root`; add `--json` for machine-readable output):

```powershell
node scripts/survey.js --root ..
```

It reports: `.md` / same-named `.pdf` / same-named `.mp3` counts, approximate word count from raw Markdown (an upper bound — the build counts rendered text), how many files have an H1, how many have a `释题` lead, docs with tables, code fence lines, image references split into remote vs local, numeric-prefixed vs named files, and the first 12 titles with their summary kind. It never writes anything and has no dependencies.

Then open a few files at the start, middle and end to understand structure: H1 style, whether a `> … 释题 …` blockquote serves as the abstract, unit naming (`01｜…`), and catalogue/overview docs.

Decisions to make:

- **Grouping**: aim for coherent sections with 3–10 docs each (the look is built around 2–12 shelves). Prefer semantic modules over raw filename order when the content supports it; use numeric ranges for numbered series. Keep intro/prologue first, epilogue/quiz last, extras near the end.
- **Special docs**: files without a numeric prefix get stable ids from `idMap` (e.g. `prologue`, `live`, `epilogue`).
- **Summaries**: if a doc has a `释题` blockquote near the top (first 40 lines), the builder extracts it automatically and hides the duplicated lead under the reader title. For docs without one, write a one-sentence summary (≤ ~50 CJK chars) in `summaries`; override any auto summary that is poor.

### 2. Write the config

Create a config file (outside the Markdown folder is cleanest — e.g. `presets/my-book.json` here — and pass `--config`); alternatively `<root>/book.config.json` is auto-detected if you don't mind it sitting beside `index.html`. Start from `presets/agent-design-patterns.json`. Minimal config:

```json
{
  "site": { "title": "My Book", "heroHighlight": "My Book", "stats": [{ "value": "9", "label": "chapters" }] },
  "groups": [
    { "id": "intro", "name": "Start", "en": "INTRO", "desc": "Opening", "match": ["Preface", { "num": [1, 1] }] },
    { "id": "core",  "name": "Core",  "en": "CORE",  "desc": "Main chapters", "match": [{ "num": [2, 10] }] },
    { "id": "extra", "name": "Extra", "en": "EXTRAS", "desc": "Bonus", "match": ["Bonus"] }
  ],
  "idMap": [
    { "match": "Preface", "id": "preface", "num": "00", "order": 0 },
    { "match": "Bonus-", "id": "bonus", "num": "★", "order": 800 }
  ],
  "summaries": { "preface": "One-sentence summary.", "d02": "…" }
}
```

How files are classified (first match wins):

1. **Numeric prefix** (`01｜…`, `01. …`, `01-…`, `01：…`): finds the group whose `match` contains `{ "num": [min, max] }` for that number; id is `dNN`, badge is `NN`, order is the number. If no range matches, the last group is used.
2. **`idMap` entry** whose `match` is a filename prefix: used for non-numeric docs. Its group comes from an explicit `group`, otherwise from the first group prefix rule that matches the filename, otherwise the first group. `num`, `order`, `id` are taken from the entry.
3. **Group prefix rule**: first string in any group's `match` that the filename starts with.
4. **Fallback**: `defaultGroup` (or the last group); id is `doc-<hash>`.

Docs are sorted by group order, then in-group `order`, then filename (natural sort). Empty groups are dropped. Duplicate ids are suffixed.

### 3. Build

```powershell
# inspect classification/titles/summaries without writing
node scripts/build.js --root <md-dir> --config <config.json> --stats-only

# build
node scripts/build.js --root <md-dir> --config <config.json>
# optional: --out <file>; default is <md-dir>/index.html
```

Defaults: `--root` = cwd, `--out` = `<root>/index.html`, `--config` = `<root>/book.config.json` if present (env equivalents: `BOOK_ROOT`, `BOOK_OUT`, `BOOK_CONFIG`, `BOOK_STATS_ONLY`). The script errors if no `.md` files are found. Review the report: one line per doc with badge, id, reading minutes, TOC count, `A`/`P` asset flags, title, and summary (marked `[释题 / in body]`). Check titles, grouping and summaries before verifying.

The builder never modifies Markdown files, never copies assets and writes only the output HTML. `audio`/`pdf` URLs are relative to `index.html` and `encodeURI`-encoded (important for CJK and `｜` filenames). If `index.html` already exists in the source folder, confirm before overwriting or back it up.

### 4. Verify with a real browser

```powershell
# run from the skill folder; redirect logs via cmd for clean UTF-8 on Windows
cmd /c "node scripts\verify.js --file ..\index.html --expect 51 --shots %TEMP%\md-book-shots > %TEMP%\md-book-verify.log 2>&1"
```

`verify.js` launches Edge/Chrome headless through CDP, opens the file via `file://`, and reports PASS/FAIL per check (exit code 1 on any failure). Up to ~22 checks:

- no JS exceptions / `console.error`; doc count equals `--expect`
- home visible; sidebar nav, cards, shelves, chips counts match data; all cards visible
- search filters cards, syncs the sidebar input/nav, shows both empty states for gibberish, restores on clear
- group chip filters cards to that group; "all" restores
- opens **every** article route: reader visible, title + content rendered, TOC link count matches, tables wrapped, every code block has a copy button, active nav correct, pager present, no horizontal overflow
- scrolling a reader updates progress bar, TOC highlight and back-to-top
- audio button opens the dock with a `src` and closes
- theme toggle flips and restores; font buttons change article font size
- breadcrumb returns home and restores `document.title` / hides progress
- mobile 390×844: no horizontal overflow on home or reader, menu opens drawer and scrim closes it
- **if `--shots` is given**: writes `home.png`, `reader.png`, `mobile-home.png`, `mobile-nav.png`, `mobile-reader.png`. Open the images and review them visually — passing checks do not guarantee good typography or spacing.

Browser resolution: `--browser <exe>`, then `$env:BROWSER_PATH`, then standard Edge/Chrome paths (Windows/macOS) or `which` candidates (Linux). Uses a fresh temp profile that is removed afterwards. Screenshots go only to `--shots`.

### 5. Polish and troubleshoot

| Symptom | Cause / fix |
| --- | --- |
| `Missing dependency "marked"` | Run `npm install` inside this skill folder. |
| Broken local images | By default non-`http(s)` image references are removed because `images/` usually is not shipped. Only set `"keepLocalImages": true` if the files really sit beside `index.html`. |
| Remote images blank | Expected offline / hotlink failure: every `<img>` has `loading="lazy"`, `referrerpolicy="no-referrer"`, and `onerror` hides it. Do not try to download them during build. |
| Audio/PDF button missing | The builder only links `<base>.pdf` / `<base>.mp3` that exist next to the `.md`. Check filenames match exactly (including full-width `｜`). |
| Audio plays but file 404s | `index.html` was moved away from the PDF/MP3 files, or only `index.html` was copied. Relative URLs require assets to travel with it. |
| Summary duplicated in reader | Body `释题` extracts set `summaryInBody` and the reader hides the lead. If you add a `summaries` override for such a doc, the body blockquote remains and the lead shows your override — only do this when the blockquote is not meant as the lead. |
| Wrong shelf / order | Use `--stats-only`; adjust `match` ranges or `idMap.order`. Empty groups disappear automatically. |
| Need a custom page title/metadata | `site.title`, `site.subtitle`, `site.pageTitle`, `site.description`, `site.lang`, `site.eyebrow`, `site.brand`, `site.footer`, `site.docsLabel`, `site.wordsLabel`. |
| Browser not found / old Node | Pass `--browser` or set `BROWSER_PATH`; upgrade to Node 22+ for `WebSocket`. |
| Labels read better in English/another language | Edit UI strings in `assets/template.html` directly (search section, TOC, audio, theme labels). The template itself is the design source. |
| Garbled output in PowerShell | Console encoding issue only; redirect through `cmd /c ... > file` and read the file as UTF-8. |

If you change `assets/template.html`, keep these placeholders: `{{LANG}} {{PAGE_TITLE}} {{META_DESCRIPTION}} {{BRAND}} {{SITE_TITLE}} {{SITE_SUBTITLE}} {{EYEBROW}} {{HERO_PREFIX}} {{HERO_HIGHLIGHT}} {{HERO_DESC}} {{STATIC_STATS}} {{DOCS_LABEL}} {{WORDS_LABEL}} {{FOOTER}}`, plus the `/*__DATA__*/null` marker in the script. After template edits, rebuild and re-run verification.

## Config reference

| Key | Purpose |
| --- | --- |
| `site.lang` | `<html lang>` (default `zh-CN`). |
| `site.title` / `site.subtitle` | Brand in the top bar, reader title suffix, fallback page title. |
| `site.pageTitle` | Full `<title>` on home. |
| `site.description` | Meta description; falls back to `heroDesc`. |
| `site.brand` | Single-character logo mark; default is the first Latin letter of the folder name or first character. |
| `site.eyebrow` | Hero eyebrow text before the pulse dot. |
| `site.heroPrefix` / `site.heroHighlight` | H1 split: plain prefix + gradient-highlighted text. |
| `site.heroDesc` | Hero paragraph; **trusted inline HTML** (e.g. `<b>…</b>`). |
| `site.stats` | Array of `{value, label}` rendered between doc count and word count. |
| `site.docsLabel` / `site.wordsLabel` | Hero labels for the dynamic counts (default `篇文档` / `万字`). |
| `site.footer` | Home footer. |
| `groups[]` | `{id, name, en, desc, match}`; `en` shows as shelf eyebrow, `desc` as shelf subtitle. `match` holds filename-prefix strings and/or `{num:[min,max]}`. |
| `idMap[]` | `{match, id?, num?, order?, group?}` for files not covered by numeric ranges. Because `id` is also the route hash, keep it ASCII lowercase-hyphen. |
| `summaries` | Map of doc id → summary override; takes priority over body `释题`. |
| `titles` | Map of doc id → title override (default is cleaned H1). |
| `defaultGroup` | Group id for unmatched files (default last group). |
| `keepLocalImages` | `true` to keep non-HTTP image references; default `false` strips them. |

## How it works

1. **Build (`scripts/build.js`)**
   - Reads every `.md` (BOM/CRLF normalized), extracts the first `# H1` and removes it from the body.
   - Markdown → HTML with `marked` (GFM). Missing local images are stripped; remote `<img>` get lazy/no-referrer/error-hide; external `<a>` open in a new tab; `<table>` wrapped in `.table-wrap`.
   - `h2`/`h3` receive `id="sec-N"` and fill `toc`.
   - Fenced code blocks become `.code-block` wrappers with optional language label and a `.code-copy` button.
   - Plain text is derived from HTML; word count = CJK characters + Latin/number tokens; reading time = `max(1, round(words / 400))`.
   - Site tokens fill `assets/template.html`; `DATA = {site, groups, docs}` is embedded (`<` escaped as `\u003c` so `</script>` in content cannot break the script). The delivered page is fully self-contained apart from media files.
2. **Runtime (`assets/template.html`)**
   - Data lives in `const DATA`; `SITE = DATA.site`. Rendering is plain DOM code in a single inline script, no framework.
   - Hash router: `#/home` and `#/doc/<id>`; unknown ids fall back to home. Last doc id is stored under the `adp:` localStorage prefix (theme and font size too).
   - Theme: CSS variables under `:root` (dark) and `html[data-theme="light"]`; an inline head script picks the stored theme or `prefers-color-scheme` before first paint. The toggle button follows the active theme.
   - Reader TOC is built from `d.toc`; a scroll handler updates the active link, progress bar, and back-to-top button.
   - Audio dock: one shared `<audio>` element; opening sets `src` to the doc's `audio` URL.
3. **Verify (`scripts/verify.js`)**: temp-profile headless Chromium + raw CDP over `WebSocket`, no Puppeteer/Playwright dependency.

## Bundled example (Agent 设计模式之美)

- `presets/agent-design-patterns.json` is the config for the 51-doc course this skill was distilled from: 12 groups (开篇, 基础框架, 感知, 记忆, 推理, 行动, 反思, 协作, 治理, 模式选型与演化, 番外·加餐, 收尾), 51 PDF and 47 MP3 links, 30 summary overrides.
- The convenience npm scripts assume the skill folder sits directly inside the course folder (`--root ..`), as in the original layout. When the skill lives elsewhere (for example installed globally), pass paths explicitly from the skill folder:
  ```powershell
  node scripts/build.js --root <course-folder> --config presets/agent-design-patterns.json
  cmd /c "node scripts\verify.js --file <course-folder>\index.html --expect 51 > %TEMP%\md-book-verify.log 2>&1"
  ```
  For this repository as originally delivered: `--root "D:\光鸭云盘下载\Agent设计模式之美"`.
- See `references/process-notes.md` for the original survey numbers, grouping decisions, and gotchas.

## Installing as an OpenCode skill

OpenCode discovers skills automatically; the skill ID is the directory name (keep it `md-book-index`, lowercase kebab-case).

- **Global** (available in every project): copy this whole folder to `~/.config/opencode/skills/md-book-index/` (on Windows: `C:\Users\<you>\.config\opencode\skills\md-book-index\`).
- **Project-only**: copy it to `<project>/.opencode/skills/md-book-index/`.

Keep `SKILL.md`, `scripts/`, `assets/`, `presets/`, `references/`, `package.json`, `package-lock.json` and `node_modules/` together. OpenCode's discovery skips `node_modules` (that is fine — it is only needed at runtime by the scripts); if you omit it, run `npm install` in the installed folder once. Load the skill by mentioning `@md-book-index` or by ID with the `skill` tool; reload OpenCode / start a new session if it was just installed while OpenCode was already running.

## Files in this skill

```
md-book-index/
├── SKILL.md
├── package.json                       # marked@12.0.2; convenience npm scripts
├── scripts/
│   ├── survey.js                      # inspect a Markdown folder before configuring
│   ├── build.js                       # config + Markdown -> single index.html
│   └── verify.js                      # headless Chromium CDP functional + visual checks
├── assets/
│   └── template.html                  # polished UI: CSS variables, layout, all runtime JS
├── presets/
│   └── agent-design-patterns.json     # preset for the 51-doc example (also a complete schema sample)
└── references/
    └── process-notes.md               # how this skill was distilled from the original build
```

## Ground rules

- Keep the output a **single HTML file** with no runtime npm/CDN/font requests; assets are optional relative media and remote images that degrade gracefully.
- Only add `index.html` to the user's document folder unless asked otherwise; never put `node_modules` or build scripts there, and never edit the user's Markdown to fix layout.
- Keep test artifacts (screenshots, logs, temp browser profiles) in the OS temp directory.
- After any config/template change: rebuild, re-run `verify.js`, and look at the screenshots.
