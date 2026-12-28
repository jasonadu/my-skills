#!/usr/bin/env python3
"""
bili-biji-notes API CLI helper.

把 B 站多分 P / 合集视频批量录为得到大脑（biji）链接笔记。

凭证读取顺序：环境变量 BIJI_API_KEY / BIJI_CLIENT_ID → 技能目录 config.json。
所有写操作走 OpenAPI，链接笔记（note_type=link）由得到大脑自行解析总结。

子命令：
  parts <url|bvid> [--out parts.json]      解析 B 站视频分 P 清单（绕过 412 风控）
  notes list <topic_id> [--page-size 50]   分页列出知识库笔记
  notes detail <note_id>                   读取笔记详情
  notes save <url> <topic_id> [--type link]  保存一条链接笔记并轮询到终态
  notes delete <note_id>                   删除笔记
  notes dedup <topic_id> <bvid>            扫描库内是否已存在含该 bvid 的笔记
  bulk <parts.json> <topic_id> --result result.jsonl [--interval 30]
                                           批量保存（断点续跑，已成功的分 P 跳过）
"""

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

BIJI_BASE = "https://openapi.biji.com/open/api/v1"
BILI_SPI = "https://api.bilibili.com/x/frontend/finger/spi"
BILI_VIEW = "https://api.bilibili.com/x/web-interface/view"
CONFIG_PATH = Path(__file__).resolve().parent.parent / "config.json"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")


# ---------- credentials ----------

def _load_config():
    if CONFIG_PATH.exists():
        try:
            return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def get_credentials():
    cfg = _load_config()
    key = os.environ.get("BIJI_API_KEY", "").strip() or cfg.get("BIJI_API_KEY", "")
    cid = os.environ.get("BIJI_CLIENT_ID", "").strip() or cfg.get("BIJI_CLIENT_ID", "")
    if not key or not cid:
        sys.exit("未配置得到大脑凭证。请在技能目录 config.json 填写 BIJI_API_KEY / BIJI_CLIENT_ID，"
                 "或设置环境变量 BIJI_API_KEY、BIJI_CLIENT_ID。")
    return key, cid


# ---------- HTTP ----------

def http(method, url, headers=None, body=None, timeout=30, cookies=None):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("User-Agent", UA)
    if headers:
        for k, v in headers.items():
            req.add_header(k, v)
    if cookies:
        req.add_header("Cookie", "; ".join(f"{k}={v}" for k, v in cookies.items()))
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
            return resp.status, json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8")[:500]
    except Exception as e:  # noqa: BLE001
        return -1, str(e)


def biji_request(method, path, body=None, timeout=30):
    key, cid = get_credentials()
    headers = {
        "Authorization": key,
        "X-Client-ID": cid,
        "Content-Type": "application/json",
    }
    return http(method, BIJI_BASE + path, headers=headers, body=body, timeout=timeout)


# ---------- Bilibili: resolve parts ----------

def extract_bvid(raw):
    m = re.search(r"(BV[0-9A-Za-z]{10})", raw)
    if m:
        return m.group(1)
    m = re.search(r"[?&]aid=(\d+)", raw) or re.search(r"av(\d+)", raw)
    if m:
        return m.group(1)
    return raw.strip()


def fetch_bili_parts(identifier):
    """先取 buvid  cookie 绕过 412，再查视频信息。返回 parts 列表。"""
    _, spi = http("GET", BILI_SPI, headers={"Referer": "https://www.bilibili.com/"})
    cookies = {}
    if isinstance(spi, dict) and spi.get("code") == 0:
        cookies = {"buvid3": spi["data"]["b_3"], "buvid4": spi["data"]["b_4"]}
    qs = ("bvid=" + identifier) if identifier.startswith("BV") else ("aid=" + identifier)
    _, view = http("GET", f"{BILI_VIEW}?{qs}", headers={"Referer": "https://www.bilibili.com/"},
                   cookies=cookies)
    if not (isinstance(view, dict) and view.get("code") == 0):
        sys.exit(f"B 站接口风控或视频不可访问：{json.dumps(view, ensure_ascii=False)[:300]}")
    d = view["data"]
    bvid = d["bvid"]
    parts = []
    for p in d["pages"]:
        parts.append({
            "p": p["page"],
            "title": p["part"],
            "duration_s": p.get("duration", 0),
            "url": f"https://www.bilibili.com/video/{bvid}/?p={p['page']}",
        })
    return {"bvid": bvid, "title": d["title"], "up": d["owner"]["name"], "parts": parts}


