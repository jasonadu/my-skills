# 内容与排版规范

## 1. content.json 结构

```json
{
  "meta": {
    "title": "Bike Chain and Tennis Ball",
    "eyebrow": "Do You Know · Season 1 · Episode 05",
    "subtitle": "一句话导读，1–2 行",
    "chips": ["初中 / 高一", "科普 · 机械与工艺", "美音女声 · 0.9 倍速"],
    "note": "点击说明（可选）",
    "tip": "学习建议（可选，显示在课文末尾）",
    "footer": "页脚署名"
  },
  "parts": [
    { "title": "Part 1 · Bike Chain", "subtitle": "自行车的链条" }
  ],
  "paras": [
    { "id": "P1", "part": 1, "en": "…", "cn": "…" }
  ],
  "words": [
    { "w": "chain", "phon": "/tʃeɪn/", "pos": "n.", "cn": "链条", "ex": "The chain makes the bike move.", "part": 1 }
  ],
  "phrases": [
    { "p": "be attached to", "cn": "连接在……上" }
  ]
}
```

字段约束：

| 字段 | 必填 | 说明 |
|---|---|---|
| `paras[].id` | ✅ | `P1`…`Pn`，同时作为 `data-say` 的段落键，**不要**带空格/标点 |
| `paras[].part` | ✅ | 从 1 开始，需与 `parts` 顺序对应 |
| `words[].w` | ✅ | 词条原形，同时是高亮与音频键；不改写大小写 |
| `words[].phon` | 建议 | IPA，写 `/…/` |
| `words[].ex` | 建议 | 必须取自课文原句，便于回看 |
| `parts[].title` | ✅ | 含 `Part N ·` 前缀，页面直接显示 |

## 2. 内容处理规则

1. **字幕稿纠错**：自动字幕常有同音错误，按上下文改正后再入 content.json
   （lynx→links、pool/teleport→ball、bite→bike、mold→mould、battenball→bat and ball）。
2. **分段 3–6 句**：太长跟读难跟，太短没有语境。一句一行的原稿要合并成自然段。
3. **译文贴近学生**：用中学生能读懂的短句，不逐字硬译；术语（cog、mould、pasteurization）
   首次出现给中文括注。
4. **词量 35–45，短语 15–20**：优先课标高频词与固定搭配，生僻专名不收
   （如 herdsman、clickety 可只留在课文里）。
5. **单词分组**：按 Part 分组，`part` 字段与课文一致，学生按篇章记忆。

## 3. 页面结构与视觉

- 顶部渐变 Hero：eyebrow（来源）→ 标题 → 导读 → 属性 chips。
- 吸顶 Tab：课文精读 / 核心单词 / 重点短语。
- 段落卡：左上 `P1 · 5 句`，右上「🔊 朗读」「▶ 跟读」，正文大字衬线体，下方中文浅灰左色条。
- 正文高亮：单词蓝底，短语橙底；hover 反色。
- 单词卡：词 + 词性标签 + 喇叭、音标、释义、例句分隔线。
- 短语卡：左侧短语+释义，右侧喇叭。
- 配色：`--brand #0d7d75`（青绿）、`--accent #f97316`（短语）、`--green #15803d`（跟读）。

## 4. 无障碍与移动端

- 所有按钮均带 `title`，喇叭按钮尺寸 ≥ 34px，便于点按。
- 卡片网格用 `minmax(290px, 1fr)`，390px 宽屏自然单列。
- 段落字号 17px，手机 16px；行高 2 倍，适合朗读时视线追踪。
- 高亮按钮 `font: inherit`，不会破坏段的字距与行高。

## 5. 交付检查清单

- [ ] 段落数、句数与 `content.json` 一致（build_audio.py 会自检并告警）
- [ ] 每个 Part 都有单词分组，词性标签齐全
- [ ] 正文高亮命中率：随机抽 3 段，应能看到蓝/橙底词
- [ ] 「朗读」整段能读完（资源请求数 = 句数）
- [ ] 「跟读」句间有明显留白，可复述
- [ ] 手机宽度 390px 无横向滚动
- [ ] 页脚与 Hero 文案替换干净，无模板残留占位符
