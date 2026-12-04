# 04 接口契约

> 全局章节：§9（9.1–9.10） ｜ 文档入口：[README](README.md)

## 9. 接口契约

### 9.1 LLM 内置工具

| 工具 | 参数 | 约束 |
|---|---|---|
| `read_file` | `path`, `offset?`, `limit?` | 仅仓库内；默认 400 行，超限截断 |
| `write_file` | `path`, `content` | 自动建父目录；覆盖写 |
| `edit_file` | `path`, `old_string`, `new_string` | `old_string` 必须唯一出现 |
| `list_dir` | `path`, `depth=2` | 跳过 `.git`、`.venv`、`node_modules`、`__pycache__` |
| `grep` | `pattern`, `include?`, `max_results=100` | Python `re`；返回 `file:line:content` |
| `run_shell` | `command`, `cwd?`, `timeout?` | cwd 限仓库内；默认 300s；输出截断 8000 字符 |
| `load_skill` | `name` | 仅当存在技能目录时注册；返回 SKILL.md 正文 |
| `mcp__<server>__<tool>` | 由 MCP `tools/list` 定义 | 结果转为文本并截断 |

> 所有工具统一为 `BaseTool`（内置、`load_skill`、MCP），注册表只存 `BaseTool`，`ToolExecutor` 只调 `await tool.execute(**arguments)`，不区分来源。调用先经 `agent/executor/checker.py` 按 JSON Schema 校验参数（缺字段 / 类型 / 枚举 / 多余字段 / 非法 JSON，失败文本回给模型），再由 `agent/executor/executor.py` 统一执行并包装错误；路径类工具在各自 handler 内解析 realpath 后判断是否在仓库内；`run_shell` 检测安装命令与 cwd。越界或敏感动作触发 `confirm()`；非交互模式直接返回拒绝错误（D-14）。

### 9.2 Review 输出 schema

```json
{
  "summary": "整体评价，一句话",
  "issues": [
    {
      "severity": "high | medium | low",
      "category": "bug | security | performance | maintainability | style",
      "file": "相对路径",
      "line": 12,
      "title": "问题标题",
      "detail": "为什么是问题",
      "suggestion": "具体修改建议"
    }
  ]
}
```

- 校验：`severity`、`category` 必填且枚举合法；`file` 必须存在；`line` 可为空。
- 全部问题写入 `review-<n>.json` 并展示给用户；只有 `high` 进入重构（D-05）。
- 若 high 为 0，跳过 REFACTOR 并记录原因。

### 9.3 Commit message 格式

`<type>(<scope>): <subject>` + 空行 + 3 行以内要点；`type ∈ feat|fix|test|refactor|chore`。

### 9.4 GitHub 发布调用序列

前置：`GITHUB_TOKEN`、`GITHUB_OWNER`、`GITHUB_REPO` 必填，`GITHUB_API_URL` 缺省 `https://api.github.com`；不推导 owner、不用目录名缺省仓库名（D-15）。

1. `GET /repos/{owner}/{repo}` → 404 则 `POST /user/repos {name, private, auto_init:false}`（owner 非登录用户时用 `POST /orgs/{owner}/repos`）
2. `git ls-files` → 需要上传的文件清单（以本地 commit 为准）
3. `POST /repos/{owner}/{repo}/git/trees`（每个文件 `content` 用 base64 内联）
4. `POST /git/commits`（新仓库无 parent；已存在则带 parent）
5. `POST /git/refs` 或 `PATCH /git/refs/heads/main`
6. `GET /git/ref/heads/main` 校验，打印 `html_url`

提交前置门禁：HUMAN_REVIEW 已通过（D-12），否则不进入 COMMIT/PUBLISH。

### 9.5 日志事件（JSONL，每行一个对象）

| 字段 | 说明 |
|---|---|
| `ts` / `run_id` / `phase` / `step` | 时间、运行 ID、阶段、步数 |
| `event` | `run_start` / `phase_start` / `llm_request` / `llm_response` / `tool_call` / `tool_result` / `error` / `phase_end` / `run_end` |
| `data` | 事件负载：模型、消息数、usage、工具名、参数/结果摘要、异常栈 |
| 脱敏 | `sk-*`、`ghp_*`、`Bearer *`、`Authorization` 头统一替换为 `***` |

落盘：`.agent/logs/<run_id>.jsonl`；保留最近 20 次（可配）。控制台输出同一事件的单行摘要。

