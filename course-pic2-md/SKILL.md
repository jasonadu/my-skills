---
name: course-pic2-md
description: 把课程文章的长截图（压缩包、图片文件夹，或"单页内嵌一张长图"的 PDF）解析成逐讲 Markdown 原文，保持图里的标题层级、重点加粗、编号列表与图表位置，并把结构图裁出来就地插图。用户说"提取压缩包里的图片，解析内容，保持格式，输出 md"、"把这些课程长图/讲义 PDF 转成 md"、"长截图转文字并保留排版"、"一讲一篇拆出 md"时使用。有真实文字层的 PDF/Word/在线文档不走这里（走 pdf/word/lark-doc）；不负责建 index 阅读站（走 md-book-index）。
---

# 课程长图 → Markdown

把一组手机长截图（一讲一张或一讲两张续页）还原成结构可用的 Markdown 原文，图示另存并就地插图。

## 适用范围与边界

做：解压取图（含"单页 PDF 内嵌长图"）→ 洗水印 → 切片 → OCR → 按坐标重建段落 → 裁图示 → 合并主篇/续页 → 写逐讲 md → 质检。
不做：PDF/Word 解析、在线文档读写、建 index 阅读站、批量 base64 内嵌图片。
用户只要求"输出 md"时就交 md；不要顺手加附录页、缩略图、改 book.config.json 的 groups。要多做一步先问。

## 一、准备

需要的工具：`unzip`（或 Python 标准库）、Python 3.8+、`numpy`、`Pillow`，以及一个 OCR 引擎（三选一，见下）。

**长图必须切片**：OCR 普遍对超长图不友好（MediaKit 明确限制长边 ≤3840、短边 ≤2160、单文件 <10MB），1080×7000~18000 必然超限，没有例外。

三个引擎都返回行级坐标，`build_draft.py` 只认统一的 `ocr_result` 结构，换引擎不用改重建逻辑：

| 引擎 | 安装 | 特点 |
|---|---|---|
| `mediakit`（默认） | 平台自带 `mediakit-cli` | 识别最稳，带坐标；有免费额度，额度耗尽时返回 error JSON |
| `rapidocr` | `pip install rapidocr onnxruntime` | Apache-2.0，ONNX + PP-OCR 模型，纯 CPU 离线，无额度限制，切片内误差最小，**量产首选** |
| `tesseract` | `apt install tesseract-ocr tesseract-ocr-chi-sim` | Apache-2.0，零 Python 依赖；中文小字与彩色底明显弱（会出现"你安吉这桩"这类乱码），只做兜底 |

从 PDF 起步时先抽图（`pdf_images.py` 会顺便告诉你哪些 PDF 有文字层，有文字层的直接抽文字，不要 OCR）：

```bash
python3 scripts/pdf_images.py --pdf-dir 文章 --out 原图
```

```bash
python3 scripts/slice_images.py --zip 课程.zip --work work     # 或 --src 图片/
python3 scripts/ocr_slices.py  --work work                     # 默认 mediakit
python3 scripts/ocr_slices.py  --work work --engine rapidocr   # 无额度时用这个
python3 scripts/build_draft.py --work work --out draft
python3 scripts/crop_figures.py --work work --out 图片/图示
```

四步产出：`work/manifest.json`、`work/ocr/*.json`、`draft/NN-*.md` + `draft/_report.txt`、`图片/图示/*.jpg` + `figures.json`。

最后一步把草稿变成交付 md（合并续页、剔 UI、插图示、按讲编号）：

```bash
python3 scripts/draft_to_md.py --work work --draft draft --out 交付md \
    --figdir 图片/图示 --figs figures.json --src-dir 文章
```

`draft_to_md.py` 里有两个和"水印/结构图"相关的关键规则，改之前先读 `references/pipeline-tuning.md`：
水印白名单（浅灰 + 浅粉两套判据）与"图内文字转裁图"（无句读的短标签行 → 裁原图区域，替掉乱码行）。

耗时参考（本机 CPU，1080×1200 切片）：mediakit ≈2s/片，rapidocr ≈2.4s/片（含一次模型加载，之后按片累加），tesseract ≈0.6s/片。一张长图 15~25 片，一门课 10 张约 6~10 分钟。放后台跑或 `--only N` 分批，别让单条命令超时。

