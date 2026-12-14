---
name: edu-echo-page
description: 英语跟读学习页——把英文课文（PDF/文本）做成中学生可用的自助学习网页：中英对照精读、核心单词与重点短语、点击即读、整段朗读与逐句跟读。触发场景：用户给英文课文/教材 PDF 要求"做成学习资料/跟读页面/背单词页面"、要把文章转成带发音的 HTML、要求"点击发音 / 朗读 / 跟读 / 可在线播放的语音"。核心规则：所有发声元素只带 data-say 并由 document 事件委托统一接管；音频优先用预生成 mp3（edge-tts 美音女声，-10%≈0.9 倍速）走 Web Audio 解码连播，禁止"每句 new Audio()"（移动端只会播第一句）；整段朗读=逐句排队，跟读=句间按句长留白；离线 file:// 场景自动降级为单元素 audio。
---

# 英语跟读学习页（edu-echo-page）

## 概述

输入一篇英文课文（PDF 或纯文本），输出**一个自包含 HTML**：分 Part 的中英对照
精读 + 核心单词表（音标/词性/释义/例句）+ 重点短语表，正文里的重点词自动高亮，
点击任意词、短语、整段都能发声，并且**整段真的能读完**——逐个句子连播，不是只读
第一句。

## 触发与输入

- 输入：英文课文 PDF / 文本；可选：词表、短语表、译名偏好。
- 输出：`content.json`（内容源）+ 音频（mp3 或在线 URL）+ `xxx.html`。
- 上线交付：用 doubao-html（`lark-cli apps +deploy`）发布，交付 `online_url`。

## 核心规则（不可违反）

1. **一个发声入口**：HTML 里所有可发声元素只写 `data-say="文本或段落ID"`，
   由 `document` 上的事件委托统一分发，禁止给每个元素单独绑 click。
2. **段落音频必须逐句连播**：`new Audio()` 每句新建一个，在 iOS/安卓 WebView 会被
   自动播放策略拦掉，表现为"只读第一句"。正确做法是 **一个 AudioContext + 解码后的
   AudioBuffer** 顺序播放，并预取下一句。**这是本 Skill 的核心结论，不要退回旧写法。**
3. **音色统一**：美音女声（`en-US-AriaNeural`），语速 `-10%`（≈0.9 倍速，适合中学跟读）。
4. **朗读 vs 跟读只差留白**：朗读句间约 220ms；跟读按句长留白
   `clamp(len*48, 900, 3400)` ms。
5. **离线可用**：`file://` 打开时 `fetch` 不可用，自动降级为单元素 `<audio>` 逐句链播，
   再不行才用 `speechSynthesis`。
6. 正文高亮用 `split(正则)` 分段包裹，**长词优先**，不做字符串 replace（会破坏标签）。

## 工作流总览

```
① 抽取课文 → ② 分段与翻译 → ③ 整理词表/短语表 → ④ 写 content.json
→ ⑤ 生成音频（edge-tts）+ 上传 → ⑥ build_page.py 渲染
→ ⑦ 自检（shot.py）→ ⑧ 发布 → ⑨ 交付
```

## 步骤详解

### ① 抽取课文

```bash
pdftotext -layout lesson.pdf lesson.txt   # 或从已有文本/用户粘贴内容整理
```

PDF 多为自动字幕稿，含明显识别错误（lynx→links、pool→ball、bite→bike、
mold→mould 等），**按上下文改正**，不要原样照抄。

### ② 分段与翻译

- 按语义断段（一段 3–6 句），每段配中文译文，译文要贴合中学生理解水平。
- 段 ID 用 `P1`…`Pn`，供 `data-say` 使用。
- 同一篇课文按主题拆 2 个 Part（例：Bike Chain / Tennis Ball）。

### ③ 词表与短语表

