#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从 PDF 里抽出内嵌的长截图（课程 PDF 常见形态：单页 + 一张 720px 宽的长图，无文字层）。

用法:
  python3 pdf_images.py --pdf-dir 文章 --out 原图

先用它判断该走哪条路：抽出来的图如果几乎等于页宽、页高远大于页宽，说明是"长截图 PDF"，
后续按位图跑 slice_images.py → ocr_slices.py；否则说明 PDF 有文字层，直接抽文字更准。
"""
import argparse, os, re, sys


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--pdf-dir', required=True)
    ap.add_argument('--out', default='原图')
    args = ap.parse_args()
    try:
        import fitz  # PyMuPDF
    except ImportError:
        sys.exit('需要 PyMuPDF: pip install PyMuPDF')

    os.makedirs(args.out, exist_ok=True)
    n_txt = n_img = 0
    for fn in sorted(os.listdir(args.pdf_dir)):
        if not fn.lower().endswith('.pdf'):
            continue
        doc = fitz.open(os.path.join(args.pdf_dir, fn))
        txt = ''.join(p.get_text() for p in doc).strip()
        if len(txt) > 200:
            n_txt += 1
            print(f'[文字层] {fn}（{len(txt)} 字，跳过抽图）')
            continue
        for page in doc:
            imgs = page.get_images(full=True)
            if not imgs:
                continue
            info = doc.extract_image(imgs[0][0])
            stem = re.sub(r'[^\u4e00-\u9fa5A-Za-z0-9]+', '_', os.path.splitext(fn)[0]).strip('_')
            path = os.path.join(args.out, f'{stem}.{info["ext"]}')
            with open(path, 'wb') as fh:
                fh.write(info['image'])
            n_img += 1
            break
    print(f'抽出 {n_img} 张内嵌图 -> {args.out}；另有 {n_txt} 个 PDF 有文字层')


if __name__ == '__main__':
    main()
