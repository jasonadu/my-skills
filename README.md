# my-skills

个人 Skill 仓库，每个目录是一个可独立安装的标准 Skill（含 `SKILL.md` 及配套
`scripts/`、`references/` 资源）。

## Skills 列表

| Skill | 说明 |
|---|---|
| [bilingual-reading](./bilingual-reading/) | 将英文 PDF（技术书、教程、手册等）转换为逐段中英对照、图片 base64 内嵌、带左侧可折叠目录导航的离线多文件 HTML 阅读版。 |
| [course-md-to-srt](./course-md-to-srt/) | 把课程 / 直播 / 播客纪要 md 中「# 原文」章节的英文口语转写做成 SRT 字幕：按长度重分段、时间按字数比例切割、修复零时长碎片，带逐词一致性与时间轴校验脚本，支持多份批量生成并打包 zip。 |
| [edu-echo-page](./edu-echo-page/) | 把英文课文做成中学生跟读学习页：中英对照精读 + 单词/短语表 + 点击发声 + 整段朗读与逐句跟读（Web Audio 连播，避免移动端只读第一句）。 |
| [md2ppthtml](./md2ppthtml/) | 把 Markdown 长文提炼成单个 HTML 文件的咨询风 PPT Deck：16:9 / 1920×1080 / SVG 结构图 / 翻页缩放页脚页码齐备，交付前有硬质检脚本把关。 |
| [md-book-index](./md-book-index/) | 把一整个 Markdown 文件夹（课程 / 专栏 / 书稿）构建成单个自包含 `index.html` 阅读站：分组书架、全文搜索、带目录的阅读视图、代码复制、明暗主题、字号调节，自动关联同名 PDF / MP3，并带 headless 浏览器验证脚本。 |
| [course-pic2-md](./course-pic2-md/) | 把课程文章的手机长截图（压缩包 / 图片文件夹）解析成逐讲 Markdown 原文：洗水印、按 1200/800 重叠切片、OCR 后按坐标重建段落，还原标题层级、橙色重点加粗、列表与图注，并裁出图示就地插图；OCR 可切换 MediaKit / RapidOCR / Tesseract 三个引擎，附逐篇质检清单。 |
| [bili-biji-notes](./bili-biji-notes/) | 把 B 站多分 P 视频 / 合集 / 单 P 批量录为得到大脑（biji）链接笔记归入指定知识库：绕过 412 风控取分 P 清单、入库前查重、受限并发提交（默认 5 个在跑、10 秒间隔）、异步任务轮询、断点续跑、孤儿重复清理。 |

## 目录结构

```
my-skills/
├── README.md
├── bilingual-reading/
│   ├── SKILL.md                    # Skill 入口（YAML frontmatter + 工作流说明）
│   ├── scripts/
│   │   ├── book_theme.py           # 共享页面主题模块（CSS/JS/骨架）
│   │   ├── extract_assets.py       # 从 PDF 抽图、压缩、转 base64
│   │   └── fix_braces.py           # 批量修正构建脚本 f-string 花括号
│   └── references/
│       ├── style-guide.md          # 页面样式与交互规范
│       └── troubleshooting.md      # 问题排查与可复用经验
└── edu-echo-page/
    ├── SKILL.md                    # Skill 入口（工作流 + 核心规则）
    ├── assets/
    │   └── page_template.html      # 学习页模板（含 Web Audio 连播引擎）
    ├── scripts/
    │   ├── build_audio.py          # 逐句/逐词合成 mp3 并上传，产出 audio_map.json
    │   └── build_page.py           # content.json + audio_map.json → 自包含 HTML
    └── references/
        ├── player-engine.md        # 播放引擎规范（自动播放策略坑与三级兜底）
        └── content-guide.md        # content.json 结构、内容处理与交付检查清单
```

`course-md-to-srt` 的目录结构：

```
course-md-to-srt/
├── SKILL.md                        # Skill 入口（输入判定 + 三步流程 + 分段规则 + 踩坑记录）
└── scripts/
    ├── build_srt.py                # md「# 原文」→ SRT：重分段、按字数比例分时、碎片修复、批量 + zip
    └── verify_srt.py               # 交付校验：段号/时间戳/重叠/零时长/与原文逐词一致
```

`md2ppthtml` 的目录结构：

```
md2ppthtml/
├── SKILL.md                        # Skill 入口（四条硬约束 + 五步工作流 + 边界）
├── assets/
│   ├── deck-template.html          # 单文件 deck 引擎（1920×1080 自适应缩放/翻页/页脚页码）
│   └── skeletons.html              # L1–L11 页面原型片段（封面/结论/对比/流程/象限/时间线…）
├── scripts/
│   └── check_deck.py               # 交付前硬质检（自包含、画布、页数、交互、密度）
└── references/
    ├── layout-playbook.md          # 文章类型 → 版式原型路由 + 每原型硬规格
    ├── prompt-patterns.md          # 可复用触发句 + 应拒绝/改道清单
    ├── quality-checklist.md        # A 组硬检 + B 组人工检
    └── examples.md                 # 输入 → 输出页序对照、错误示范
```

