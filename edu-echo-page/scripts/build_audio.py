#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build_audio.py —— 为英语跟读页生成逐句/逐词 mp3，并写回 audio_map.json

用法：
    python3 build_audio.py content.json --out audio_map.json --uploader lark
    python3 build_audio.py content.json --out audio_map.json --uploader local --audio-dir audio

说明：
- 段落按句拆分，每句一个 mp3（朗读/跟读靠前端排队连播，不要合成整段）。
- 单词、短语各一个 mp3。
- uploader=lark：调用 `lark-cli drive +html-image-upload` 上传平台存储，返回永久 URL。
- uploader=local：不联网上传，页面用相对路径（只适合 file:// 本地打开）。
"""
import argparse
import asyncio
import json
import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

try:
    import edge_tts
except ImportError:
    sys.exit("缺少依赖：pip install edge-tts")

DEFAULT_VOICE = "en-US-AriaNeural"
DEFAULT_RATE = "-10%"          # ≈0.9 倍速


def split_sentences(text):
    parts = re.split(r"(?<=[.!?])\s+", (text or "").strip())
    return [p.strip() for p in parts if p.strip()]


def synth_sync(text, path, voice, rate):
    async def run():
        c = edge_tts.Communicate(text, voice, rate=rate)
        await c.save(path)

    for attempt in range(4):
        try:
            asyncio.run(run())
            if os.path.exists(path) and os.path.getsize(path) > 500:
                return True
        except Exception:
            pass
    return False


def upload_lark(path, cwd):
    for _ in range(3):
        try:
            p = subprocess.run(
                ["lark-cli", "drive", "+html-image-upload",
                 "--file", "./" + os.path.basename(path), "--format", "json"],
                cwd=cwd, capture_output=True, text=True, timeout=120,
            )
            out = (p.stdout or "").strip()
            i = out.find("{")
            data = json.loads(out[i:]) if i >= 0 else {}
            if data.get("ok"):
                return data["data"]["url"]
        except Exception:
            pass
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("content")
    ap.add_argument("--out", default="audio_map.json")
    ap.add_argument("--audio-dir", default="audio")
    ap.add_argument("--uploader", choices=["lark", "local"], default="lark")
    ap.add_argument("--voice", default=DEFAULT_VOICE)
    ap.add_argument("--rate", default=DEFAULT_RATE)
    ap.add_argument("--skip-existing", action="store_true",
                    help="已有 mp3 不重新合成（只补缺失）")
    args = ap.parse_args()

    cfg = json.load(open(args.content, encoding="utf-8"))
    audio_dir = os.path.abspath(args.audio_dir)
    os.makedirs(audio_dir, exist_ok=True)

    jobs = []          # (kind, key, filename, text)
    for p in cfg.get("paras", []):
        pid = p["id"]
        for i, s in enumerate(split_sentences(p["en"]), 1):
            jobs.append(("para", pid, f"{pid.lower()}_{i}.mp3", s, i))
    for i, w in enumerate(cfg.get("words", [])):
        jobs.append(("word", w["w"], f"w_{i:03d}.mp3", w["w"], 0))
    for i, ph in enumerate(cfg.get("phrases", [])):
        jobs.append(("phrase", ph["p"], f"ph_{i:03d}.mp3", ph["p"], 0))

    print(f"待合成 {len(jobs)} 条音频（voice={args.voice}, rate={args.rate}）", flush=True)

    todo = [] if args.skip_existing else jobs
    if args.skip_existing:
        todo = [j for j in jobs if not os.path.exists(os.path.join(audio_dir, j[2]))]
    done, failed = 0, []
    for j in todo:
        path = os.path.join(audio_dir, j[2])
        if synth_sync(j[3], path, args.voice, args.rate):
            done += 1
        else:
            failed.append(j[2])
        if done % 20 == 0 and done:
            print(f"  合成进度 {done}/{len(todo)}", flush=True)
    print(f"合成完成 {done}，失败 {len(failed)}", flush=True)

    # 上传 / 生成 URL
    names = [j[2] for j in jobs]
    if args.uploader == "lark":
        def up(fn):
            return fn, upload_lark(os.path.join(audio_dir, fn), audio_dir)

        url_map = {}
        with ThreadPoolExecutor(max_workers=5) as ex:
            for fn, url in ex.map(up, names):
                url_map[fn] = url
        bad = [k for k, v in url_map.items() if not v]
        print(f"上传完成 {len(names) - len(bad)}，失败 {len(bad)}", flush=True)
        if bad:
            print("上传失败示例：", bad[:10], flush=True)
    else:
        url_map = {fn: f"{os.path.basename(args.audio_dir)}/{fn}" for fn in names}

    # 汇总成前端用的结构
    out = {"paras": {}, "words": {}, "phrases": {}}
    for kind, key, fn, text, idx in jobs:
        url = url_map.get(fn)
        if not url:
            continue
        if kind == "para":
            item = out["paras"].setdefault(key, {"u": [], "t": []})
            item["u"].append(url)
            item["t"].append(text)
        elif kind == "word":
            out["words"][key] = url
        else:
            out["phrases"][key] = url

    # 句子数量校验：确保每段句数与 content.json 一致
    for p in cfg.get("paras", []):
        n = len(split_sentences(p["en"]))
        got = len(out["paras"].get(p["id"], {}).get("u", []))
        if n != got:
            print(f"⚠ {p['id']} 句数不一致：预期 {n}，得到 {got}", flush=True)

    json.dump(out, open(args.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"已写出 {args.out}：段落 {len(out['paras'])}，单词 {len(out['words'])}，短语 {len(out['phrases'])}")


if __name__ == "__main__":
    main()
