#!/usr/bin/env python3
"""md2ppthtml 交付前硬质检（A 组检查）。

用法:
    python3 scripts/check_deck.py path/to/deck.html

退出码: 0 = 通过（可能有 WARN），1 = 存在 FAIL。
"""
import re
import sys

FAILS = []
WARNS = []


def fail(code, msg):
    FAILS.append(f"[FAIL {code}] {msg}")


def warn(code, msg):
    WARNS.append(f"[WARN {code}] {msg}")


def strip_tags(html: str) -> str:
    html = re.sub(r"<script[\s\S]*?</script>", " ", html, flags=re.I)
    html = re.sub(r"<style[\s\S]*?</style>", " ", html, flags=re.I)
    html = re.sub(r"<!--[\s\S]*?-->", " ", html)
    html = re.sub(r"<[^>]+>", " ", html)
    return re.sub(r"\s+", " ", html)


def main(path: str) -> int:
    with open(path, encoding="utf-8") as f:
        html = f.read()

    # A1 单文件自包含
    if re.search(r"<link[^>]+rel=[\"']?stylesheet", html, re.I):
        fail("A1", "存在外部样式表 <link rel=stylesheet>，必须内联")
    if re.search(r"<script[^>]+\bsrc\s*=", html, re.I):
        fail("A1", "存在外部脚本 <script src=>，必须内联")
    if re.search(r"<img[^>]+src=[\"'](?!data:)", html, re.I):
        warn("A1", "存在非 data: 图片引用，deck 需可离线打开")
    if re.search(r"@import\s+url\(", html):
        fail("A1", "CSS 使用 @import 外链")

    # A2 画布规格
    if not re.search(r"1920", html) or not re.search(r"1080", html):
        fail("A2", "未声明 1920×1080 画布")
    if not re.search(r"viewport", html, re.I):
        warn("A2", "缺少 viewport meta")

    # A3 页数（先剔除注释，避免注释里的示例标签被计入）
    clean = re.sub(r"<!--[\s\S]*?-->", " ", html)
    slides = re.findall(r"<section[^>]*class=[\"'][^\"']*\bslide\b", clean, re.I)
    n = len(slides)
    if n < 6:
        fail("A3", f"页数 {n} < 6，已退化为摘要式排版")
    elif n > 20:
        warn("A3", f"页数 {n} > 20，偏多，考虑合并过程细节页")

    # A4 翻页交互
    if not re.search(r"addEventListener\(\s*['\"]keydown|onkeydown|ArrowRight|PageDown", html):
        fail("A4", "未发现键盘翻页逻辑")

    # A5 缩放
    if not re.search(r"scale\(|transform\s*:", html):
        fail("A5", "未发现缩放/自适应逻辑")

    # A6 页脚页码
    if not re.search(r"foot-page|slide-foot", html) and not re.search(r"\d{1,2}\s*/\s*\d{1,2}", html):
        fail("A6", "未发现页脚页码")

    # A7 占位符
    for token in ("TODO", "lorem", "LOREM", "TBD"):
        if token in html:
            fail("A7", f"残留占位符 {token}")
    if re.search(r"XXX", html):
        fail("A7", "残留占位符 XXX")

    # A8 单页正文密度
    body = re.sub(r"<script[\s\S]*?</script>|<style[\s\S]*?</style>|<!--[\s\S]*?-->", " ", html, flags=re.I)
    sections = re.split(r"<section[^>]*class=[\"'][^\"']*\bslide\b", body, flags=re.I)[1:]
    for i, sec in enumerate(sections, 1):
        text = strip_tags(re.sub(r"<svg[\s\S]*?</svg>", " ", sec, flags=re.I))
        # 去掉脚本注入的页脚文案
        text = re.sub(r"\b\d{1,2}\s*/\s*\d{1,2}\b", "", text)
        zh = len(re.findall(r"[\u4e00-\u9fff]", text))
        if zh > 220:
            warn("A8", f"第 {i} 页中文 {zh} 字 > 220，疑似摘要搬运")

    # A9 标题长度
    for i, m in enumerate(re.finditer(r"<h1[^>]*>([\s\S]*?)</h1>", html, re.I), 1):
        t = strip_tags(m.group(1)).strip()
        if len(t) > 26:
            warn("A9", f"标题 #{i} 长度 {len(t)} > 26：{t[:30]}…")

    # B4 结构多样性（提示性）
    kinds = sum(
        1
        for pat in (r"deck-table", r"<svg", r"formula", r"kpi", r"<table")
        if re.search(pat, html, re.I)
    )
    if kinds < 2:
        warn("B4", "提炼结构偏少（表格/SVG/公式/数字墙），检查是否只是卡片堆叠")

    print(f"deck: {path}")
    print(f"slides: {n}")
    for w in WARNS:
        print(w)
    for f in FAILS:
        print(f)
    print("RESULT:", "PASS" if not FAILS else "FAIL")
    return 1 if FAILS else 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(1)
    sys.exit(main(sys.argv[1]))
