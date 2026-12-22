# Process notes — how this skill was distilled

These notes record the original one-off build of `index.html` for the folder
`Agent设计模式之美` (2026), so future runs can reuse the judgement calls and avoid
rediscovering the same pitfalls.

## 1. Survey

- Source: 51 `.md` files, all with an H1, ~30.8 万字 (CJK characters + Latin tokens as counted by the builder).
- Assets sitting beside the Markdown: 51 `.pdf`, 47 `.mp3` (no audio for 4 docs).
- Markdown features seen: 514 code blocks, tables, blockquotes, 387 image references (all remote after inspection — no `images/` directory exists), no raw HTML.
- 21 docs led with `> 释题：…` used as their abstract; 30 docs needed hand-written summaries.
- Filename patterns: numbered `NN｜…` for the 43 regular chapters, plus named docs: `开篇词｜…`, `结束语｜…`, `结课测试｜…`, `直播回放｜…`, `DeepSeekHarness…`, `FDE…`, `Jev…`, `LoopEngineering…`.

## 2. Grouping decision

12 shelves in narrative order (module order mirrors the Agent loop):

| Group id | Label | Docs |
| --- | --- | --- |
| `intro` | 开篇 | 开篇词 + 01 |
| `base` | 基础框架 | 02–05 |
| `sense` | 感知模块 | 06–10 |
| `memory` | 记忆模块 | 11–15 |
| `reason` | 推理模块 | 16–20 |
| `action` | 行动模块 | 21–25 |
| `reflect` | 反思模块 | 26–30 |
| `collab` | 协作模块 | 31–35 |
| `govern` | 治理模块 | 36–40 |
| `select` | 模式选型与演化 | 41–43 |
| `extra` | 番外 · 加餐 | DeepSeekHarness, 直播回放, FDE, Jev, LoopEngineering |
| `end` | 收尾 | 结束语, 结课测试 |

- Numeric flags `01` has its own group range (`[1, 1]`) because it already belongs to "基础框架" but pairs with 开篇词 on the first shelf.
- Named docs are pinned with `idMap`: `prologue`, `deepseek-harness`, `live`, `fde`, `jev`, `loop-engineering`, `epilogue`, `quiz`, with friendly badges (`00`, `DSH`, `LIVE`, `FDE`, `JEV`, `LOOP`, `★`, `✓`) and explicit order.
- IDs are the hash route; they stay short ASCII so URLs remain readable and stable.

## 3. Summaries

- Build extracts the first `> … 释题 …` blockquote from the top 40 lines and strips the `释题：` prefix; those docs are flagged `summaryInBody` so the reader hides its duplicate lead under the title.
- 30 overrides were written for docs without `释题` **and** for `d36` (it had a 释题 that was too long/not suitable as a card abstract). Its body keeps the blockquote and the lead shows the override.
- Card summaries are clipped at 110 chars with sentence-boundary awareness; auto-summaries (no 释题/no override) are clipped at 84 chars.

## 4. Rendering decisions

- Markdown → HTML at build time with `marked@12.0.2` (GFM). Build runs from a temp directory so no `node_modules` or scripts land in the user's document folder.
- Embedded data strategy: `const DATA = {site, groups, docs}` injected where the template has `/*__DATA__*/null`; `<` escaped as `\u003c`; avoid `</script>` breaking the page. Total page ≈ 2.8 MB.
- Remote images: lazy load, `referrerpolicy="no-referrer"` (hotlink friendliness), `decoding="async"`, inline `onerror` hides the element. No local `images/` folder → local image refs were stripped.
- External links open in a new tab with `noopener noreferrer`.
- Tables wrapped in `.table-wrap` for horizontal scrolling; code blocks get a wrapper with optional language label and a copy button.
- h2/h3 get generated ids (`sec-N`) to build the TOC; heights/toc data are embedded so the reader can render the list and observe scroll.
- PDFs and MP3s are detected per Markdown basename at build time and linked relatively with `encodeURI` (handles `｜` and Chinese names).
- Site hero and brand strings are config/token driven so the template can be reused verbatim.

## 5. Verification results at delivery

- CDP (Edge headless) test plus the reusable `scripts/verify.js`: 22/22 checks passed.
  - 51 docs, 12 groups, 13 chips, 51 cards / nav items.
  - Every article route opened; table wrappers == tables, copy buttons == code blocks; TOC link counts match.
  - Search `工具调度` narrowed cards to 10 and synced sidebar nav; gibberish query showed both empty states; clearing restored 51.
  - Audio dock opened with the encoded MP3 `src` and closed; theme toggled light → dark → light; font 17 → 18 px.
  - 390 px viewport: no horizontal overflow on home or reader; drawer opened and closed.
  - Zero JS exceptions / console errors.
- Screenshots (`home.png`, `reader.png`, `mobile-home.png`, `mobile-nav.png`, `mobile-reader.png`) were inspected to confirm the visual design.

## 6. Pitfalls worth remembering

- **PowerShell console mojibake**: Node writes UTF-8; PS 5.1 misreads redirected output. Use `cmd /c "node … > log 2>&1"` and read the log file as UTF-8.
- **npm shim**: `npm.ps1` was blocked by execution policy; `npm.cmd` worked.
- **Escaping in generated JS**: `JSON.stringify` alone is not safe inside `<script>`; escape `<`. Also escape U+2028/U+2029 for older parsers.
- **File URLs**: browser-control MCP tools often refuse `file://`; a local headless Edge/Chrome with CDP is reliable and dependency-free (Node 22+ global `WebSocket`).
- **Moving the page**: only `index.html` is self-contained; PDF/MP3 links break unless the files move with it.
- **Numeric filenames**: robust sorting needs `localeCompare(..., {numeric:true})` for file listings and explicit numeric order for docs; do not rely on lexicographic order.
- **Don't touch source**: all decisions live in config/template; the 51 Markdown files were never edited. The only added file in the document folder was `index.html` (this skill folder was added later at the user's request).
