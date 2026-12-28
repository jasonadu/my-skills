---
name: bili-biji-notes
description: 把 B 站多分 P 视频、合集或单个视频批量录为得到大脑（biji.com）链接笔记并归入指定知识库。当用户给出 B 站链接（BV 号、av 号、b23.tv 短链）并要求「批量做成得到笔记」「粘贴链接方式保存」「遍历所有分 P/合集存到某知识库」「控制并发/提交间隔避免限流」时使用。覆盖：绕过 B 站 412 风控取分 P 清单、链接笔记查重、受限并发提交（默认 5 个在跑、10 秒间隔）、异步任务轮询、断点续跑、孤儿重复笔记清理。
---

# B 站视频 → 得到大脑链接笔记

把 B 站视频（多分 P / 合集 / 单 P）逐条以**链接笔记**（粘贴链接、由得到大脑 AI 解析总结）存入指定知识库，提交间隔 30 秒避免限流。

## 前置条件：凭证

脚本按以下顺序读取得到大脑凭证：环境变量 `BIJI_API_KEY` / `BIJI_CLIENT_ID` → 技能目录 `config.json`（仓库副本为 `config.example.json`，复制为 `config.json` 后填写）。未配置时先让用户提供 API Key（`gk_live_` 前缀）与 Client ID（`cli_` 前缀），写入 `config.json`；凭证是敏感信息，不要在回复中回显，也不要把真实 `config.json` 提交到公开仓库。

端点与字段细节见 `references/api.md`，执行前按需查阅。

## 标准流程

### 1. 解析分 P 清单

```bash
python3 scripts/biji_api.py parts <B站链接|BV号|av号> --out parts.json
```

脚本先取 `spi` 接口的 buvid cookie 绕过 412 风控，再查视频信息；输出 `parts.json` 含 `bvid / title / up / parts[]`，每个分 P 带 `p`、`title`、`url`。单 P 视频也走同一命令。

### 2. 入库前查重（避免重复笔记）

```bash
python3 scripts/biji_api.py notes dedup <知识库 topic_id> <bvid>
```

扫描库内现有笔记详情，匹配附件/网页来源 URL 中的 bvid，列出已存在的同视频笔记（含 `source_url`，可核对分 P 序号）。扫描为只读、逐条拉详情，笔记多时较慢。

### 3. 批量保存（断点续跑，受限并发）

```bash
python3 scripts/biji_api.py bulk parts.json <知识库 topic_id> \
  --result result.jsonl --interval 10 --max-concurrent 5
```

- **并发模型**：不必等上一条跑完再提交。先提交一条，间隔 `--interval`（默认 10 秒）再提交下一条；同时在跑的任务数不超过 `--max-concurrent`（默认 5），终态任务腾出名额后再补提交。
- 每条 `note_type=link` 提交后轮询到 `success`/`failed`；终态失败自动重试一次。
- `result.jsonl` 记录每条的 `key / p / url / status / note_id / task_id`；重跑时已成功的分 P 自动跳过，可中断后续跑。多视频批量时 `key` 用 `bvid-分P号`，避免不同视频分 P 号重复导致台账串号。
- 轮询间隔固定 12 秒；`--interval` 是相邻两次**提交**的间隔，不是任务等待间隔。
- 长时间批量任务放后台运行，定期 `tail result.jsonl` 查看进度。

### 4. 核对结果

```bash
python3 scripts/biji_api.py notes list <知识库 topic_id>
python3 scripts/biji_api.py notes detail <note_id>
```

- 笔记标题由 AI 总结完成后才生成，批量刚跑完时 `result.jsonl` 里 `title` 可能为空，稍后按 `note_id` 拉详情取标题与摘要。
- 核对数量：分 P 总数 = 库内本次新增笔记数；对照 `result.jsonl` 中 `status=success` 的记录。

### 5. 清理重复（如有）

试跑或中断可能留下孤儿重复笔记，用查重结果定位后删除：

```bash
python3 scripts/biji_api.py notes delete <note_id>
```

## 常用单条命令

```bash
# 存一条链接笔记并轮询到终态
python3 scripts/biji_api.py notes save <url> <topic_id>

# 列知识库笔记 / 看单条详情
python3 scripts/biji_api.py notes list <topic_id>
python3 scripts/biji_api.py notes detail <note_id>
```

## 关键约束与坑

- **必须是链接笔记**：`note_type=link`，不要用 `plain_text`（纯文本正文不符合「粘贴链接让 AI 总结」的预期）。
- **只写知识库根目录**：接口 `topic_id` 只接受知识库 id；链接里的 `fid=` 是库内文件夹，无法写入，归档文件夹需用户在网页端手动拖动。
- **topic_id 不是 fid**：用户给的是 `biji.com/subject/<topic_id>/DEFAULT?fid=...` 链接时，取 `subject/` 后的 id 作为 `topic_id`。
- **限流**：提交间隔默认 10 秒、在跑任务上限 5 个；不要把并发调到更高或把间隔压到更低。批量脚本内置重试。
- **风控**：B 站接口需带 spi 下发的 buvid cookie；若清单接口返回 412/-400，重新跑 `parts` 命令刷新 cookie。
- **不要伪造结果**：API 返回 `success:false` 或 `status=failed` 时如实记录，不得声称已保存；`result.jsonl` 中失败条目需重跑或人工复查。