### 9.6 Skill 格式

```
skills/<skill-name>/SKILL.md
---
name: <name>
description: <一句话能力描述>
---
<正文：使用说明、步骤、注意事项>
```

- frontmatter 用轻量 `key: value` 解析（不引入 PyYAML）。
- 名称冲突时：目标仓库 > 用户目录 > 内置目录。
- 正文按需通过 `load_skill` 读取；未调用不占用上下文。
- 目录片段只含 `name: description`，注入 prompt 时截断到 2000 字符；没有技能时不注册 `load_skill`，也不产生空片段。
- 实现：`src/skill/manager.py` 的 `SkillManager`；扫描顺序为内置 -> 用户 -> 目标仓库，后者覆盖前者。

### 9.7 MCP 配置

```json
{
  "mcpServers": {
    "filesystem": {
      "command": "npx",
      "args": ["-y", "@modelcontextprotocol/server-filesystem", "/path"],
      "env": {}
    }
  }
}
```

- 位置：`<repo>/mcp.json` 或 `~/.config/agent-vibecoding/mcp.json`。
- 实现：官方 `mcp` 2.3.0 SDK，直接使用当前事件循环的 `AsyncExitStack` 管理 `stdio_client` + `ClientSession`；不另开后台线程、不做同步外观（D-19 已全异步，避免线程间切换与额外生命周期）。
- 连接：逐服务器 `initialize()` + `list_tools()`，`Tool.input_schema` 直接作为 `BaseTool.parameters`；工具名为 `mcp__<server>__<tool>`。
- 结果：`content` 文本拼接，截断 8000 字符；`isError=true` 作为工具错误回填。
- 失败：单服务器连接/列工具失败只告警并跳过；`close()` 统一关闭 session 与子进程；超时由 `asyncio.wait_for` 控制。

### 9.8 GUI（M7 最后实现，FastAPI）

- 启动：`python -m src.webui.server --port 8765`（或 `uvicorn src.webui.server:app`）；仅绑定 127.0.0.1。
- 技术栈：FastAPI 0.165 + uvicorn 0.55 + sse-starlette 3.7 + 原生 HTML/JS（无前端构建）。
- 接口：`POST /api/run`（repo + task + 选项）、`POST /api/stop`、`GET /api/state`、`GET /api/events`（SSE）、`GET /api/review`、`GET /api/diff`、`POST /api/approve`（y/n，审核门用）。
- 页面：任务表单、开始/停止、阶段时间线、实时日志、review 表格、diff 查看、审核按钮、仓库链接。

### 9.9 人工确认与审核门

**确认框架（D-14）**

`confirm(action, detail, risk, default=False) -> bool`：

- 交互模式：打印动作/详情/风险，读 `y/N`（默认 N）。
- `--yes`：直接 True，但日志记录 `confirm_auto`。
- 非交互（`--no-input` 或 stdin 非 TTY）：直接 False，日志记录 `confirm_denied`。
- 触发点：安装类 shell 命令、仓库外路径读写、仓库外 cwd、HUMAN_REVIEW 审核门。
- 工具层拒绝不终止进程：返回错误文本给模型，由模型换方案。

**审核门（D-12）展示内容**

1. `git diff --stat`；2. diff 全文（控制台截断 8000 字符，完整内容写入 `.agent/logs/`）；3. 测试命令与最近一次结果；4. review 统计与 high/medium/low 明细；5. 待提交文件清单。

用户 `y` → COMMIT → PUBLISH；`n` → state 标记 `cancelled`，退出 20，保留工作区改动不提交。

### 9.10 会话快照（L1 工作记忆，D-18）

路径：`<repo>/.agent/session.json`

```json
{
  "version": 1,
  "run_id": "20261201-022639-bffa10",
  "saved_at": "2026-12-01T02:26:39+08:00",
  "messages": [{"role": "system", "content": "..."}]
}
```

- `messages` 为 OpenAI chat 格式原样保存（含 `tool_calls` 与 `role=tool`）；
- 新运行覆盖写；`--resume` 时读取并恢复；快照缺失或损坏 → 空会话，不阻断启动；
- 发给模型前由 `SessionMemory.for_model()` 生成截断副本：保留开头 system、优先最近消息、
  窗口不从 `role=tool` 开始（其 assistant 调用被截掉时单独保留会被 API 拒绝）；
- **不做长期用户偏好记忆**；不引入向量库。
