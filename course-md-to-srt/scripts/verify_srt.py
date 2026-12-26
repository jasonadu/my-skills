#!/usr/bin/env python3
"""校验 SRT：段号连续、时间戳格式、无重叠倒挂、无零时长，并与源 md 原文逐词比对。

    python3 verify_srt.py out.srt --src in.md
"""
import argparse
import re
import sys

CUE_RE = re.compile(r"^\[([\d:]+)\s*-\s*([\d:]+)\]\s?(.*)$")
STAMP_RE = re.compile(r"^(\d\d:\d\d:\d\d,\d{3}) --> (\d\d:\d\d:\d\d,\d{3})$")


def to_ms(stamp):
    h, m, rest = stamp.split(":")
    s, ms = rest.split(",")
    return (int(h) * 3600 + int(m) * 60 + int(s)) * 1000 + int(ms)


def norm(s):
    return re.sub(r"\s+", " ", s).strip()


def original_text(md_path):
    text = open(md_path, encoding="utf-8").read()
    idx = text.find("\n# 原文")
    sec = text[idx:] if idx >= 0 else text
    parts = [norm(m.group(3)) for m in (CUE_RE.match(l.strip()) for l in sec.split("\n")) if m]
    return " ".join(parts)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("srt")
    ap.add_argument("--src", help="源 md，用于逐词一致性比对")
    args = ap.parse_args()

    blocks = open(args.srt, encoding="utf-8").read().strip().split("\n\n")
    errors, prev_end, durs = [], -1, []
    for i, block in enumerate(blocks, 1):
        lines = block.split("\n")
        if lines[0] != str(i):
            errors.append(f"#{i} 段号错误: {lines[0]!r}")
        if len(lines) < 3:
            errors.append(f"#{i} 缺少文本行")
            continue
        m = STAMP_RE.match(lines[1])
        if not m:
            errors.append(f"#{i} 时间戳格式错误: {lines[1]!r}")
            continue
        a, b = to_ms(m.group(1)), to_ms(m.group(2))
        if b <= a:
            errors.append(f"#{i} 时长为 0 或负: {lines[1]}")
        if a < prev_end:
            errors.append(f"#{i} 与上一条重叠/倒挂: {lines[1]}")
        prev_end = b
        durs.append(b - a)

    total = blocks[-1].split("\n")[1].split(" --> ")[-1] if blocks else "-"
    print(f"{args.srt}: {len(blocks)} 条 | 最长 {max(durs)/1000:.2f}s | 均 {sum(durs)/len(durs)/1000:.2f}s | 尾 {total}")
    if args.src:
        same = norm(" ".join(b.split("\n", 2)[2] for b in blocks)) == original_text(args.src)
        print("文字与原文一致:", same)
        if not same:
            errors.append("文字与原文不一致")
    if errors:
        print(f"✗ {len(errors)} 处问题")
        for e in errors[:20]:
            print("  -", e)
        sys.exit(1)
    print("✓ 全部校验通过")


if __name__ == "__main__":
    main()
