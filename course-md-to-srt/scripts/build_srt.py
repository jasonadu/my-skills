#!/usr/bin/env python3
"""从课程/直播纪要 md 的「# 原文」章节生成英文 SRT，并按长度重新分段。

单文件：
    python3 build_srt.py in.md -o out.srt
批量（输出 ASCII 文件名，可同时打包 zip）：
    python3 build_srt.py a.md b.md --outdir ./srt --name W1_Lecture_English.srt W2_Lecture_English.srt --zip all.zip

可调阈值：--max-dur 13 --max-chars 160 --cap 15.5 --min-tail 45 --min-show 0.3
"""
import argparse
import math
import os
import re
import sys
import zipfile

# 不宜作为断点结尾的词（留在段尾会把词组拦腰截断）
BAD_TAIL = {
    "a", "an", "the", "and", "or", "but", "so", "to", "of", "in", "on", "at", "for", "with", "that",
    "this", "these", "those", "is", "are", "was", "were", "be", "been", "as", "if", "when", "while",
    "because", "you", "it", "we", "i", "they", "he", "she", "not", "do", "does", "did", "can",
    "could", "will", "would", "should", "may", "might", "must", "uh", "um", "my", "your", "our",
    "their", "its", "his", "her", "than",
}
# 下一段以这些词开头说明拆在了词组内部
BAD_HEAD = {
    "is", "are", "was", "were", "be", "been", "being", "to", "of", "in", "on", "at", "for", "with",
    "by", "as", "than", "that", "which", "who", "its", "his", "her", "their", "my", "your", "our",
    "not", "have", "has", "had",
}
MARKERS = ("uh ", "um ", "so ", "and ", "but ", "because ", "if ", "when ", " you know", "which ",
           "then ", "also ", "now ", "okay", "so that", "that's", "there ")

CUE_RE = re.compile(r"^\[([\d:]+)\s*-\s*([\d:]+)\]\s?(.*)$")
STAMP_RE = re.compile(r"^\d\d:\d\d:\d\d,\d{3} --> \d\d:\d\d:\d\d,\d{3}$")


def to_ms(stamp):
    parts = [int(x) for x in stamp.split(":")]
    while len(parts) < 3:
        parts.insert(0, 0)
    return (parts[0] * 3600 + parts[1] * 60 + parts[2]) * 1000


