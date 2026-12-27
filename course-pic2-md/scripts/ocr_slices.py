#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""对 manifest.json 里的每个切片做 OCR，输出统一 JSON（断点续跑、可换引擎）。

用法:
  python3 ocr_slices.py --work work                      # 默认 mediakit
  python3 ocr_slices.py --work work --engine rapidocr    # 本地离线，无额度限制
  python3 ocr_slices.py --work work --engine tesseract   # 保底（需 chi_sim 语言包）
  python3 ocr_slices.py --work work --only 3 --workers 4

输出: work/ocr/<name>_000.json
     {"engine":"...", "ocr_result":[{"content","top_left_x","top_left_y",
       "bottom_right_x","bottom_right_y","confidence"}, ...]}
     work/ocr/_errors.txt   失败清单，重跑本脚本即可补齐

引擎取舍（详见 references/pipeline-tuning.md）:
  mediakit   识别最稳、带坐标；有免费额度限制（额度耗尽时返回 error JSON 而不是 ocr_result）
  rapidocr   Apache-2.0，ONNX Runtime + PP-OCR 模型，纯 CPU，1080x1200 切片约 0.3~0.6s/片，
             输出结构对齐 mediakit，适合无限量跑批
  tesseract  Apache-2.0，系统装完即有；中文小字/彩色底明显弱于上面两个，只做离线兜底