# ---------- biji: notes ----------

def list_notes(topic_id, page_size=50):
    out, page = [], 1
    while True:
        s, r = biji_request("GET", f"/resource/knowledge/notes?topic_id={topic_id}"
                                   f"&page_size={page_size}&page={page}")
        if not (isinstance(r, dict) and r.get("success")):
            sys.exit(f"列表接口异常：{s} {r}")
        data = r["data"]
        out.extend(data.get("notes", []))
        if not data.get("has_more"):
            break
        page += 1
        if page > 40:
            break
    return out


def get_note_detail(note_id):
    s, r = biji_request("GET", f"/resource/note/detail?id={note_id}")
    if isinstance(r, dict) and r.get("success"):
        return r["data"].get("note") or {}
    return {}


def _submit_link_note(url, topic_id, note_type="link"):
    """提交一条链接笔记，不等待终态。返回 {status: processing|failed, task_id, ...}。"""
    body = {"note_type": note_type, "link_url": url, "topic_id": topic_id}
    s, r = biji_request("POST", "/resource/note/save", body)
    if not (isinstance(r, dict) and r.get("success")):
        return {"status": "failed", "err": f"save http {s}: {r}"}
    tasks = (r.get("data") or {}).get("tasks") or []
    if not tasks:
        return {"status": "failed", "err": f"no task_id: {r}"}
    return {"status": "processing", "task_id": tasks[0]["task_id"]}


def _poll_task(task_id):
    """轮询一次任务。返回 (state, data)；state ∈ processing/success/failed。"""
    _, pr = biji_request("POST", "/resource/note/task/progress", {"task_id": task_id})
    if not (isinstance(pr, dict) and pr.get("success")):
        return "processing", {"task_id": task_id}
    pd = pr.get("data") or {}
    st = pd.get("status")
    if st in ("success", "failed"):
        return st, {"status": st, "task_id": task_id, "note_id": pd.get("note_id"),
                    "note_url": pd.get("note_url"), "title": pd.get("title"),
                    "message": pd.get("message")}
    return "processing", {"task_id": task_id, "note_id": pd.get("note_id")}


def save_link_note(url, topic_id, note_type="link", poll_interval=12, max_polls=40):
    """保存并阻塞轮询到 success/failed。返回结果 dict（含 note_id / task_id / status）。"""
    sub = _submit_link_note(url, topic_id, note_type)
    if sub["status"] == "failed":
        return sub
    task_id = sub["task_id"]
    for _ in range(max_polls):
        time.sleep(poll_interval)
        state, data = _poll_task(task_id)
        if state in ("success", "failed"):
            return data
    return {"status": "failed", "err": "poll timeout", "task_id": task_id}


# ---------- commands ----------

def cmd_parts(args):
    info = fetch_bili_parts(extract_bvid(args.identifier))
    text = json.dumps(info, ensure_ascii=False, indent=2)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
        print(f"已写入 {args.out}（{len(info['parts'])} 个分 P）")
    else:
        print(text)


def cmd_notes_list(args):
    notes = list_notes(args.topic_id)
    for n in notes:
        print(f"{n['note_id']}\t{n.get('created_at')}\t{n.get('title')}")
    print(f"# total={len(notes)}", file=sys.stderr)


def cmd_notes_detail(args):
    print(json.dumps(get_note_detail(args.note_id), ensure_ascii=False, indent=2))


def cmd_notes_save(args):
    res = save_link_note(args.url, args.topic_id, note_type=args.type)
    print(json.dumps(res, ensure_ascii=False))


def cmd_notes_delete(args):
    s, r = biji_request("POST", "/resource/note/delete", {"note_id": args.note_id})
    print(json.dumps({"http": s, "resp": r}, ensure_ascii=False))


def cmd_notes_dedup(args):
    notes = list_notes(args.topic_id)
    hits = []
    for n in notes:
        detail = get_note_detail(n["note_id"])
        blob = json.dumps(detail, ensure_ascii=False)
        if args.bvid in blob:
            src = ""
            att = detail.get("attachments") or []
            if att and isinstance(att[0], dict):
                src = att[0].get("url", "")
            if not src and isinstance(detail.get("web_page"), dict):
                src = detail["web_page"].get("url", "")
            hits.append({"note_id": n["note_id"], "title": n.get("title"), "source_url": src})
    print(json.dumps({"scanned": len(notes), "hits": hits}, ensure_ascii=False, indent=2))


