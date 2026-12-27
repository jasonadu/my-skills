#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""对 manifest.json 里的每个切片调用 MediaKit OCR（mediakit-cli），断点续跑。

用法:
  python3 ocr_slices.py --work work                  # 顺序跑，已存在的产物跳过
  python3 ocr_slices.py --work work --only 3         # 只跑第 3 张原图的切片
  python3 ocr_slices.py --work work --workers 3      # 并发（注意上游限流）

输出: work/ocr/<name>_000.json  —— 原始返回（含 content 与四角坐标）
     work/ocr/_errors.txt       —— 失败清单，重跑本脚本即可补齐

并发建议: 单张 ~2s，顺序跑最稳；并发超过 4 容易触发限流，失败就降回顺序。
单切片约束（MediaKit）: 长边 ≤3840、短边 ≤2160、<10MB —— 1080 宽的长图切片天然满足。
"""
import argparse, json, os, subprocess, sys
from concurrent.futures import ThreadPoolExecutor

CLI = 'mediakit-cli'


def run_one(cli, item):
    path, out = item
    if os.path.exists(out) and os.path.getsize(out) > 20:
        return ('skip', path, '')
    cmd = [cli, 'image', 'image-ocr', '--image-url', path]
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    except subprocess.TimeoutExpired:
        return ('fail', path, 'timeout')
    if p.returncode != 0:
        return ('fail', path, (p.stderr or p.stdout)[:200])
    txt = p.stdout.strip()
    try:
        json.loads(txt)
    except Exception:
        return ('fail', path, 'non-json: ' + txt[:120])
    with open(out, 'w') as fh:
        fh.write(txt)
    return ('ok', path, '')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--work', default='work')
    ap.add_argument('--cli', default=CLI)
    ap.add_argument('--only', type=int, help='只跑第 N 张原图')
    ap.add_argument('--workers', type=int, default=1)
    args = ap.parse_args()

    man = json.load(open(os.path.join(args.work, 'manifest.json')))
    ocr_dir = os.path.join(args.work, 'ocr')
    os.makedirs(ocr_dir, exist_ok=True)

    jobs = []
    for item in man['items']:
        if args.only and item['index'] != args.only:
            continue
        for sl in item['slices']:
            base = os.path.splitext(os.path.basename(sl['path']))[0]
            jobs.append((sl['path'], os.path.join(ocr_dir, base + '.json')))
    print(f'{len(jobs)} slices -> {ocr_dir}')

    done = fail = skip = 0
    errors = []
    if args.workers > 1:
        with ThreadPoolExecutor(max_workers=args.workers) as ex:
            for i, (st, path, msg) in enumerate(ex.map(lambda j: run_one(args.cli, j), jobs), 1):
                done += st == 'ok'; skip += st == 'skip'; fail += st == 'fail'
                if st == 'fail':
                    errors.append(f'{path}\t{msg}')
                if i % 20 == 0:
                    print(f'  {i}/{len(jobs)} ok={done} skip={skip} fail={fail}')
    else:
        for i, j in enumerate(jobs, 1):
            st, path, msg = run_one(args.cli, j)
            done += st == 'ok'; skip += st == 'skip'; fail += st == 'fail'
            if st == 'fail':
                errors.append(f'{path}\t{msg}')
            if i % 20 == 0:
                print(f'  {i}/{len(jobs)} ok={done} skip={skip} fail={fail}')

    if errors:
        with open(os.path.join(ocr_dir, '_errors.txt'), 'w') as fh:
            fh.write('\n'.join(errors))
        print(f'FAILED {fail}; 见 work/ocr/_errors.txt，重跑本脚本即可补齐')
        return 1
    print(f'done: ok={done} skip={skip}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