三个引擎返回的都是"切片内坐标"，build_draft.py 用切片 y 偏移还原全局坐标，
所以换引擎不需要改重建逻辑。
"""
import argparse, json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor

CLI = 'mediakit-cli'
CJK = re.compile(r'[\u3000-\u9fff\uff00-\uffef]')
errors = []


def _write(out, engine, blocks):
    with open(out, 'w') as fh:
        json.dump({'engine': engine, 'ocr_result': blocks}, fh, ensure_ascii=False)
    return len(blocks)


def run_mediakit(path, out):
    p = subprocess.run([CLI, 'image', 'image-ocr', '--image-url', path],
                       capture_output=True, text=True, timeout=180)
    if p.returncode != 0:
        raise RuntimeError((p.stderr or p.stdout)[:200])
    d = json.loads(p.stdout.strip())            # 非 JSON 直接抛
    if not d.get('ocr_result'):
        raise RuntimeError('no ocr_result: ' + json.dumps(d, ensure_ascii=False)[:180])
    with open(out, 'w') as fh:
        fh.write(p.stdout.strip())
    return len(d['ocr_result'])


def run_tesseract(path, out):
    p = subprocess.run(['tesseract', path, 'stdout', '-l', 'chi_sim', '--psm', '6', 'tsv'],
                       capture_output=True, text=True, timeout=180)
    if p.returncode != 0:
        raise RuntimeError((p.stderr or p.stdout)[:200])
    lines = []
    for row in p.stdout.splitlines()[1:]:
        c = row.split('\t')
        if len(c) < 12 or c[0].strip() != '5':
            continue
        text = c[11].strip()
        if not text:
            continue
        key = (c[2], c[3], c[4])
        left, top, w, h = int(c[6]), int(c[7]), int(c[8]), int(c[9])
        if not lines or lines[-1]['key'] != key:
            lines.append(dict(key=key, x0=left, y0=top, x1=left + w, y1=top + h,
                              words=[], conf=[]))
        cur = lines[-1]
        prev = cur['words'][-1] if cur['words'] else ''
        sep = '' if (prev and (CJK.match(prev[-1]) or CJK.match(text[0]))) else ' '
        cur['words'].append(sep + text)
        cur['x0'] = min(cur['x0'], left); cur['y0'] = min(cur['y0'], top)
        cur['x1'] = max(cur['x1'], left + w); cur['y1'] = max(cur['y1'], top + h)
        try:
            cur['conf'].append(float(c[10]))
        except ValueError:
            pass
    blocks = [{'content': ''.join(l['words']).strip(),
               'top_left_x': l['x0'], 'top_left_y': l['y0'],
               'bottom_right_x': l['x1'], 'bottom_right_y': l['y1'],
               'confidence': round(sum(l['conf']) / len(l['conf']) / 100, 3) if l['conf'] else 0}
              for l in lines if ''.join(l['words']).strip()]
    if not blocks:
        raise RuntimeError('tesseract returned no text')
    return _write(out, 'tesseract', blocks)


def run_rapidocr(jobs, eng):
    """单实例循环（模型只加载一次），比逐片起进程快一个量级。"""
    ok = fail = 0
    for i, (path, out) in enumerate(jobs, 1):
        if os.path.exists(out) and os.path.getsize(out) > 20:
            ok += 1
            continue
        try:
            res = eng(path)
            blocks = []
            if res.boxes is not None:
                for box, txt, sc in zip(res.boxes, res.txts, res.scores):
                    if not txt.strip():
                        continue
                    xs = [float(p[0]) for p in box]; ys = [float(p[1]) for p in box]
                    blocks.append({'content': txt.strip(),
                                   'top_left_x': int(min(xs)), 'top_left_y': int(min(ys)),
                                   'bottom_right_x': int(max(xs)), 'bottom_right_y': int(max(ys)),
                                   'confidence': round(float(sc), 3)})
            if not blocks:
                raise RuntimeError('no text in slice')
            _write(out, 'rapidocr', blocks)
            ok += 1
        except Exception as e:                       # noqa: BLE001
            fail += 1
            errors.append(f'{path}\t{e}')
        if i % 20 == 0:
            print(f'  {i}/{len(jobs)} ok={ok} fail={fail}')
    return ok, fail


def run_one(engine, item):
    path, out = item
    if os.path.exists(out) and os.path.getsize(out) > 20:
        return ('skip', path, '')
    try:
        (run_mediakit if engine == 'mediakit' else run_tesseract)(path, out)
        return ('ok', path, '')
    except subprocess.TimeoutExpired:
        return ('fail', path, 'timeout')
    except Exception as e:                           # noqa: BLE001
        return ('fail', path, str(e)[:200])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--work', default='work')
    ap.add_argument('--engine', default='mediakit', choices=['mediakit', 'rapidocr', 'tesseract'])
    ap.add_argument('--cli', default='mediakit-cli')
    ap.add_argument('--only', type=int, help='只跑第 N 张原图')
    ap.add_argument('--workers', type=int, default=1)
    args = ap.parse_args()
    global CLI
    CLI = args.cli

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
    print(f'{len(jobs)} slices -> {ocr_dir}  engine={args.engine}')

    if args.engine == 'rapidocr':
        from rapidocr import RapidOCR
        eng = RapidOCR(params={'Global.log_level': 'error'})
        ok, fail = run_rapidocr(jobs, eng)
    else:
        ok = fail = skip = 0
        if args.workers > 1:
            with ThreadPoolExecutor(max_workers=args.workers) as ex:
                for i, (st, path, msg) in enumerate(
                        ex.map(lambda j: run_one(args.engine, j), jobs), 1):
                    ok += st == 'ok'; skip += st == 'skip'; fail += st == 'fail'
                    if st == 'fail':
                        errors.append(f'{path}\t{msg}')
                    if i % 20 == 0:
                        print(f'  {i}/{len(jobs)} ok={ok} skip={skip} fail={fail}')
        else:
            for i, j in enumerate(jobs, 1):
                st, path, msg = run_one(args.engine, j)
                ok += st == 'ok'; skip += st == 'skip'; fail += st == 'fail'
                if st == 'fail':
                    errors.append(f'{path}\t{msg}')
                if i % 20 == 0:
                    print(f'  {i}/{len(jobs)} ok={ok} skip={skip} fail={fail}')

    if errors:
        with open(os.path.join(ocr_dir, '_errors.txt'), 'w') as fh:
            fh.write('\n'.join(errors))
        print(f'FAILED {fail}; 见 work/ocr/_errors.txt，重跑本脚本即可补齐')
        return 1
    print(f'done: ok={ok}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