- 单词 35–45 个：`w / phon(IPA) / pos / cn / ex(课内例句) / part`。
- 短语 15–20 个：`p / cn`，优先课本会考的固定搭配（be attached to、get rid of…）。
- 音标写 IPA，用 `/…/` 包起来；词性用 `n. / v. / adj. / adv.`。

### ④ 写 content.json

字段规范见 `references/content-guide.md`，示例：

```json
{
  "meta": {
    "title": "Bike Chain and Tennis Ball",
    "eyebrow": "Do You Know · Season 1 · Episode 05",
    "subtitle": "自行车链条怎样让轮子转起来？",
    "chips": ["初中 / 高一", "美音女声 · 0.9 倍速", "全部音频在线播放"],
    "note": "点击蓝色单词、橙色短语即可发声……",
    "tip": "学习建议……",
    "footer": "Do You Know · S1-05 · 中学英语学习资料"
  },
  "parts": [
    {"title": "Part 1 · Bike Chain", "subtitle": "自行车的链条"},
    {"title": "Part 2 · Tennis Ball", "subtitle": "网球是怎么做成的"}
  ],
  "paras": [{"id": "P1", "part": 1, "en": "Hello, I'm Maddie…", "cn": "大家好，我是 Maddie……"}],
  "words": [{"w": "chain", "phon": "/tʃeɪn/", "pos": "n.", "cn": "链条", "ex": "The chain makes the bike move.", "part": 1}],
  "phrases": [{"p": "be attached to", "cn": "连接在……上"}]
}
```

### ⑤ 生成音频

```bash
pip install edge-tts
# 在线托管（发布/分享用）
python3 scripts/build_audio.py content.json --out audio_map.json --uploader lark
# 纯离线（本地 file:// 打开用，音频存 audio/ 目录，页面用相对路径）
python3 scripts/build_audio.py content.json --out audio_map.json --uploader local
```

脚本按句拆分段落、逐词生成 mp3，`lark` 模式逐个上传到平台存储并写回 URL
（不会过期，页面可直接 `<audio src>`/`fetch`）。默认并发 3 路合成、5 路上传，
失败自动重试。

### ⑥ 渲染页面

```bash
python3 scripts/build_page.py content.json audio_map.json ./bike-chain.html
```

模板在 `assets/page_template.html`，渲染时把 `DATA`（paras/words/phrases + meta）
内联进页面，其余全部由前端 JS 渲染。改样式只改模板，一处改全局生效。

### ⑦ 自检

```bash
python3 <html-skill>/scripts/shot.py bike-chain.html --eval \
  "({paras:document.querySelectorAll('.para').length,words:document.querySelectorAll('.card').length})"
```

要求：`consoleErrors: 0`、段落/词数对得上。再实测一次连播：

```python
# 点「朗读」后数资源请求：应等于该段句数，而不是 1
pg.click('#parts .act-btn.read'); pg.wait_for_timeout(20000)
```

### ⑧ 发布与交付

```bash
cd <产物目录> && lark-cli apps +deploy --file-path ./bike-chain.html
lark-cli apps +release-get --app-id <id> --release-id <rid>   # 轮询到 finished
```

用 `present_files` 交付 `online_url`；回复里不要再贴链接。

## 常见问题

| 现象 | 原因 | 处理 |
|---|---|---|
| 朗读/跟读只读第一句 | 每句 `new Audio()`，移动端只放行首个 | 改 Web Audio 解码连播（模板已内置） |
| 点词没声、控制台无错 | `data-say` 文本与 `AUDIO` 键不一致 | 键统一用词条原形，勿做大小写/标点变换 |
| 手机上点了没反应 | 首次需用户手势才能 resume AudioContext | 在 click 内同步 `ensureCtx()` |
| 音频 403/500 | 用了第三方 TTS 直链（有道等只支持词条） | 统一走 edge-tts 预生成 + 平台托管 |
| 高亮把句子拆坏 | 用 replace 拼 HTML | 用 `split(捕获组正则)` 序列化 |

更多排查见 `references/player-engine.md`。