def fmt(ms):
    ms = int(ms)
    h, r = divmod(ms, 3600000)
    m, r = divmod(r, 60000)
    s, x = divmod(r, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{x:03d}"


def load_original(md_path):
    """读「# 原文」之后的 [mm:ss - mm:ss] 行；该章节不存在时退化为全文匹配。"""
    text = open(md_path, encoding="utf-8").read()
    idx = text.find("\n# 原文")
    sec = text[idx:] if idx >= 0 else text
    cues = []
    for line in sec.split("\n"):
        m = CUE_RE.match(line.strip())
        if m:
            cues.append([to_ms(m.group(1)), to_ms(m.group(2)),
                         re.sub(r"\s+", " ", m.group(3)).strip()])
    if not cues:
        sys.exit(f"[error] 未在 {md_path} 中找到 `[mm:ss - mm:ss] 文本` 形式的原文行")
    return cues


def repair_zero_duration(cues, min_show):
    """源转写常有「起始=结束」的碎片行；给一个能显示的最短时长并消除倒挂。"""
    n = len(cues)
    for i, c in enumerate(cues):
        if c[1] <= c[0]:
            c[1] = c[0] + 1
    for i, c in enumerate(cues):
        nxt = cues[i + 1][0] if i + 1 < n else c[0] + 3000
        if c[1] - c[0] <= 1:
            room = nxt - 100
            c[1] = min(c[0] + 1500, room) if room > c[0] else (nxt if nxt > c[0] else c[0] + 800)
    for i in range(1, n):
        if cues[i][0] < cues[i - 1][1]:
            cues[i - 1][1] = cues[i][0]
    for c in cues:
        if c[1] <= c[0]:
            c[1] = c[0] + 800
    return cues


def cut_score(txt, pos, target):
    left = txt[:pos].rstrip()
    right = txt[pos:].lstrip()
    score = -abs(pos - target) * 0.5
    if left.endswith((".", "?", "!")):
        score += 120
    elif left.endswith(","):
        score += 60
    elif left.endswith((";", ":")):
        score += 50
    if any(right.lower().startswith(mk) for mk in MARKERS):
        score += 45
    if left.split() and left.split()[-1].lower() in BAD_TAIL:
        score -= 60
    if right and right.split(" ", 1)[0].lower().strip(",.") in BAD_HEAD:
        score -= 55
    if len(left.split()) < 3 or len(right.split()) < 3:
        score -= 250
    return score


def split_text(txt, n):
    total, parts, start = len(txt), [], 0
    for k in range(1, n):
        target = round(total * k / n)
        win = max(40, int(total / n * 0.8))
        lo, hi = max(start + 1, target - win), min(total - 1, target + win)
        cands = [j for j in range(lo, hi + 1) if txt[j] == " " and txt[j - 1] != " "]
        if not cands:
            cands = [total - 1]
        cut = max(cands, key=lambda j: cut_score(txt, j + 1, target))
        parts.append(txt[start:cut].strip())
        start = cut + 1
    parts.append(txt[start:].strip())
    return [p for p in parts if p]


def split_cue(a, b, txt, n):
    parts = split_text(txt, n)
    if len(parts) < 2:
        return [[a, b, txt]]
    total, acc, res, cur = sum(len(p) for p in parts), 0, [], a
    for i, p in enumerate(parts):
        acc += len(p)
        end = b if i == len(parts) - 1 else a + round((b - a) * acc / total)
        if end <= cur:
            end = cur + 800
        res.append([cur, end, p])
        cur = end
    return res


def segment(cues, max_dur, max_chars, cap, min_tail, min_show):
    out = []
    for a, b, txt in cues:
        n = max(1, math.ceil((b - a) / max_dur), math.ceil(len(txt) / max_chars))
        if len(txt) // n < min_tail:
            n = max(1, len(txt) // min_tail)
        out.extend(split_cue(a, b, txt, n) if n >= 2 else [[a, b, txt]])

    # 按字数比例分配后仍偏长的段，继续拆
    for _ in range(4):
        nxt, changed = [], False
        for a, b, txt in out:
            if (b - a > cap or len(txt) > max_chars * 1.2) and len(txt) >= 70:
                n = max(2, math.ceil((b - a) / cap), math.ceil(len(txt) / max_chars))
                parts = split_cue(a, b, txt, n)
                changed = changed or len(parts) > 1
                nxt.extend(parts)
            else:
                nxt.append([a, b, txt])
        out = nxt
        if not changed:
            break

    # 同一秒内粘连的一串碎片：整体时间窗按字数均分
    need = int(min_show * 1000)
    out.sort(key=lambda x: x[0])
    i, n = 0, len(out)
    while i < n:
        if out[i][1] - out[i][0] >= need:
            i += 1
            continue
        k = i
        while k < n and out[k][1] - out[k][0] < need:
            k += 1
        w0 = out[i][0]
        w1 = out[k][0] if k < n else w0 + need * (k - i)
        span = max(w1 - w0, need * (k - i))
        tot = sum(len(out[t][2]) for t in range(i, k)) or 1
        acc, cur = 0, w0
        for t in range(i, k):
            acc += len(out[t][2])
            end = w1 if t == k - 1 else w0 + round(span * acc / tot)
            if end <= cur:
                end = cur + need
            out[t][0], out[t][1] = cur, end
            cur = end
        i = k

    # 消除重叠 / 倒挂
    for _ in range(6):
        touched = False
        for i in range(len(out) - 1):
            if out[i][1] > out[i + 1][0]:
                out[i + 1][0] = out[i][1]
                touched = True
            if out[i + 1][1] <= out[i + 1][0]:
                out[i + 1][1] = out[i + 1][0] + need
                touched = True
        if out and out[-1][1] <= out[-1][0]:
            out[-1][1] = out[-1][0] + need
            touched = True
        if not touched:
            break
    return out


def write_srt(path, cues):
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(f"{i}\n{fmt(a)} --> {fmt(b)}\n{t}\n" for i, (a, b, t) in enumerate(cues, 1)))


def ascii_stem(md_path):
    stem = os.path.splitext(os.path.basename(md_path))[0]
    slug = re.sub(r"[^0-9A-Za-z]+", "_", stem).strip("_")
    return slug or "output"


def main():
    ap = argparse.ArgumentParser(description="课程纪要 md → 英文 SRT（按长度重分段）")
    ap.add_argument("srcs", nargs="+", help="源 md 文件（可多个）")
    ap.add_argument("-o", "--out", help="单文件模式的输出 srt 路径")
    ap.add_argument("--outdir", help="批量模式的输出目录")
    ap.add_argument("--name", nargs="*", default=None, help="与 srcs 顺序对应的输出文件名（建议纯 ASCII）")
    ap.add_argument("--zip", help="输出 zip 路径（批量模式，装同一个文件夹内的产物）")
    ap.add_argument("--max-dur", type=float, default=13.0, help="单条时长上限，秒（默认 13）")
    ap.add_argument("--max-chars", type=int, default=160, help="单条字符上限（默认 160）")
    ap.add_argument("--cap", type=float, default=15.5, help="二次拆分硬上限，秒（默认 15.5）")
    ap.add_argument("--min-tail", type=int, default=45, help="拆分后每段最少字符（默认 45）")
    ap.add_argument("--min-show", type=float, default=0.3, help="最短显示时长，秒（默认 0.3）")
    args = ap.parse_args()

    if len(args.srcs) > 1 and not args.outdir:
        sys.exit("[error] 多文件请用 --outdir 指定输出目录（建议配 --name 指定 ASCII 文件名）")
    if args.name and len(args.name) != len(args.srcs):
        sys.exit("[error] --name 个数必须与源文件个数一致")
    outdir = args.outdir or (os.path.dirname(os.path.abspath(args.out)) if args.out else os.getcwd())
    os.makedirs(outdir, exist_ok=True)

    made = []
    for i, src in enumerate(args.srcs):
        cues = load_original(src)
        base = len(cues)
        cues = repair_zero_duration(cues, args.min_show)
        segmented = segment(cues, args.max_dur * 1000, args.max_chars,
                            args.cap * 1000, args.min_tail, args.min_show)
        if args.name:
            fname = args.name[i]
        elif args.out and len(args.srcs) == 1:
            fname = os.path.basename(args.out)
            outdir = os.path.dirname(os.path.abspath(args.out))
        else:
            fname = f"{ascii_stem(src)}_English.srt"
        if not fname.lower().endswith(".srt"):
            fname += ".srt"
        path = os.path.join(outdir, fname)
        write_srt(path, segmented)
        made.append(path)
        durs = [b - a for a, b, _ in segmented]
        total = segmented[-1][1]
        print(f"{fname}: {base} → {len(segmented)} 条 | 最长 {max(durs)/1000:.1f}s | "
              f"均 {sum(durs)/len(durs)/1000:.1f}s | 总长 {fmt(total)}")

    if args.zip:
        zpath = args.zip
        with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
            for p in made:
                z.write(p, arcname=os.path.basename(p))
        print(f"zip: {zpath} ({len(made)} files, {os.path.getsize(zpath)} bytes)")


if __name__ == "__main__":
    main()
