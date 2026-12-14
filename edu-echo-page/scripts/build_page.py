#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build_page.py —— 把 content.json + audio_map.json 渲染成一个自包含 HTML

用法：
    python3 build_page.py content.json audio_map.json ./lesson.html
    python3 build_page.py content.json audio_map.json ./lesson.html --template assets/page_template.html

说明：
- 模板在 skill 目录的 assets/page_template.html，用 `/*__DATA__*/ null` 占位。
- 页面里所有渲染与播放逻辑都在模板内，这里只负责把数据内联进去。
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_TPL = os.path.join(HERE, os.pardir, "assets", "page_template.html")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("content")
    ap.add_argument("audio_map")
    ap.add_argument("out")
    ap.add_argument("--template", default=DEFAULT_TPL)
    args = ap.parse_args()

    cfg = json.load(open(args.content, encoding="utf-8"))
    audio = json.load(open(args.audio_map, encoding="utf-8"))

    data = {
        "meta": cfg.get("meta", {}),
        "parts": cfg.get("parts", []),
        "paras": cfg.get("paras", []),
        "words": cfg.get("words", []),
        "phrases": cfg.get("phrases", []),
        "audio": {
            "paras": audio.get("paras", {}),
            "words": audio.get("words", {}),
            "phrases": audio.get("phrases", {}),
        },
    }

    # 缺音频的段落/词条给出警告（不阻断构建）
    for p in data["paras"]:
        n = len((data["audio"]["paras"].get(p["id"]) or {}).get("u", []))
        if n == 0:
            print(f"⚠ 段落 {p['id']} 没有音频，点击时会退化为系统语音", flush=True)
    missing_words = [w["w"] for w in data["words"] if w["w"] not in data["audio"]["words"]]
    if missing_words:
        print(f"⚠ {len(missing_words)} 个单词缺音频：{missing_words[:8]}", flush=True)

    tpl = open(args.template, encoding="utf-8").read()
    if "/*__DATA__*/ null" not in tpl:
        sys.exit("模板缺少占位符 /*__DATA__*/ null")

    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    html = tpl.replace("/*__DATA__*/ null", payload)

    os.makedirs(os.path.dirname(os.path.abspath(args.out)) or ".", exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        f.write(html)

    total = sum(len(v.get("u", [])) for v in data["audio"]["paras"].values())
    print(f"已生成 {args.out}：段落 {len(data['paras'])}（{total} 句音频），"
          f"单词 {len(data['words'])}，短语 {len(data['phrases'])}")


if __name__ == "__main__":
    main()
