#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把课程长图（压缩包或目录）洗水印后切成带重叠的横切片，供逐片 OCR。

用法:
  python3 slice_images.py --zip IN.zip --work work
  python3 slice_images.py --src 图片/ --work work
  python3 slice_images.py --src 图片/ --work work --slice 1200 --step 800

输出:
  work/原图/<name>.jpg        原始长图（不改动）
  work/clean/<name>.jpg       去过浅色水印的长图
  work/slices/<name>_000.jpg  切片，命名带三位序号
  work/manifest.json          每个图片的尺寸、切片清单与 y 偏移，后续脚本只认这个文件

关键点:
  - 切片高度 1200、步长 800（重叠 400）是实测值：重叠必须大于两倍行高，
    否则行会被切在边界上，OCR 只读到半句（这是本流程最容易踩的坑）。
  - 洗水印：把「亮且几乎无彩度」的像素刷白（课程长图的水印是 ~#E8E8E8 斜排文字），
    文字与图形都是深色或高饱和，不受影响；不洗会让 OCR 把水印碎片拼进正文。
"""
import argparse, json, os, re, shutil, zipfile
import numpy as np
from PIL import Image

IMG_EXT = {'.jpg', '.jpeg', '.png', '.webp'}


def safe_name(name):
    base = os.path.splitext(os.path.basename(name))[0]
    return re.sub(r'[^\u4e00-\u9fa5A-Za-z0-9]+', '_', base).strip('_') or 'img'


def collect(args):
    out = []
    if args.zip:
        with zipfile.ZipFile(args.zip) as z:
            for info in z.infolist():
                if info.is_dir():
                    continue
                if os.path.splitext(info.filename)[1].lower() not in IMG_EXT:
                    continue
                # 解压时保留原文件名（zip 内可能是 GBK 文件名，用 flag_bits 判断）
                raw = info.filename
                if not (info.flag_bits & 0x800):
                    try:
                        raw = raw.encode('cp437').decode('gbk')
                    except Exception:
                        pass
                out.append(('zip', raw))
    elif args.src:
        for f in sorted(os.listdir(args.src)):
            if os.path.splitext(f)[1].lower() in IMG_EXT:
                out.append(('dir', os.path.join(args.src, f)))
    return out


def denoise_watermark(im):
    """洗掉两类水印：浅灰斜排文字（mx>212 且近无彩度）与浅粉色斜排水印（得到/喜马拉雅系）。"""
    a = np.array(im.convert('RGB')).astype(np.int16)
    r, g, b = a[:, :, 0], a[:, :, 1], a[:, :, 2]
    mx, mn = a.max(2), a.min(2)
    faint = (mx > 212) & ((mx - mn) < 20)
    pink = (r > 205) & (g > 140) & (b > 150) & ((b - g) > 3) & ((r - g) > 18)
    a[faint | pink] = [255, 255, 255]
    return Image.fromarray(a.astype(np.uint8))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--zip')
    ap.add_argument('--src')
    ap.add_argument('--work', default='work')
    ap.add_argument('--slice', type=int, default=1200)
    ap.add_argument('--step', type=int, default=800)
    args = ap.parse_args()
    if not args.zip and not args.src:
        ap.error('需要 --zip 或 --src')

    for d in ('原图', 'clean', 'slices'):
        os.makedirs(os.path.join(args.work, d), exist_ok=True)

    items = collect(args)
    if args.zip:
        with zipfile.ZipFile(args.zip) as z:
            names = {i.filename: i for i in z.infolist()}
            for kind, raw in items:
                dst = os.path.join(args.work, '原图', re.sub(r'[\\/]+', '_', raw))
                if os.path.exists(dst):
                    continue
                with z.open(names[raw]) as fh, open(dst, 'wb') as out:
                    shutil.copyfileobj(fh, out)
    else:
        for kind, raw in items:
            dst = os.path.join(args.work, '原图', os.path.basename(raw))
            if not os.path.exists(dst):
                shutil.copy2(raw, dst)

    manifest = []
    files = sorted(os.listdir(os.path.join(args.work, '原图')))
    for idx, fn in enumerate(files):
        path = os.path.join(args.work, '原图', fn)
        im = denoise_watermark(Image.open(path))
        clean_path = os.path.join(args.work, 'clean', fn)
        im.save(clean_path, quality=92)
        w, h = im.size
        key = safe_name(fn)
        slices, y, n = [], 0, 0
        while y < h:
            y2 = min(y + args.slice, h)
            sp = os.path.join(args.work, 'slices', f'{key}_{n:03d}.jpg')
            im.crop((0, y, w, y2)).save(sp, quality=90)
            slices.append({'path': sp, 'y0': y, 'y1': y2})
            n += 1
            if y2 >= h:
                break
            y += args.step
        manifest.append({'index': idx + 1, 'name': key, 'file': fn,
                         'clean': clean_path, 'size': [w, h], 'slices': slices})
        print(f'[{idx+1}] {fn} {w}x{h} -> {n} slices')
    json.dump({'slice': args.slice, 'step': args.step, 'items': manifest},
              open(os.path.join(args.work, 'manifest.json'), 'w'), ensure_ascii=False, indent=1)
    print(f'manifest: {len(manifest)} images, '
          f'{sum(len(m["slices"]) for m in manifest)} slices')


if __name__ == '__main__':
    main()