def _part_key(part):
    return part.get("key") or str(part["p"])


def cmd_bulk(args):
    info = json.loads(Path(args.parts_file).read_text(encoding="utf-8"))
    parts = info["parts"] if isinstance(info, dict) else info
    result_path = Path(args.result)
    done = {}
    if result_path.exists():
        for line in result_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            if rec.get("status") == "success":
                done[_part_key(rec)] = rec
    todo = [p for p in parts if _part_key(p) not in done]
    print(f"total={len(parts)} done={len(done)} todo={len(todo)} "
          f"max_concurrent={args.max_concurrent} interval={args.interval}s", file=sys.stderr)

    todo = list(todo)
    inflight = {}  # task_id -> {part, note_id, retries}
    poll_interval = 12

    def record(part, res):
        rec = {"key": _part_key(part), "p": part["p"], "url": part["url"],
               "src_title": part.get("title"), **res}
        with result_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        print(f"  -> {_part_key(part)} {res['status']} note_id={res.get('note_id')}",
              file=sys.stderr)

    while todo or inflight:
        # 提交到并发上限，每提交一条间隔 args.interval 秒
        while todo and len(inflight) < args.max_concurrent:
            part = todo.pop(0)
            print(f"[submit] p={part['p']} {part['url']}", file=sys.stderr)
            sub = _submit_link_note(part["url"], args.topic_id)
            if sub["status"] == "failed":
                record(part, sub)
                continue
            inflight[sub["task_id"]] = {"part": part, "note_id": None, "retries": 0}
            if todo and len(inflight) < args.max_concurrent:
                time.sleep(args.interval)

        if not inflight:
            break

        time.sleep(poll_interval)
        for tid in list(inflight):
            state, data = _poll_task(tid)
            ctx = inflight[tid]
            if state == "processing":
                ctx["note_id"] = data.get("note_id") or ctx["note_id"]
                continue
            # 终态
            del inflight[tid]
            if state == "failed" and ctx["retries"] < 1:
                ctx["retries"] += 1
                print(f"  [retry] p={ctx['part']['p']} failed，重试一次", file=sys.stderr)
                sub = _submit_link_note(ctx["part"]["url"], args.topic_id)
                if sub["status"] == "processing":
                    inflight[sub["task_id"]] = ctx
                    continue
                data = sub
            record(ctx["part"], data)

    print("DONE", file=sys.stderr)


def main():
    ap = argparse.ArgumentParser(description="bili-biji-notes CLI")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_parts = sub.add_parser("parts", help="解析 B 站分 P 清单")
    p_parts.add_argument("identifier")
    p_parts.add_argument("--out")
    p_parts.set_defaults(func=cmd_parts)

    p_notes = sub.add_parser("notes")
    nsub = p_notes.add_subparsers(dest="notes_cmd", required=True)

    p_list = nsub.add_parser("list")
    p_list.add_argument("topic_id")
    p_list.add_argument("--page-size", type=int, default=50)
    p_list.set_defaults(func=cmd_notes_list)

    p_detail = nsub.add_parser("detail")
    p_detail.add_argument("note_id")
    p_detail.set_defaults(func=cmd_notes_detail)

    p_save = nsub.add_parser("save")
    p_save.add_argument("url")
    p_save.add_argument("topic_id")
    p_save.add_argument("--type", default="link", choices=["link", "plain_text"])
    p_save.set_defaults(func=cmd_notes_save)

    p_del = nsub.add_parser("delete")
    p_del.add_argument("note_id")
    p_del.set_defaults(func=cmd_notes_delete)

    p_dedup = nsub.add_parser("dedup")
    p_dedup.add_argument("topic_id")
    p_dedup.add_argument("bvid")
    p_dedup.set_defaults(func=cmd_notes_dedup)

    p_bulk = sub.add_parser("bulk", help="批量保存（断点续跑，受限并发）")
    p_bulk.add_argument("parts_file")
    p_bulk.add_argument("topic_id")
    p_bulk.add_argument("--result", default="result.jsonl")
    p_bulk.add_argument("--interval", type=int, default=10, help="相邻两次提交的间隔秒数")
    p_bulk.add_argument("--max-concurrent", type=int, default=5, help="运行中任务上限")
    p_bulk.set_defaults(func=cmd_bulk)

    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
