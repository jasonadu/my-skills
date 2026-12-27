#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 build_draft.py 的草稿（[kind|y0-y1] 段落）转成最终交付的 md：
合并"主篇 + 续页"、剔除 App UI 噪声、映射标题层级、在正确位置插入图示、按讲编号命名。

用法:
  python3 draft_to_md.py --work work --draft draft --out 交付md \
      --figdir 图片/图示 --figs figures.json

约定的输入命名（来自源文件名）:
  lr01_系统：...？.jpeg / lr01_系统：...？2.jpeg  → 同一讲的两个 part
  lr发刊词_...  → 编号 00；lr31/lr开课通知 → 编号 99（非讲次，默认排除）

输出:
  <out>/NN｜标题.md，NN 为两位讲次号；每篇首行是 # 标题，图示以相对路径内联。
  <out>/_assemble.log  每讲的段落数、插入图示数、被剔除的噪声行（便于抽查）

规则边界:
  这一步只做"结构化"，不改写作者原话。噪声白名单见 NOISE / UI_TAIL，新增前先确认
  该行在源图里确实是 App 界面而不是正文。
"""
import argparse, glob, json, os, re
from PIL import Image

# App 界面噪声：课程页头、播放条、目录/评论/推荐入口、水印残留
NOISE = [
    r'^得到喜马', r'^喜马拉雅', r'^刘润[·・]商业洞察力30讲$', r'^刘润亲述$',
    r'进入课程', r'^昨天', r'^今天\s*\d{1,2}:\d{2}$', r'^共\d+讲', r'^共计\d+讲',
    r'^写留言', r'^用户留言', r'^查看全部', r'^\d+条评论', r'^点赞', r'^分享', r'^收藏$',
    r'^\d{1,2}:\d{2}', r'^\d+(\.\d+)?\s*MB$', r'^第\d+讲\s*$', r'^[×›»<>|｜\-—_·•]+$',
    r'^微信[:：]?\s*\d+$', r'^\d{6}$', r'^知识分享$', r'^免责声明', r'^点击|^长按',
    r'^\d{2}\|',            # 播放条里的"01|讲次标题"
    r'^\d{2}\s*讲$', r'^点击加载留言', r'^Aa', r'^字号', r'写留言', r'^请朋友读',
    r'看透复杂世界', r'提交留言', r'進化島|TRIPOLERS|极之美', r'^得到\s*\d*$',
    r'^《刘润[·・]商业洞察力30讲》.*得到', r'^[×xX]\s*\d+$',
    r'^[<‹]?前一篇', r'^后一篇[>›]?', r'^刘润$', r'^田户留言', r'^扫码', r'^长按识别',
]
# 句尾出现这些串说明水印压进了正文，整行不可用（脚本会标出来，人工对照原图补）
SUSPECT = ['喜马拉雅', '得到喜马', '知识分享']
# 课程封面/课程表横幅会被"大色块"规则误判成图示，按区域文字识别后跳过
BANNER = [r'课程表', r'商业洞察力30讲', r'^\d{1,2}\s*讲$', r'发刊词[:：]',
          r'版权归得到', r'未经.*转载', r'看透复杂世界']
# 文章结束标记：从这里往后都是金句海报、二维码、推荐位等尾部物料
END_MARK = [r'版权归得到', r'未经.*转载']


def clean(t):
    for p in NOISE:
        if re.search(p, t):
            return None
    t = re.sub(r'\s+', ' ', t).strip()
    return t or None


FORMULA = re.compile(r'^[^=，。！？；]{1,24}=\s*[^=，。！？；]{1,60}\*[^=]{0,60}$')


# 原文里的编号小标题（"1）变量""2）因果链""三、…"），必须独占一行，不能被并进正文
SUBHEAD = re.compile(r'^第[一二三四五六七八九十]{1,2}\s*[，、,]\s*\S')
LABEL_SUM = re.compile(r'^要[点总]{0,3}[结]?\s*[:：]?$')
LABEL_Q = re.compile(r'^(刘润)?思[考题]{0,2}\s*[:：]?$')
HEADING = re.compile(r'^\d{1,2}\s*[）)、.]\s*|^[一二三四五六七八九十]{1,2}\s*[、.）)]\s*')
UI_REGION = re.compile(r'进入课程|商业洞察力30讲|^\d{2}\s*[|｜]|^\d{2}[\u4e00-\u9fa5：]|^今天$|^昨天$|^共\d+讲')


def garble_diagram(t):
    """图内标签被 OCR 按 x 顺序挤成一行的特征：无句读、多组编号、带 × 号、偏长。
    箭头描述句（含 →）与公式（含 = 且用 * 连接）是正文，不能当图处理。"""
    if re.search(r'[，。！？；]', t) or '→' in t or FORMULA.match(t):
        return False
    tags = len(re.findall(r'\d[.、]\s?[\u4e00-\u9fa5]', t))
    return tags >= 3 or ('×' in t) or len(t) > 18


def bad_ratio(t):
    """非中英文、非常用标点的比例，用来抓 OCR 乱码行。"""
    n = len(t)
    if not n:
        return 1.0
    punct = '，。！？；：、“”‘’（）《》〈〉…—·〔〕【】'
    ok = sum(1 for ch in t if '\u4e00' <= ch <= '\u9fff' or ch in punct
             or (ch.isascii() and (ch.isalnum() or ch in ' .,:;!?%()"\'/-')))
    return 1 - ok / n


def parse_draft(path):
    recs = []
    for line in open(path):
        m = re.match(r'\[(h2|h3|p|cap)\|(\d+)-(\d+)\]\s*(.*)$', line.strip())
        if m:
            recs.append(dict(kind=m.group(1), y0=int(m.group(2)), y1=int(m.group(3)),
                             text=m.group(4).strip()))
    return recs


def lesson_key(name):
    """lr01_xxx2 -> (1, 2, '系统：xxx')；lr发刊词_xxx -> (0, 1, ...)"""
    base = name
    part = 1
    m = re.match(r'^(lr\d{2}|lr发刊词|lr开课通知)_(.*)$', base)
    if m:
        tag, title = m.group(1), m.group(2)
    else:
        tag, title = 'lr99', base
    m2 = re.match(r'^(.*?)(\d)$', title)
    if m2 and len(m2.group(1)) > 4:
        title, part = m2.group(1), int(m2.group(2))
    num = 0 if tag == 'lr发刊词' else (99 if tag == 'lr开课通知' else int(tag[2:]))
    return num, part, title


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--work', default='work')
    ap.add_argument('--draft', default='draft')
    ap.add_argument('--out', default='交付md')
    ap.add_argument('--figdir', default='图片/图示')
    ap.add_argument('--figs', default='figures.json')
    ap.add_argument('--skip', default='99', help='跳过的讲次号，逗号分隔，默认 99=开课通知')
    ap.add_argument('--src-dir', default='', help='源文件目录（如 pdf 所在目录），用原始文件名还原标题标点')
    args = ap.parse_args()

    man = json.load(open(os.path.join(args.work, 'manifest.json')))
    idx2name = {it['index']: it['name'] for it in man['items']}
    figs = json.load(open(args.figs)) if os.path.exists(args.figs) else {}
    skip = {int(x) for x in args.skip.split(',') if x.strip()}

    def sanitize(x):
        return re.sub(r'[^\u4e00-\u9fa5A-Za-z0-9]+', '_', x).strip('_')

    # 切片时文件名被清洗成下划线（"：" "？" 都会丢），用源文件名还原真实标题
    orig = {}
    if args.src_dir and os.path.isdir(args.src_dir):
        for f in os.listdir(args.src_dir):
            stem = os.path.splitext(f)[0]
            orig[sanitize(stem)] = stem

    lessons = {}
    recs_by_idx = {}
    for f in sorted(glob.glob(os.path.join(args.draft, '*.md'))):
        b = os.path.basename(f)[:-3]
        m = re.match(r'^(\d+)-(.*)$', b)
        if not m:
            continue
        idx, name = int(m.group(1)), m.group(2)
        recs_by_idx[idx] = parse_draft(f)
        num, part, title = lesson_key(name)
        pretty = orig.get(name)
        if pretty:
            seg = pretty.split('｜')[-1]
            seg = re.sub(r'\d+$', '', seg) if len(seg) > 6 else seg
            title = seg.strip()
        lessons.setdefault(num, dict(title=title, parts=[]))['parts'].append((part, idx, name, f))

    os.makedirs(args.out, exist_ok=True)
    log = []
    for num in sorted(lessons):
        if num in skip:
            continue
        item = lessons[num]
        parts = sorted(item['parts'])
        blocks = []                      # (kind, text, y_abs, part)
        dropped_in_fig = [0]
        off = 0
        for part, idx, name, f in parts:
            recs = parse_draft(f)
            size = [it for it in man['items'] if it['index'] == idx][0]['size'][1]
            for r in recs:
                t = clean(r['text'])
                if not t:
                    continue
                fyr = figs.get(name, [])
                mid = (r['y0'] + r['y1']) / 2
                near_fig = any(a - 90 <= mid <= b + 20 for a, b in fyr)
                label = len(t) <= 10 and not re.search(r'[，。！？；：]', t)
                if near_fig and (a_fig := [1 for a, b in fyr if a - 90 <= mid <= b + 20]):
                    if len(t) <= 10 and (mid < min(b for a, b in fyr if a - 90 <= mid <= b + 20)):
                        dropped_in_fig[0] += 1
                        continue                     # 图上方的小标签（图为…/刺激/观察）
                if any(a - 40 <= mid <= b + 20 for a, b in fyr):
                    dropped_in_fig[0] += 1
                    continue                     # 图形内部的 OCR 文字，正文改为插图
                blocks.append(dict(kind=r['kind'], text=t, y0=r['y0'] + off, y1=r['y1'] + off,
                                   ly0=r['y0'], ly1=r['y1'], part=part, idx=idx))
            off += size

        # 图示：按 part 内的说明图位置插入
        fig_items = []
        for part, idx, name, f in parts:
            ybase = sum([it for it in man['items'] if it['index'] == i2][0]['size'][1]
                        for _, i2, _, _ in parts if i2 < idx)
            for k, (fy0, fy1) in enumerate(figs.get(name, []), 1):
                fn = f'{idx:02d}-figure{k}.jpg'
                if not os.path.exists(os.path.join(args.figdir, fn)):
                    continue
                near = ' '.join(r['text'] for r in recs_by_idx.get(idx, [])
                                if r['y1'] > fy0 - 90 and r['y0'] < fy1 + 90)
                if any(re.search(p, near) for p in BANNER):
                    log.append(f'  - 跳过封面横幅 {fn}')
                    continue
                fig_items.append(dict(y0=fy0 + ybase, y1=fy1 + ybase, file=fn))
        fig_items.sort(key=lambda x: x['y0'])

        title = item['title']
        out_lines = [f'# {title}', '']
        first_head = True
        patch_k = [0]
        inserted = 0
        dropped = 0
        ended = False
        for bi, b in enumerate(blocks):
            if ended:
                continue
            if any(re.search(p, b['text']) for p in END_MARK):
                ended = True
                log.append(f'  = 尾部物料起点，后续已截断：{b["text"][:30]}')
                break
            while fig_items and fig_items[0]['y1'] <= b['y0']:
                fg = fig_items.pop(0)
                out_lines += [f'![图]({os.path.join(args.figdir, fg["file"])})', '']
                inserted += 1
            if bad_ratio(b['text']) > 0.34 or any(s in b['text'] for s in SUSPECT):
                dropped += 1
                log.append(f'  ! 疑似噪声/水印压字，已剔除：{b["text"][:60]}')
                continue
            if garble_diagram(b['text']) and UI_REGION.search(b['text']):
                continue                     # 页头/播放条被当成"图内文字"，直接丢
            if garble_diagram(b['text']):
                item = [it for it in man['items'] if it['index'] == b['idx']][0]
                im = Image.open(item['clean'])
                # 上下边界取与相邻段落的中点，避免把相邻正文也裁进图里
                prev_b = next((x for x in reversed(blocks[:bi]) if x['idx'] == b['idx']), None)
                next_b = next((x for x in blocks[bi + 1:] if x['idx'] == b['idx']), None)
                y0 = (prev_b['ly1'] + b['ly0']) // 2 if prev_b else max(0, b['ly0'] - 150)
                y1 = (b['ly1'] + next_b['ly0']) // 2 if next_b else min(im.size[1], b['ly1'] + 150)
                y0, y1 = max(0, y0), min(im.size[1], y1)
                patch_k[0] += 1
                pn = f'{b["idx"]:02d}-patch{patch_k[0]}.jpg'
                im.crop((0, y0, im.size[0], y1)).save(os.path.join(args.figdir, pn), quality=90)
                out_lines += [f'![]({os.path.join(args.figdir, pn)})', '']
                inserted += 1
                log.append(f'  ~ 图内文字转裁图 {pn}：{b["text"][:36]}')
                continue
            if b['kind'] == 'h3':
                t3 = b['text'].strip()
                if SUBHEAD.match(t3) and len(t3) <= 26 and not re.search(r'[。！？]', t3):
                    out_lines += [f'## {t3}', '']
                    log.append(f'  + 加粗小标题：{t3[:24]}')
                    continue
                b['kind'] = 'p'
            if b['kind'] == 'p' or b['kind'] == 'h2':
                tp = b['text'].strip()
                tp2 = re.sub(r'^[一·■◆]\s*', '', tp)
                if LABEL_SUM.match(tp2) or tp2.startswith('要点'):
                    rest = re.sub(r'^要点[小总结]*\s*[:：]?\s*', '', tp2)
                    out_lines += ['## 要点总结', '']
                    if len(rest) >= 8:
                        out_lines += [rest, '']
                    continue
                if LABEL_Q.match(tp):
                    out_lines += ['## 刘润思考题', '']
                    continue
                mq = re.match(r'^(?:刘润)?思[考题]{1,3}\s*[:：]\s*(.+)$', tp)
                if mq and len(mq.group(1)) > 4:
                    out_lines += ['## 刘润思考题', '', mq.group(1).strip(), '']
                    continue
            if b['kind'] == 'h2':
                is_head = bool(HEADING.match(b['text'])) and not re.search(r'[。；]', b['text'])
                if (len(b['text']) < 6 and not is_head) or re.search(r'[。！？；]$', b['text']):
                    b['kind'] = 'p'
            if b['kind'] == 'h2':
                t2 = b['text'].strip()
                if len(t2) <= 22 and not re.search(r'[，。！？：；、“”]', t2) \
                        and not (set(t2) & set('的了是我在有和与就都也还')):
                    log.append(f'  - 跳过图内标签标题：{t2[:20]}')
                    continue
            if b['kind'] == 'h2':
                if first_head:
                    first_head = False       # 第一篇 h2 就是标题，已由文件名提供，不重复输出
                    log.append(f'  - 标题行（已用文件名）：{b["text"][:40]}')
                else:
                    out_lines += [f'## {b["text"]}', '']
            elif re.match(r'^\d{1,2}\s*[）)]\s*|^[一二三四五六七八九十]{1,2}\s*、\s*', b['text']) \
                    and len(b['text']) <= 12 and not re.search(r'[，。；：]', b['text']):
                out_lines += [f'## {b["text"].strip()}', '']
            elif b['kind'] == 'cap':
                # 图内标签的 OCR 残片（短、无标点）不再当图注，图本身已包含这些字
                if '亲述' not in b['text']:
                    continue
                if re.match(r'^(图|图为|资料来源|来源[:：]|注[:：])', b['text']) or \
                        (len(b['text']) <= 12 and '。' not in b['text']):
                    out_lines += [f'*{b["text"]}*', '']
                else:
                    out_lines += [b['text'], '']
            else:
                out_lines += [b['text'], '']
        while fig_items:
            fg = fig_items.pop(0)
            out_lines += [f'![图]({os.path.join(args.figdir, fg["file"])})', '']
            inserted += 1

        # 跨行断开的句子接回去（"我们下一讲，再" + "见。"）
        joined = []
        for ln in out_lines:
            t = ln.strip()
            if t and not t.startswith(('#', '![')) and not HEADING.match(t) \
                    and not re.match(r'^\d', t) and not t.endswith('：'):
                last = next((x for x in reversed(joined) if x.strip()), None)
                ls0 = last.strip() if last is not None else ''
                is_label = ls0 in ('要点总结：', '要点总结', '划重点：', '小结：', '总结：') or \
                    (len(ls0) <= 6 and ls0.endswith('：'))
                is_short_head = bool(HEADING.match(ls0)) and len(ls0) <= 12
                if last is not None and not last.startswith(('#', '![', '*')) and \
                        not is_short_head and not is_label and \
                        not re.search(r'[，。！？；：、”’）】]$', ls0):
                    while joined and not joined[-1].strip():
                        joined.pop()
                    joined[-1] = joined[-1].rstrip() + t
                    joined.append('')
                    continue
            joined.append(ln)
        out_lines = joined

        fn = f'{num:02d}｜{title.replace("/", "、")}.md'
        with open(os.path.join(args.out, fn), 'w') as fh:
            fh.write('\n'.join(out_lines).strip() + '\n')
        log.append(f'{fn}  段落 {len(blocks)}  插图 {inserted}  剔除 {dropped}  '
                   f'图内文字 {dropped_in_fig[0]}')
        print(log[-1])

    with open(os.path.join(args.out, '_assemble.log'), 'w') as fh:
        fh.write('\n'.join(log) + '\n')
    written = sum(1 for l in log if not l.startswith('  '))
    print(f'\n{written} 篇 -> {args.out}')


if __name__ == '__main__':
    main()