OCR 结果按切片缓存，断了直接重跑同一条命令就续上；额度/网络问题只在 `work/ocr/_errors.txt` 里留清单。

## 二、读草稿，别照抄

`draft/NN-*.md` 每段一行，行首是 `[kind|y0-y1]`：

- `[h2|…]` 只是"这一行字高 ≥52px"的猜测。**短行、无句末标点、前后留白大**的行自己升级成 `##` 或 `###`。
- `[p|…]` 正文，`**…**` 是原文的橙色重点色文字，保留它是这套流程"保持格式"的核心。
- `[cap|…]` 灰字，多半是图注，写成 `*图为……*` 斜体。
- `draft/_report.txt` 里的 **未覆盖文字带** 必须逐条回原图裁一条看一眼：说明那里有字但 OCR 没读到（切片截断、图形内文字、白字彩底）。没补齐就写 md，一定缺句。

## 三、图示怎么处理

图形区域（金字塔、漏斗、矩阵、树状图、流程图）里的文字会被 OCR 按 x 顺序拼成一行乱码，例如 `G纵向结构子结构ABC`、`A1A2A3B1B2B3C1C2C3`。规则：

1. 从 `figures.json` 拿 y 范围，打开 `图片/图示/NN-figureK.jpg` 亲眼看图。
2. md 里就地插图，路径用相对路径 `![说明](图片/图示/NN-figureK.jpg)`，图下补一行 `*图为……*`。
3. 图内文字只写图上真有的内容，用列表/表格/缩进表达层级（金字塔用"由上到下"的列表），不要凭空补解释。
4. 裁图边界不对（切掉半张图）就回 `crop_figures.py --pad` 加大边距重裁，宁可多留白。

## 四、写最终 md

- **一讲一篇**。`xxx2.jpg` 这种续页并进同一篇，不要输出碎片文件；顺序按 `manifest.json` 的 index。
- 文件名 `NN｜标题.md`（数字前缀 + 全角竖线），标题取图里的一级标题，便于后续 md-book-index 分组。
- 结构：一级标题用 `#`，图内小标题 `##`，层级条目 `**1.**`/`- `。原文用"1."开头的列表就还原成有序列表，别塞进段尾。
- 删除 UI 噪声：状态栏时间（`8:35`）、电量（`83%`，OCR 常读成 `Δ83%`）、播放条、返回箭头、"用户留言/写留言"、点赞数、"试听"/"讲义"角标。脚本已过滤纯符号块和时间/百分比，广告位与"相关推荐"保留为普通文字，不要当噪声删掉正文。
- OCR 错字集中在这一类，逐条改：同音字（为正→为止）、漏字（拆解一→拆解一下）、引号成对缺失、`—一`→`——`。改的时候不要顺手改写措辞，保持作者原话。
- md 交付目录通常就是 `图片/图示/` 的父目录，保证 `图片/图示/xx.jpg` 相对路径成立。

## 五、交付前自检

逐篇过一遍，下面任何一条不过就回去修：

1. 每篇的开头和结尾是否完整（没有半句开头、没有被截断的最后一段）。
2. `draft/_report.txt` 的未覆盖文字带是否都补过。
3. 加粗是否落在完整的句子或短语上（不是 `1**.从杯子方面**` 这种错位）。
4. 每个 `![...]` 都能打开，且图注与图内容对得上。
5. 正文里有没有残留图内文字乱码（连续单字母+数字的组合是典型信号）。
6. `grep -n "请勿\|免费使用\|仅供学习"` 应为空——水印没洗干净。
7. 某一段明显读不通（"很多与以ル，内月云，以划主岁的解决方案"这种）时，换另一个引擎单独重跑这一片再对照：
   `ocr_slices.py --work work --engine rapidocr --only N`，然后重跑 `build_draft.py`。两个引擎的错法不同，对照一眼就能定。

## 六、交给下游

用户要阅读页时再走 `md-book-index`：md 放 `dist/<大分类>/<中分类>/<小分类>/`，图示留在同目录 `图片/图示/`，md 内用相对路径引用；不要批量转 base64，也不要为了让图显示而新增附录页。

参数表与踩坑细节见 `references/pipeline-tuning.md`。