`md-book-index` 的目录结构：

```
md-book-index/
├── SKILL.md                        # Skill 入口（工作流 + 配置 reference + 故障排查表）
├── package.json / package-lock.json # 仅依赖 marked@12.0.2（构建期）
├── scripts/
│   ├── survey.js                   # 扫源文件夹：文件数、字数、H1/释题/表格/代码块统计
│   ├── build.js                    # 配置 + Markdown → 单个 index.html
│   └── verify.js                   # headless Chromium + CDP，21 项功能与移动端检查
├── assets/
│   └── template.html               # 阅读站模板（书架 / 搜索 / 目录 / 主题 / 字号 / 音频坞）
├── presets/
│   └── agent-design-patterns.json   # 51 篇课程的真实配置，也是完整 schema 样例
└── references/
    └── process-notes.md            # 原始调研数据、分架决策与踩坑记录
```

`course-pic2-md` 的目录结构：

```
course-pic2-md/
├── SKILL.md                        # Skill 入口（五步流程 + 读草稿规则 + 交付自检）
├── scripts/
│   ├── slice_images.py             # 解压取图 + 洗浅色水印 + 1200/800 重叠切片，产出 manifest.json
│   ├── ocr_slices.py               # 逐切片 OCR（mediakit / rapidocr / tesseract），断点续跑 / 并发 / 失败清单
│   ├── build_draft.py              # 坐标重建：按切片中心择优去重、行/段合并（行距自适应）、字符级橙色判色、gap 报告
│   ├── crop_figures.py             # 检测结构图/流程图/表格区域并裁图，产出 figures.json
│   ├── pdf_images.py               # 从"单页内嵌长图"的 PDF 抽图，并报告哪些 PDF 有文字层
│   └── draft_to_md.py              # 草稿→交付 md：合并主篇/续页、剔 App UI、插图示、图内乱码行转裁图、按讲编号
└── references/
    └── pipeline-tuning.md          # 参数表（切片、去水印、pitch、加粗阈值）+ 11 条踩坑记录
```

## 安装

将需要的 Skill 目录复制到 Agent 的用户 Skill 目录（路径以 `workspace/.user_skills`
结尾）下即可：

```bash
cd ~/.doubao/agent_mode/workspace/.user_skills   # 路径随环境而异
git clone https://github.com/jasonadu/my-skills.git /tmp/my-skills
cp -r /tmp/my-skills/bilingual-reading ./
```

也可以只克隆单个目录后整体放入。Skill 被加载后，Agent 会根据 `SKILL.md`
frontmatter 中的 `name` 与 `description` 自动判断触发场景。

## 依赖

- Python 3.8+
- `bilingual-reading` 需要：PyMuPDF（`fitz`）、Pillow
- `course-md-to-srt` 需要：无第三方依赖（仅 Python 标准库）
- `edu-echo-page` 需要：edge-tts（合成美音 mp3），发布时另需 `lark-cli`
- `md2ppthtml` 无第三方依赖（质检脚本只用 Python 标准库），产物需用浏览器打开演示
- `md-book-index` 需要：Node.js ≥ 18（`verify.js` 需 ≥ 22），构建前在该目录执行一次 `npm install`（安装 `marked@12.0.2`），验证需要本机 Chromium / Edge / Chrome
- `course-pic2-md` 需要：numpy、Pillow（PDF 源另需 PyMuPDF），加一个 OCR 引擎——MediaKit CLI（`mediakit-cli image image-ocr`，有免费额度）或 RapidOCR（`pip install rapidocr onnxruntime`，Apache-2.0，纯 CPU 无限量）或 Tesseract（`tesseract-ocr` + `chi_sim` 语言包，仅兜底）；长图超过 OCR 上限（长边 3840 / 短边 2160 / 10MB）必须先切片

```bash
pip install PyMuPDF Pillow edge-tts numpy
pip install rapidocr onnxruntime       # 仅 course-pic2-md 的离线 OCR 引擎需要
cd md-book-index && npm install          # 仅 md-book-index 需要
```

## 开发与校验

新增或修改 Skill 后，可用校验脚本检查 frontmatter 与命名规范：

```bash
python3 /path/to/skill-creator-for-work/scripts/quick_validate.py bilingual-reading
```

规范要点：

- 每个 Skill 一个目录，目录名小写连字符（hyphen-case），与 frontmatter 的 `name` 一致；
- `SKILL.md` 必须包含 YAML frontmatter，且仅含 `name`、`description` 等允许字段；
- 可执行脚本放 `scripts/`，按需加载的文档放 `references/`，输出用素材放 `assets/`；
- Skill 目录内不添加 README、CHANGELOG 等额外说明文件。
