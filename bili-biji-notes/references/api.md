# 得到大脑（biji）OpenAPI 与 B 站清单接口参考

## 目录
- [认证与基础信息](#认证与基础信息)
- [笔记接口](#笔记接口)
- [B 站分 P 清单（绕过 412 风控）](#b-站分-p-清单绕过-412-风控)
- [已验证的踩坑点](#已验证的踩坑点)

## 认证与基础信息

- Base URL：`https://openapi.biji.com/open/api/v1`
- 请求头：
  - `Authorization`: API Key（`gk_live_` 前缀，含点号，正则须保留点号）
  - `X-Client-ID`: Client ID（`cli_` 前缀）
  - `Content-Type: application/json`
- 凭证读取：环境变量 `BIJI_API_KEY` / `BIJI_CLIENT_ID` 优先，其次技能目录 `config.json`。
- 响应统一结构：`{"success": true, "data": ..., "error": null, "meta": {...}}`；`success: false` 时必须读取 `error`，不得静默吞掉。

## 笔记接口

### 保存笔记 `POST /resource/note/save`

请求体：

```json
{"note_type": "link", "link_url": "https://...", "topic_id": "<知识库 id>"}
```

- `note_type`：`link`（粘贴链接、由 AI 解析总结，用户要的就是这种）或 `plain_text`（纯文本正文，不符合本技能场景，不要用）。
- `topic_id`：**只能是知识库 id**；URL 里的 `fid=` 是库内文件夹 id，接口不支持写入文件夹，笔记只能落在库根。
- 成功响应 `data`：`result=accepted`、`created_count=1`、`tasks: [{"task_id": "...", "url": "..."}]`。
  - 异步任务 id 在 **`data.tasks[0].task_id`**，不在 `data.task_id`。

### 任务进度 `POST /resource/note/task/progress`

请求体：`{"task_id": "<task_id>"}`

- `data.status`：`processing` → `success` / `failed`。
- `data.note_id` 在 `processing` 阶段就已返回，终态可直接取用。
- 建议轮询间隔 12 秒；超时按 8 分钟（40 次）处理；`failed` 后用相同参数重试一次。

### 知识库笔记列表 `GET /resource/knowledge/notes?topic_id=<id>&page_size=50&page=1`

- `data.notes[]`：`note_id`、`title`、`note_type`、`created_at`、`note_url`。
- `data.has_more` 控制翻页；列表里正文被省略，需看正文/链接走详情接口。

### 笔记详情 `GET /resource/note/detail?id=<note_id>`

- 参数名是 **`id`**，不是 `note_id`。
- 详情挂在 `data.note`（不是顶层 `note`）。
- 链接笔记的原始 URL 不一定回显在 `reference` 字段；查重时把 `data.note` 整体 JSON 序列化后正则匹配 bvid。

### 删除笔记 `POST /resource/note/delete`

请求体：`{"note_id": "<note_id>"}`；响应 `data.note_id`。用于清理试跑/中断产生的孤儿重复笔记。

## B 站分 P 清单（绕过 412 风控）

裸调 `api.bilibili.com/x/web-interface/view` 或直接抓视频页会返回 412 风控页。顺序：

1. 先 GET `https://api.bilibili.com/x/frontend/finger/spi`，拿到 `data.b_3` / `data.b_4`。
2. 带 Cookie `buvid3=<b_3>; buvid4=<b_4>` 与 `Referer: https://www.bilibili.com/` 再调：
   `https://api.bilibili.com/x/web-interface/view?bvid=<BV...>`（aid 用 `?aid=<数字>`）。
3. `data.pages[]`：`page`（分 P 序号）、`part`（标题）、`duration`；`data.title`、`data.owner.name`。
4. 分 P 链接格式：`https://www.bilibili.com/video/<bvid>/?p=<page>`。

## 已验证的踩坑点

- 不要用 `plain_text`：虽然能写入正文，但用户预期是链接笔记（AI 自动解析总结）。
- 先手工试跑一条会与批量重复；中断（kill）正在跑的批量脚本也会留下已 accepted 但未落库记录的孤儿笔记。批量前先用 `notes dedup` 查重，结束后核对重复项并用 `notes delete` 清理。
- **限流**：批量默认相邻提交间隔 10 秒、在跑任务上限 5 个（`bulk --interval` / `--max-concurrent`）；轮询间隔 12 秒。不要盲目调高并发或压小间隔。
- 笔记标题由 AI 总结完成后才生成，提交时进度接口里 `title` 可能为 `None`；核对阶段再按 `note_id` 拉详情取标题。
- 短链（`b23.tv/xxx`）先解析成 BV 号再走清单接口。
- 接口不支持把笔记写入库内子文件夹；如需归档到文件夹，由用户在网页端手动拖动。
