# 03 功能需求与非功能需求

> 全局章节：§7–§8 ｜ 文档入口：[README](README.md)

## 7. 功能需求

| ID | 需求 | 优先级 | 验收标准 |
|---|---|---|---|
| FR-01 | CLI：`python -m src.main --repo <dir> [--task "..."] [--no-publish] [--resume] [--verbose] [--max-steps N] [--log-level L]`；缺省 task 从 stdin 读 | P0 | 缺参给出用法与退出码 10；正常执行返回 0 |
| FR-02 | 配置：`.env` + 环境变量（环境变量优先），pydantic 校验；PRELOAD 校验 git 身份与发布配置；密钥不落日志 | P0 | 缺 `OPENAI_API_KEY` / 发布配置时明确报错（退出 10）；日志中 key 打码 |
| FR-03 | LLM 客户端：`ChatClient` 统一 `chat()`（内部 `AsyncOpenAI` + `chat.completions`，协程），`base_url` 可选，SDK 重试 3 次、超时 180s；普通/流式响应归一化为 `ChatResponse` 并累计 usage | P0 | 兼容端点返回的 tool_calls 可正常解析；流式分片可聚合出完整 content/tool_calls/usage |
| FR-04 | Agent 循环（`async def run`）：await 模型与 `ToolExecutor.execute`、执行 tool_calls 并回填、结果截断 8000 字符、步数上限、重复调用检测 | P0 | 假客户端脚本可驱动 3 步以上循环 |
| FR-05 | 文件工具：read/write/edit/list/grep；读取按行截断；grep 返回 `file:line:content` | P0 | 均限制在目标仓库根内 |
| FR-06 | Shell 工具：`async run_shell(command, cwd?, timeout=300)`（asyncio 子进程）；捕获 stdout/stderr/exit；超时杀进程组；安装类命令与仓库外 cwd → `confirm()` 询问 | P0 | 超时返回而非挂死；输出超限截断且全文入日志；拒绝安装返回错误给模型 |
| FR-07 | 路径沙箱：`async resolve` + `realpath` 前缀校验；仓库内路径直接放行；仓库外路径 → `confirm()` 询问；`..` / 符号链接逃逸同样走确认 | P0 | 用户拒绝时返回错误信息，不触碰文件；确认事件入日志 |
| FR-08 | 状态机：固定阶段顺序，每阶段结束写 `.agent/state.json`（原子替换） | P0 | 中断后 state 可读、阶段正确 |
| FR-09 | 前置层装配：`primitives.load(settings)` 在循环前加载 skills 与 MCP，生成工具定义与 prompt 片段；失败降级不阻断 | P0 | 无配置时零开销；有配置时工具可见 |
| FR-10 | INIT：目录校验；无 git 则 `git init -b main` + baseline commit；读取 AGENT.md/README；生成二级目录树 | P0 | 空目录可初始化；已有仓库不改历史 |
| FR-11 | IMPLEMENT：prompt 注入任务/规范/目录树/技能目录；工具 fs+shell+mcp；记录改动文件 | P0 | 能新增/修改文件 |
| FR-12 | 测试探测：`TEST_COMMAND` > pytest 配置 > `tests/` 或 `test_*.py` > `package.json.scripts.test` > `Makefile test` > **无测试（转 FR-13）** | P0 | 探测结果记录在日志与 state |
| FR-13 | 无测试项目：agent 生成最小测试（优先 pytest；目标环境无 pytest 时用 stdlib unittest，不强行安装），并跑绿 | P0 | 空项目也能产出可执行的最小测试 |
| FR-14 | 测试修复：失败输出尾部（4000 字符）回喂模型，最多 3 轮；每轮真实执行测试 | P0 | toy 项目失败测试能被修绿 |
| FR-15 | Review：新上下文；输入 diff（截断 60000 字符）+ 改动文件；`response_format=json_schema`；pydantic 校验；失败重试 1 次；报告含 high/medium/low | P0 | 输出结构见 §9.2 |
| FR-16 | 重构：仅处理 `high`；每轮后重跑测试；最多 2 轮；每轮记录 diff 摘要 | P0 | high 问题清零或明确放弃原因 |
| FR-17 | Git 提交：过滤 `.agent/`、`__pycache__` 等产物；LLM 生成 conventional commit（失败则模板兜底）；无改动跳过 | P0 | commit sha 记录到 state |
| FR-18 | GitHub 发布：读取必填配置 `GITHUB_TOKEN/OWNER/REPO`（`GITHUB_API_URL` 默认 `https://api.github.com`）；不推导 owner、不缺省仓库名；`GET /repos/{owner}/{repo}` → 不存在则 `POST /user/repos` → `git/trees`（base64 内联）→ `git/commits` → `git/refs`；打印 URL | P0 | 私有仓库默认；缺配置退出 10；HTTP 错误带响应体 |
| FR-19 | 日志系统：控制台精简 + JSONL 全量（请求/响应/工具/usage/异常栈）；级别可配；密钥脱敏；按 run 归档 | P0 | 可按 run_id 完整回溯一次运行 |
| FR-20 | 运行报告：结束时打印阶段耗时、测试轮数、review 统计、commit、repo URL | P1 | 失败时同样打印已完成部分 |
| FR-21 | 断点续跑：`--resume` 从上次失败阶段继续，不重复已完成阶段；同时恢复 L1 会话快照（`.agent/session.json`，损坏则空会话） | P1 | 人为中断后 resume 可继续，且对话上下文不丢 |
| FR-22 | 自身测试：路径沙箱、测试探测、review 解析、state 往返、GitHub payload、技能解析、MCP 协议、日志脱敏、假 LLM 全流程 | P1 | `pytest` 全绿且不访问网络 |
| FR-23 | Skill 前置层：扫描 `skills/`、`~/.agent-vibecoding/skills/`、`<repo>/.agent/skills/`；解析 SKILL.md frontmatter；目录注入 prompt；`load_skill` 按需加载正文 | P1 | 技能可见、按需加载、无技能零开销 |
| FR-24 | MCP 前置层：读取 `mcp.json`（项目根或用户配置），用官方 `mcp` SDK（`stdio_client` + `ClientSession`）在当前事件循环中连接，`tools/list` 合并为 `mcp__<server>__<tool>`，`tools/call` 直接转发；单服务器失败不影响其他 | P1 | 假 MCP 服务器可被调用；断开进程能回收 |
| FR-25 | GUI：FastAPI + uvicorn（127.0.0.1），启动任务、阶段进度、实时日志（SSE）、review 报告、diff、审核门按钮（通过/拒绝）、仓库链接 | P1 | 见 §9.8 |
| FR-27 | 人工审核门：REFACTOR 后汇总 diff、测试结论、review 摘要，CLI 展示并等待 `y/N`；仅 `y` 才进入 COMMIT/PUBLISH；`--yes` 跳过并记录；拒绝退出 20 并保留现场 | P0 | 拒绝后无 commit；`--yes` 时日志有风险标记 |
| FR-28 | 交互确认框架：`async confirm(action, detail, risk)`（stdin 读取放线程池）；非交互（`--no-input` 或 stdin 非 TTY）一律拒绝；`--yes` 放行；每次确认写日志（动作、决策、时间） | P0 | 假 stdin 可单测；日志含确认事件 |
| FR-26 | 端到端验收：toy 项目（含失败测试）+ 空测试项目两条路径 | P1 | 见 §12.3 |
| FR-29 | 会话记忆 L1：按 run 保存消息到 `.agent/session.json`；发送前按预算截断（保留 system、优先最近、不以 `role=tool` 开头）；原子写；`--resume` 恢复；文件损坏退化为空会话 | P0 | 见 §9.10；单测覆盖截断、tool 边界与恢复 |

