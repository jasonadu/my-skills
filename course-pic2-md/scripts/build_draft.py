#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把切片 OCR 结果按几何位置重建成"带标记的段落草稿"。

用法:
  python3 build_draft.py --work work --out draft
  python3 build_draft.py --work work --out draft --only 3

输出:
  draft/<NN>-<name>.md      每张长图一份草稿，每段一行、行首带标记
                            [h2|y0-y1] 疑似大标题   [p|y0-y1] 正文段落
                            [cap|y0-y1] 疑似灰色图注
                            段内 **…** 是"橙色重点句"（还原原文的强调）
  draft/_report.json        每张图的统计：行距中位数、块数、未覆盖文字带（gaps）、图注/标题分布
  draft/_report.txt         人读版报告

输出怎么用（关键，不要跳过）:
  1. gaps 非空 = 有文字没被任何 OCR 块覆盖，多半是切片边界截断或 OCR 漏读，
     按 y 坐标回原图裁一条读一眼补齐。
  2. [h2] 只是"字号大"的猜测；短行、无标点、前后留白大的行也要人工升成 ## / ###。
  3. 图形区域（图表/流程图/思维导图）里的文字会被 OCR 拼成一行乱码（如
     "G纵向结构子结构ABC"），必须交给 crop_figures.py 裁图后肉眼转录，不能直接当正文。
