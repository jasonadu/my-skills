#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从长图里裁出"图形区域"（结构图/流程图/思维导图/示意图），供肉眼转录。

用法:
  python3 crop_figures.py --work work --out 图片/图示            # 全量
  python3 crop_figures.py --work work --out 图片/图示 --only 3   # 只看第 3 张
  python3 crop_figures.py --work work --list                     # 只报告不裁图

输出:
  图片/图示/<NN>-figure<k>.jpg   裁图（已洗掉浅色水印）
  figures.json                  {name: [[y0,y1],...]}，按 y 排序，用来定位插图位置

为什么要单独裁:
  OCR 会把图形里的方框文字按 x 顺序拼成一行（例如 "G纵向结构子结构ABC"、"A1A2A3…"），
  直接当正文写进去就是乱码；图形本身又必须保留在 md 里，所以裁图 + 人工转录结构
  （列表 / 表格 / 树形）两条腿一起落地。

检测三路合一，宁多勿漏:
  1) 大面积高饱和色块行（蓝/绿/黄方框）
  2) 长横线（>=120px 连续深色）—— 白底流程图、树状图、表格线
  3) 大段"无文字"留白里仍有墨迹的行带（图注之外的图形）
  裁完必须开图确认边界，切掉半个图比多留白更糟。
"""
import argparse, json, os, re
import numpy as np
from PIL import Image


def safe(name):
    return re.sub(r'[^\u4e00-\u9fa5A-Za-z0-9]+', '_', name).strip('_')


def dw(im):
    a = np.array(im.convert('RGB')).astype(np.int16)
    mx, mn = a.max(2), a.min(2)
    a[(mx > 212) & ((mx - mn) < 20)] = [255, 255, 255]
    return Image.fromarray(a.astype(np.uint8))


def color_bands(arr):
    px = arr.astype(np.int16)
    r, g, b = px[:, :, 0], px[:, :, 1], px[:, :, 2]
    mx, mn = px.max(2), px.min(2)
    orange = (r > 160) & (g > 80) & (g < 190) & (b < 130) & ((r - b) > 70)
    color = ((mx - mn) > 55) & (~orange)
    rc = color.sum(1)
    thr = max(150, int(arr.shape[1] * 0.22))
    m = rc > thr
    bands, y, h = [], 0, arr.shape[0]
    while y < h:
        if m[y]:
            y0 = y
            while y < h and (m[y] or m[max(0, y - 30):min(h, y + 55)].any()):
                y += 1
            if y - y0 > 50:
                bands.append([y0, y])
        else:
            y += 1
    return bands


def run_bands(arr):
    g = np.array(Image.fromarray(arr.astype(np.uint8)).convert('L'))
    h, w = g.shape
    m = g < 200
    rows = np.zeros(h, dtype=np.int32)
    for y in range(0, h, 3):
        row = m[y]
        idx = np.flatnonzero(np.diff(np.concatenate([[0], row.view(np.int8), [0]])))
        if idx.size >= 2:
            lens = idx[1::2] - idx[0::2]
            rows[y] = lens.max()
    flag = rows >= 120
    bands, y = [], 0
    while y < h:
        if flag[y]:
            y0 = y
            while y < h and (flag[y] or flag[max(0, y - 40):min(h, y + 60)].any()):
                y += 1
            if y - y0 > 90:
                bands.append([y0, y])
        else:
            y += 1
    return bands


def merge(bands, gap=260):
    out = []
    for a, b in sorted(bands):
        if out and a - out[-1][1] < gap:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return [(a, b) for a, b in out if b - a > 120]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--work', default='work')
    ap.add_argument('--out', default='图片/图示')
    ap.add_argument('--only', type=int)
    ap.add_argument('--pad', type=int, default=45)
    ap.add_argument('--list', action='store_true')
    args = ap.parse_args()

    man = json.load(open(os.path.join(args.work, 'manifest.json')))
    os.makedirs(args.out, exist_ok=True)
    result = {}
    for item in man['items']:
        if args.only and item['index'] != args.only:
            continue
        im = dw(Image.open(item['clean']))
        arr = np.array(im)
        bands = merge(color_bands(arr) + run_bands(arr))
        result[item['name']] = [list(b) for b in bands]
        print(f'[{item["index"]}] {item["name"]}: {len(bands)} figure(s)')
        for k, (y0, y1) in enumerate(bands, 1):
            y0 = max(0, y0 - args.pad); y1 = min(im.size[1], y1 + args.pad)
            print(f'   figure{k}: y {y0}-{y1} (h={y1-y0})')
            if not args.list:
                path = os.path.join(args.out, f'{item["index"]:02d}-figure{k}.jpg')
                im.crop((0, y0, im.size[0], y1)).save(path, quality=90)
    json.dump(result, open('figures.json', 'w'), ensure_ascii=False, indent=1)
    print('figures.json written; 请逐张开图确认边界与内容')


if __name__ == '__main__':
    main()