---

## 8. 非功能需求

| ID | 要求 |
|---|---|
| NFR-01 | 运行时依赖仅 openai/pydantic/dotenv + 已批准新增（mcp/fastapi/uvicorn/sse-starlette，见 requirements.txt）；不得再引入其他包 |
| NFR-02 | 不依赖 sudo、rg、jq、npm 等系统工具；agent 不自行安装任何包 |
| NFR-03 | 单次任务默认 token 上限 1,000,000（可配），超限优雅终止 |
| NFR-04 | Ctrl-C 安全退出：保存 state、打印已完成阶段、退出码 130 |
| NFR-05 | 日志与异常信息不包含密钥/token；GUI 仅监听 127.0.0.1 |
| NFR-06 | 类型注解；内部 prompt 与用户面均为中文（JSON 字段名/枚举保持英文）；`python -m compileall` 与自身测试通过 |
| NFR-07 | `PUBLISH=true` 且缺 token/owner/repo 时 PRELOAD 报错退出 10；仅 `--no-publish` 才跳过发布 |
| NFR-08 | 启动到第一次 LLM 请求 < 1s（不含 MCP 服务器启动）；无 skills/mcp 时不产生额外请求 |
| NFR-09 | 技能正文按需加载，目录常驻 prompt 的字符数上限 2000 |
| NFR-10 | 异步边界：模型/工具/shell/确认/Agent 循环全部协程；文件 IO 经 `asyncio.to_thread`；日志与 state 落盘保持同步小写入（解释见 D-19），不得在协程中直接做大文件扫描或阻塞等待 |