"""
import argparse, json, os, re, statistics, warnings
import numpy as np

warnings.filterwarnings('ignore', category=RuntimeWarning)
from PIL import Image

SYMBOLS = set('个↑←→丨|·、')


def dedup_text(t):
    """同一段里 OCR 重复读到的相邻片段（切片重叠造成）折叠掉。"""
    changed = True
    while changed:
        changed = False
        n = len(t)
        for L in range(min(60, n // 2), 7, -1):
            hit = False
            for i in range(0, n - L):
                seg = t[i:i + L]
                j = t.find(seg, i + 1)
                if j != -1 and j - i <= L + 15:
                    t = t[:j] + t[j + L:]
                    changed = hit = True
                    break
            if hit:
                break
    return t


def load_blocks(item, ocr_dir, step):
    cands = []
    for i, sl in enumerate(item['slices']):
        base = os.path.splitext(os.path.basename(sl['path']))[0]
        js = os.path.join(ocr_dir, base + '.json')
        if not os.path.exists(js):
            continue
        try:
            d = json.load(open(js))
        except Exception:
            continue
        for b in d.get('ocr_result', []) or []:
            c = (b.get('content') or '').strip()
            if not c:
                continue
            h = b['bottom_right_y'] - b['top_left_y']
            if h < 6:
                continue
            top, bottom = b['top_left_y'], b['bottom_right_y']
            edge = min(top, (item['slices'][i]['y1'] - item['slices'][i]['y0']) - bottom)
            cands.append(dict(x0=b['top_left_x'], x1=b['bottom_right_x'],
                              y0=sl['y0'] + top, y1=sl['y0'] + bottom, h=h,
                              content=c, conf=b.get('confidence', 0),
                              edge=edge, sl=i))
    # 同一行同一段文字被多片读到 -> 取"离切片边界最远"的那份（最完整）
    groups = []
    for b in sorted(cands, key=lambda b: (b['y0'], b['x0'])):
        for g in groups:
            if abs(b['y0'] - g[0]['y0']) < 20 and \
               min(b['x1'], g[0]['x1']) - max(b['x0'], g[0]['x0']) > \
               0.25 * min(b['x1'] - b['x0'], g[0]['x1'] - g[0]['x0']):
                g.append(b)
                break
        else:
            groups.append([b])
    picked = []
    for g in groups:
        g.sort(key=lambda b: (-b['edge'], -len(b['content']), -b['conf']))
        picked.append(g[0])
    return picked


def filter_blocks(blocks, arr):
    keep = []
    h_img, w_img = arr.shape[:2]
    for b in blocks:
        c = b['content']
        if b['y0'] < 200 and b['x0'] < 130 and re.match(r'^\d{1,2}[:：]\d{2}$', c):
            continue                                   # 状态栏时间
        if b['y0'] < 200 and re.match(r'^[^\d]{0,3}\d{1,3}\s*%$', c):
            continue                                   # 电量（OCR 常把图标读成 Δ/+ 之类的前缀）
        if re.search(r'\d{1,2}:\d{2}\s*\d+(\.\d+)?\s*MB', c):
            continue                                   # 音频播放条（时间 + 文件大小）
        if not re.search(r'[0-9A-Za-z\u4e00-\u9fa5]', c):
            continue                                   # 纯符号：返回箭头/装饰/电量图标
        crop = arr[max(0, b['y0']):min(h_img, b['y1']), max(0, b['x0']):min(w_img, b['x1'])]
        if crop.size == 0:
            continue
        if (crop.reshape(-1, 3).mean(1) < 215).sum() < 110:
            continue                                   # 几乎没有墨迹
        keep.append(b)
    keep.sort(key=lambda b: (b['y0'], b['x0']))
    return keep


def char_colors(arr, b):
    crop = arr[max(0, b['y0']):b['y1'], max(0, b['x0']):b['x1']].astype(np.int16)
    n = len(b['content'])
    if crop.size == 0:
        return [False] * n, (80, 80, 80)
    r, g, bl = crop[:, :, 0], crop[:, :, 1], crop[:, :, 2]
    dark = crop.mean(2) < 215
    orange = (r > 160) & (g > 80) & (g < 190) & (bl < 130) & ((r - bl) > 70)
    prof = np.where(dark, orange.astype(np.float32), np.nan)
    with np.errstate(invalid='ignore'):
        colf = np.nan_to_num(np.nanmean(prof, axis=0))
    w = int(colf.shape[0]) if colf.ndim else 0
    flags = []
    for i in range(n):
        a = int(i * w / max(1, n)); e = max(a + 1, int((i + 1) * w / max(1, n)))
        seg = colf[a:min(e, w)]
        flags.append(bool(seg.size and seg.mean() > 0.45))
    px = crop.reshape(-1, 3)
    d = px[px.mean(1) < 215]
    mean = tuple(int(v) for v in d.mean(0)) if len(d) else (80, 80, 80)
    return flags, mean


def lines_of(blocks):
    lines = []
    for b in blocks:
        yc = (b['y0'] + b['y1']) / 2
        for ln in lines:
            if ln['y0'] - 12 < yc < ln['y1'] + 12:
                ln['items'].append(b)
                ln['y0'] = min(ln['y0'], b['y0']); ln['y1'] = max(ln['y1'], b['y1'])
                ln['h'] = max(ln['h'], b['h'])
                break
        else:
            lines.append(dict(y0=b['y0'], y1=b['y1'], h=b['h'], items=[b]))
    for ln in lines:
        clean = []
        for b in sorted(ln['items'], key=lambda b: b['x0']):
            prev = clean[-1] if clean else None
            if prev and (b['content'].replace(' ', '') in prev['content'].replace(' ', '')
                         or (b['content'][:6] == prev['content'][:6] and abs(b['y0'] - prev['y0']) < 8)):
                if len(b['content']) > len(prev['content']):
                    clean[-1] = b
                continue
            clean.append(b)
        ln['items'] = clean
        ln['gray'] = all(abs(m[0] - m[1]) < 14 and abs(m[1] - m[2]) < 14 and 120 < m[0] < 205
                         for m in [bb['mean'] for bb in clean])
    lines.sort(key=lambda l: l['y1'])
    return lines


def render(para):
    chars = []
    for ln in para:
        for b in ln['items']:
            chars += list(zip(b['content'], b['colors']))
    out, i = '', 0
    while i < len(chars):
        if chars[i][1]:
            j, buf = i, ''
            while j < len(chars) and chars[j][1]:
                buf += chars[j][0]; j += 1
            out += ('**' + buf.strip() + '**') if len(buf.strip()) >= 4 else buf
            i = j
        else:
            out += chars[i][0]; i += 1
    t = re.sub(r'\s+', ' ', out).strip()
    return dedup_text(t).replace('—一', '——')


def gaps(blocks, arr, min_h=40):
    """找出"有墨迹但没有文本块覆盖"的行带 —— 多半是漏读的文字或图形。"""
    h, w = arr.shape[:2]
    dark = (arr.mean(2) < 215)
    covered = np.zeros(h, dtype=bool)
    for b in blocks:
        covered[max(0, b['y0']):min(h, b['y1'])] = True
    rowdark = dark.sum(1)
    flag = (rowdark > max(8, int(w * 0.03))) & (~covered)
    bands, y = [], 0
    while y < h:
        if flag[y]:
            y0 = y
            while y < h and (flag[y] or (flag[max(0, y - 12):min(h, y + 12)].any())):
                y += 1
            if y - y0 >= min_h:
                if bands and y0 - bands[-1][1] < 40:
                    bands[-1][1] = int(y)
                else:
                    bands.append([int(y0), int(y)])
        else:
            y += 1
    return bands


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--work', default='work')
    ap.add_argument('--out', default='draft')
    ap.add_argument('--only', type=int)
    args = ap.parse_args()

    man = json.load(open(os.path.join(args.work, 'manifest.json')))
    os.makedirs(args.out, exist_ok=True)
    report = []

    for item in man['items']:
        if args.only and item['index'] != args.only:
            continue
        arr = np.array(Image.open(item['clean']))
        occ = os.path.join(args.work, 'ocr')
        blocks = filter_blocks(load_blocks(item, occ, man['step']), arr)
        for b in blocks:
            b['colors'], b['mean'] = char_colors(arr, b)
        lines = lines_of(blocks)
        dark = (arr.mean(2) < 215)
        for ln in lines:
            y0 = max(0, int(ln['y0'])); y1 = min(dark.shape[0], int(ln['y1']))
            xs = [b['x0'] for b in ln['items']] + [b['x1'] for b in ln['items']]
            x0 = max(0, min(xs)); x1 = min(dark.shape[1], max(xs))
            sub = dark[y0:y1, x0:x1]
            ln['ink'] = float(sub.mean()) if sub.size else 0.0
            nch = sum(len(b['content']) for b in ln['items'])
            nor = sum(sum(1 for f in b['colors'] if f) for b in ln['items'])
            ln['orange'] = nor / max(1, nch)
        # 行距与字号按"相对行高"自适应，兼容 1080 宽课程图与 720 宽 PDF 内嵌图
        med_h = statistics.median([l['h'] for l in lines]) if lines else 40
        diffs = [lines[i + 1]['y0'] - lines[i]['y0'] for i in range(len(lines) - 1)]
        diffs = [d for d in diffs if 0 < d < med_h * 2.5]        # 排除标题/插图造成的大间距
        pitch = statistics.median(diffs) if diffs else med_h * 1.45
        pitch = max(med_h * 1.05, min(med_h * 2.2, pitch))
        h2_thr = max(34.0, med_h * 1.3)

        inks = sorted(l['ink'] for l in lines if l['ink'] > 0.02)
        med_ink = inks[len(inks) // 2] if inks else 0.0
        for ln in lines:
            # 粗体行：墨迹密度明显高于中位数，且不是橙色强调句
            ln['bold'] = bool(med_ink and ln['ink'] > max(med_ink * 1.30, 0.25)
                              and ln['orange'] < 0.35)

        paras = []
        for ln in lines:
            prev = paras[-1][-1] if paras else None
            same = (prev is not None and ln['y0'] - prev['y0'] < pitch * 1.5
                    and ln['gray'] == prev['gray']
                    and ln['bold'] == prev['bold'])
            if same:
                paras[-1].append(ln)
            else:
                paras.append([ln])

        recs = []
        for p in paras:
            h = statistics.median([l['h'] for l in p])
            txt_probe = ''.join(b['content'] for l in p for b in l['items'])
            allbold = all(l['bold'] for l in p)
            if h >= h2_thr:
                kind = 'h2'
            elif allbold and len(txt_probe) <= 40 and not re.search(r'[。！？；]$', txt_probe):
                kind = 'h3'          # 同字号的加粗小标题（如「第一，魔鬼代言人…」）
            elif all(l['gray'] for l in p):
                kind = 'cap'
            else:
                kind = 'p'
            recs.append((kind, render(p), int(p[0]['y0']), int(p[-1]['y1'])))

        name = item['name']
        with open(os.path.join(args.out, f'{item["index"]:02d}-{name}.md'), 'w') as fh:
            fh.write(f'# {name}\n\n')
            for kind, txt, y0, y1 in recs:
                if txt:
                    fh.write(f'[{kind}|{y0}-{y1}] {txt}\n\n')

        g = gaps(blocks, arr)
        stat = dict(index=item['index'], name=name, size=item['size'], pitch=int(pitch),
                    blocks=len(blocks), paras=len(recs),
                    h2=sum(1 for r in recs if r[0] == 'h2'),
                    cap=sum(1 for r in recs if r[0] == 'cap'), gaps=g)
        report.append(stat)
        print(f'[{item["index"]}] {name}: {len(blocks)} blocks, {len(recs)} paras, '
              f'pitch={int(pitch)}, gaps={len(g)}')

    json.dump(report, open(os.path.join(args.out, '_report.json'), 'w'), ensure_ascii=False, indent=1)
    with open(os.path.join(args.out, '_report.txt'), 'w') as fh:
        for s in report:
            fh.write(f'{s["index"]:02d} {s["name"]}  {s["size"][0]}x{s["size"][1]}\n'
                     f'   blocks={s["blocks"]} paras={s["paras"]} h2={s["h2"]} cap={s["cap"]} '
                     f'pitch={s["pitch"]}\n')
            if s['gaps']:
                fh.write('   未覆盖文字带: ' + ', '.join(f'{a}-{b}' for a, b in s['gaps']) + '\n')
    print(f'report -> {os.path.join(args.out, "_report.txt")}')


if __name__ == '__main__':
    main()
