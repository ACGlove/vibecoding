# agent-vibecoding 需求文档

| 项 | 值 |
|---|---|
| 版本 | v0.12（多会话交接版） |
| 日期 | 2026-12-04 |
| 状态 | M1 完成 + 全异步重构 + 工具参数检查 + 工具执行器拆分 + 配置/LLM 接口分层 + 前置层 BaseTool/Skill/MCP + 提交门槛（69 个单测通过），下一步 M2 |
| 目标 | 一个用 OpenAI SDK 实现的轻量、低成本编码 Agent，完成「写码 → 测试通过 → Review → 重构 → 人工审核 → Git 提交 → 发布 GitHub」全流程，并提供可选技能/MCP 扩展与本地 GUI；安装依赖与仓库外操作必须询问用户 |

---

## 0. 状态看板

### 已完成 ✅

| 编号 | 事项 | 产出 |
|---|---|---|
| D-00 | 环境体检（工具链 / 网络 / 依赖 / 权限） | §3 |
| D-01 | 技术决策 v1：模型接入、GitHub 方式、测试判定、执行权限、Review 强度 | §4（D-01 ~ D-05） |
| D-02 | 架构与目录规划 | §5 |
| D-03 | 需求文档 v0.1 | 变更记录 §15 |
| D-04 | 技术决策 v2：轻量低成本、无测试库自写最小测试、Review 含 medium/low、日志系统、Skill/MCP 前置层、GUI 最后做 | §4（D-06 ~ D-10） |
| D-05 | 需求文档 v0.2（同步全部决策变更） | 历史版本 |
| D-06 | 技术决策 v3：人工审核门、安装/越界确认、中文 prompt、发布配置必填、MCP 官方 SDK、FastAPI GUI | §4（D-12 ~ D-17） |
| D-07 | 需求文档 v0.3 | 历史版本 |
| D-08 | 需求文档 v0.4：多会话交接规范、模型定为 DeepSeek v4.1、安装确认方式落定 | 本文件 §0.1、§16 |
| M1 | 骨架代码与单测：CLI/PRELOAD、配置校验、JSONL 日志、路径沙箱、6 个内置工具、Agent 循环、状态持久化 | `src/`、`tests/`（33 tests 通过） |
| M1.1 | 会话记忆 L1：`src/memory/session.py`（预算截断、tool_calls 安全边界、原子快照、resume 恢复）、接入 PRELOAD | `tests/test_session.py`（42 tests 通过） |
| M1.2 | 全异步重构：模型客户端 `AsyncOpenAI`、工具公共接口全部协程、文件 IO 走线程池、shell 用 asyncio 子进程、确认/路径沙箱/Agent 循环 async；测试改为只测对外接口（`asyncio.run` 驱动，不引 pytest-asyncio） | `src/confirm.py`、`src/tool/*`、`src/agent/agent_loop.py`、`tests/`（42 tests 通过） |
| M1.3 | 工具参数检查：新增 `src/tool/checker.py`（M1.4 已迁入 `src/agent/executor/checker.py`），执行前按 JSON Schema 校验参数（缺字段 / 类型 / 枚举 / 多余字段 / 非法 JSON），失败以文本回给模型；`tool/__init__.py` 保留注册表与执行入口（M1.4 起执行入口移至 executor），Agent 循环不再重复解析参数 | `src/tool/checker.py`、`src/tool/__init__.py`、`tests/test_checker.py`（45 tests 通过） |
| M1.4 | 工具执行器拆分：新增 `src/agent/executor/`，把 checker 迁入并新增 `executor.py`（执行/截断/错误包装）与 `recorder.py`（连续失败计数、达到重试上限的错误文案）；`tool/__init__.py` 退化为纯注册表，`AgentLoop` 改用 `ToolExecutor` | `src/agent/executor/*`、`src/tool/__init__.py`、`src/agent/agent_loop.py`、`tests/test_recorder.py`（48 tests 通过） |
| M1.5 | 配置与 LLM 接口分层：配置模型/环境读取/校验迁入 `src/config.py`；`src/agent/deps.py` 只保留 `ChatClient`（统一 `chat()`）、`ChatResponse`/`ToolCall`/`TokenUsage` 与流式 chunk 聚合；`AgentLoop` 不再接触 SDK 对象 | `src/config.py`、`src/agent/deps.py`、`src/agent/agent_loop.py`、`tests/test_config.py`、`tests/test_chat.py`（56 tests 通过） |
| M1.6 | 前置层工具统一：新增 `BaseTool`，内置工具、`load_skill`、MCP 工具统一注册与执行；新增 `src/skill/`、`src/mcp/` 管理器与 `primitives.load(settings)` 装配；PRELOAD 加载技能目录/MCP 并记录告警 | `src/tool/base.py`、`src/skill/*`、`src/mcp/*`、`src/primitives/*`、`src/main.py`、`tests/test_skills.py`、`tests/test_mcp.py`、`tests/test_primitives.py`（69 tests 通过） |
| M1.7 | 代码改动提交门槛：每次代码改动必须单测全绿、REQUIREMENTS 同步、只提交本次文件并推送 GitHub | §12.0、§16 |

### 未完成 ⬜

| 编号 | 事项 | 优先级 | 里程碑 |
|---|---|---|---|
| FR-08 ~ FR-09 | 状态机阶段编排、前置层装配（状态持久化已完成；前置层随 M5 实现） | P0 | M2 / M5 |
| FR-27 | 人工审核门（`src/confirm.py` 确认机制已完成，接入流水线待做） | P0 | M4 |
| FR-10 ~ FR-13 | 初始化、实现、测试探测、测试修复闭环（含无测试库时自写最小测试） | P0 | M2 |
| FR-14 ~ FR-17 | Review（结构化，含 medium/low）、重构闭环、Git 提交、GitHub REST 发布 | P0 | M3 ~ M4 |
| FR-23 ~ FR-24 | Skill/MCP 前置层与阶段循环集成（manager 与 PRELOAD 装配已完成） | P1 | M5 |
| FR-18 ~ FR-22 | 日志、运行报告、断点续跑、自身测试 | P1 | M6 |
| FR-26 | 端到端验收 | P1 | M6 |
| FR-25 | GUI 图形界面（FastAPI） | P1 | M7 |

> 状态维护规则：每完成一个 FR，在本节对应行打 ✅ 并补产出链接；代码合入后才算完成。决策变更必须写入 §4 与 §15。

### 0.1 给下一个会话的快速上手

**本文档是唯一契约**：决策、FR、配置、接口以这里为准，不要依赖聊天记录。多个会话接力开发时，每个会话都从本节开始。

1. 读 §4 决策 → §7 FR → §13 里程碑，确认哪些已做、哪些要做；
2. 跑 `.venv/bin/python -m pytest -q` 与 `git status`，以代码现状为准；
3. 挑 §0 未完成里优先级最高的 FR，按 §13 对应里程碑实现；
4. 结束前更新：§0 看板（✅/进行中）、§15 变更记录；接口或行为变化同步 §5/§6/§9/§10；
5. 按 §12.0 跑测试、提交并推送；不要重开已定决策，有新决策追加到 §4 并写理由。

**常用命令**：

```bash
.venv/bin/python -m src.main --help
.venv/bin/python -m pytest -q
uv pip install -r requirements.txt --python .venv/bin/python   # 仅在新依赖获批后
```

**代码约定**：仅 stdlib + 既有依赖；中文注释/日志；工具错误以文本返回而非抛异常；阶段门禁在代码里强制；commit 只包含本次 agent 改动的文件。

---

## 1. 目标与成功标准

**核心目标**：给编程用户**轻量、低成本**的编码体验——启动快、依赖少、token 花费可控、结果可追溯；默认在 commit/publish 前停下等人工审批。

输入：一个本地目录（目标仓库）+ 一句自然语言任务。

输出：代码修改 + 通过的测试 + review 记录 + 本地 git commit + GitHub 上的仓库（可选）。

**成功标准（可复现验收）**：

1. 给一个含失败测试的 Python toy 项目，执行 `python -m src.main --repo /path/to/toy "修复 xxx"`，`pytest` 变绿且本地产生 commit；
2. 给一个**完全没有测试**的项目，agent 能自行生成最小测试并跑绿；
3. review 报告包含 high / medium / low 三级问题，其中 high 必须被处理；
4. **人工审核门**：REFACTOR 完成后展示 diff、测试结论与 review 摘要，用户确认（y）后才 commit + push；拒绝则保留现场并以退出码 20 结束；
5. 配置 token 与 owner/repo 后，GitHub 上出现内容一致的仓库；缺发布配置时 PRELOAD 直接报错退出 10，不静默跳过；
6. 日志可完整还原一次运行的每个 LLM 请求、工具调用、确认事件与错误；
7. 若目标项目定义了 skills 或 mcp.json，agent 在进入循环前已加载对应能力；
8. 提供本地 GUI（FastAPI），可启动任务、审批、实时查看进度/日志/review/diff。

---

## 2. 范围

### 2.1 In scope

- CLI 一次执行完整流水线；支持 `--resume` 断点续跑
- 人工审核门：diff + 测试结论 + review 摘要 → 用户确认后才提交与发布
- 交互确认：安装命令、仓库外文件读写、仓库外 cwd 的 shell 必须询问；`--no-input` 时拒绝
- 目标项目以 Python 为主；测试命令可配置；无测试时自动生成最小测试
- `chat.completions` 接口，兼容 OpenAI 官方与第三方兼容端点
- 通过 GitHub REST API 发布（受网络约束，见 §3）
- Skill 前置层：启动时扫描技能目录，按需加载（渐进式披露，省 token）
- MCP 前置层：启动时连接 MCP 服务器并合并其工具
- 结构化日志系统（JSONL + 控制台，脱敏、可回溯）
- 本地 GUI（**最后制作**，M7）

### 2.2 Out of scope（本期）

- 多 Agent 并行；基于已有仓库提 PR / 增量推送历史
- 自动安装任何依赖：检测到安装动作只询问用户，绝不自行执行；系统包（sudo/apt）一律不做
- MCP 的 HTTP/SSE 传输（先只支持 stdio）
- 多语言项目的完整构建/依赖安装自动化（Python 之外尽力而为）
- 云端部署、多用户、权限体系（GUI 仅本机 127.0.0.1）

---

## 3. 环境实测约束（2026-12-01）

| 项 | 实测结果 | 对设计的影响 |
|---|---|---|
| 系统 | Ubuntu 26.04 WSL2 | — |
| Python | 系统 3.14.4；项目 `.venv` 为 3.12.16（uv 管理） | 统一用 `.venv`，代码兼容 3.12 |
| 依赖 | openai 3.60.0（基于 `httpx2` 的变体）、pydantic 2.14、pytest 9.2、python-dotenv、truststore；mcp 2.3.0（官方 SDK）、uvicorn 0.55、starlette 1.10、sse-starlette 3.7 已装 | MCP 直接使用官方 SDK；GUI 栈已具备；仅缺 fastapi（0.165，见 requirements.txt，待批装） |
| 包管理 | venv 无 pip，用 `uv pip install`；清华 PyPI 镜像可用 | 需要依赖时用 uv |
| git | 2.53，已配 user.name/email；仓库尚未 init | 首次运行需 `git init` |
| GitHub | `api.github.com` 通；`github.com` / `raw.githubusercontent.com` / `codeload` 均不可达；无 `gh`、无 SSH key | 发布只能走 REST API，不能用 `git push` |
| 系统工具 | 有 node v22 / curl / wget / openssl；缺 npm、gcc、make、rg、jq、fd、tree | glob/grep 用 Python 实现；不依赖外部命令 |
| sudo | 需要密码，不可用 | 不安装系统包，不假设有 apt 权限 |
| 磁盘 | 剩余 953G | 充足 |
| 占位文件 | `.env`、`AGENT.md` 为空；`src/` 下 5 个空文件 | 按现有骨架填充 |

---

## 4. 已确认决策（含变更记录）

| 编号 | 决策项 | 结论 | 理由 |
|---|---|---|---|
| D-01 | 模型接入 | 同一份代码同时支持 OpenAI 官方与第三方兼容端点，`.env` 切换（`OPENAI_BASE_URL` + `OPENAI_MODEL`） | 官方不可用时仍可工作；只用 `chat.completions` 保证兼容性 |
| D-02 | GitHub 上传 | 用 PAT 走 REST Git Data API，不使用 `git push`、不依赖 `gh` | github.com 的 git 端口在本机不通，API 是唯一可达路径 |
| D-03 | 测试判定 | 自动探测测试命令，`TEST_COMMAND` 可覆盖；以退出码 0 为通过 | 适配不同项目；保留人工指定逃生口 |
| D-04 | 执行权限（v0.3 修订） | 目标仓库内写文件 / 跑测试 / 只读 git 自动执行；**安装依赖、操作仓库外文件、commit/push 必须人工确认**；非交互模式一律拒绝 | 用户明确要求：涉及安装与沙箱外文件都要询问 |
| D-05 | Review 修改阈值 | 只自动修 `high`（bug / 阻断项）；medium/low 只报告 | 避免无意义改动，保证流程收敛 |
| D-06 | 产品定位 | **轻量、低成本**是核心目标：少依赖、快启动、token 预算可控、技能按需加载 | 用户明确要求 |
| D-07 | 无测试库的项目 | **不报错**：agent 自行生成最小测试（优先 pytest，缺失时用 stdlib unittest）并跑绿 | 用户明确要求：没有测试就让 agent 写 |
| D-08 | Review 覆盖面 | 报告**包含 medium / low**（命名、重复代码等），供人查看；仅 high 自动修 | 用户明确要求；多花 token 很少 |
| D-09 | 日志系统 | 提升为一等公民：结构化 JSONL + 控制台、脱敏、异常栈、每次请求 usage、按 run 归档 | 用户要求便于后续 bug 排查 |
| D-10 | Skill / MCP 前置层 | 在 Agent Loop 开始前加载：Skill 目录扫描 + MCP 服务器连接，产物注入工具注册表与 system prompt | 用户明确要求 |
| D-11 | GUI | **要做**，但放在最后（M7）；本地 Web 界面，技术栈见 D-17 | 用户改变主意；先保证核心链路 |
| D-12 | 人工审核门 | REFACTOR 后进入 HUMAN_REVIEW：展示 diff、测试结论、review 摘要，用户 `y` 确认后才 COMMIT → PUBLISH；拒绝则保留现场、退出码 20；`--yes` 显式跳过（日志记录风险） | 用户明确要求：确认后才 commit 和 push |
| D-13 | Prompt 语言 | 内部 system prompt、工具说明、用户面输出均用中文；JSON 字段名/枚举值保持英文 | 用户明确要求 |
| D-14 | 安装与越界策略 | agent 不自动安装任何包；检测到安装命令、仓库外路径读写、仓库外 cwd → `confirm()` 询问；拒绝则把错误返回给模型，不中断流程；`--no-input` 直接拒绝；每次确认事件入日志 | 用户明确要求：安装与沙箱外操作需要询问 |
| D-15 | 发布配置 | 用户必须预先配置 git `user.name/email`、`GITHUB_TOKEN/OWNER/REPO`（可选 `GITHUB_API_URL`）；不推导、不缺省；`PUBLISH=true` 且缺失 → PRELOAD 退出 10 | 用户明确要求：自己配好地址与密钥 |
| D-16 | MCP 实现 | 使用已安装的官方 `mcp` 2.3.0 SDK（`ClientSession` + `stdio_client`，异步）；直接在当前事件循环用 `AsyncExitStack` 管理连接，不手写 JSON-RPC | 官方库已装；项目已全异步（D-19），无需后台线程/同步外观 |
| D-17 | GUI 技术栈 | FastAPI 0.165 + uvicorn 0.55 + sse-starlette 3.7；依赖写入 `requirements.txt` 由用户批量安装 | 用户选择 FastAPI |
| D-19 | 异步架构 | 全链路协程：模型调用用 `AsyncOpenAI`；工具 handler 统一为 `async`；文件扫描/大文件读取经 `asyncio.to_thread`；shell 用 `asyncio.create_subprocess_exec` + `wait_for`；确认读 stdin 也放线程池。**日志与 state 落盘保持同步小写入**（微秒级 append，避免把 async 传染到每个调用点），不得在协程里直接做大文件扫描或阻塞等待 | 用户要求整仓异步、工具执行协程异步进行；保持轻量（D-06），不引入 pytest-asyncio 等新依赖 |
| D-18 | 会话记忆分层 | 只做 **L1 工作记忆**（`src/memory/session.py`：messages + 发送前预算截断 + `.agent/session.json` 快照/恢复）与既有 **L2 运行状态**（`.agent/state.json`）；**不做长期用户偏好记忆**，不引入向量库/embedding；审计轨迹继续由 JSONL 日志负责 | 用户明确：记忆指「使用者」侧的会话上下文，不需要长期偏好；保持轻量、少依赖（D-06） |

**变更说明（v0.1 → v0.2）**：

- GUI：v0.1 曾列为 out of scope，v0.2 改为 in scope，排在 M7 最后。
- 无测试库：v0.1 计划「报错退出」，v0.2 改为 agent 自写最小测试（D-07）。
- Review：v0.1 未明确 medium/low 的呈现，v0.2 明确报告全量、只修 high（D-05 + D-08）。
- 新增：轻量低成本目标（D-06）、结构化日志（D-09）、Skill/MCP 前置层（D-10）。

**变更说明（v0.2 → v0.3）**：

- 执行权限 D-04 修订：不再全自动；安装、仓库外操作、commit/push 需人工确认（D-12、D-14）。
- 新增人工审核门 HUMAN_REVIEW（D-12）：确认后才 commit + push，拒绝退出 20。
- Prompt 改为中文（D-13）。
- 发布配置改为必填、不推导（D-15）：缺 token/owner/repo 直接退出 10。
- MCP 改用官方 SDK，不再手写 JSON-RPC（D-16）。
- GUI 栈定为 FastAPI，新增依赖写入 `requirements.txt`（D-17）。

---

## 5. 总体架构

### 5.1 目录结构

```
agent-vibecoding/
├── AGENT.md                  # 项目规范（也是 agent 读目标仓库时的同类输入）
├── REQUIREMENTS.md           # 本需求文档
├── .env.example              # 配置模板（不含真实密钥）
├── .gitignore
├── pyproject.toml            # 项目元数据、pytest 配置
├── requirements.txt          # 新增依赖批装清单（mcp / fastapi / uvicorn / sse-starlette）
├── skills/                   # 内置技能（SKILL.md 目录）
├── mcp.json.example          # MCP 服务器配置模板
├── src/
│   ├── __init__.py
│   ├── main.py               # CLI 参数解析 + 流水线编排入口
│   ├── config.py             # Settings、.env/环境变量读取、PRELOAD 校验
│   ├── log.py                # 日志初始化、JSONL handler、脱敏、异常捕获
│   ├── confirm.py            # 交互确认（安装、仓库外操作、审核门；非交互拒绝）
│   ├── agent/
│   │   ├── __init__.py
│   │   ├── deps.py           # ChatClient：统一 chat()、流式解析、usage 统计
│   │   ├── agent_loop.py     # 通用 tool-calling 循环
│   │   ├── executor/         # 工具执行层：参数检查、失败记录、协程执行
│   │   │   ├── __init__.py
│   │   │   ├── checker.py    # JSON 解析 + schema 校验
│   │   │   ├── executor.py   # ToolExecutor：查表、执行、截断、错误包装
│   │   │   └── recorder.py   # 连续失败计数 + 工具错误文案
│   │   ├── prompts.py        # 各阶段 system prompt 与模板
│   │   └── phases.py         # PRELOAD/INIT/IMPLEMENT/TEST/REVIEW/REFACTOR/COMMIT/PUBLISH
│   ├── memory/
│   │   ├── __init__.py
│   │   ├── session.py        # L1 会话记忆：消息保存、发送窗口截断、快照/恢复
│   │   └── state.py          # L2 运行状态：RunState 定义、JSON 持久化、--resume 加载
│   ├── skill/
│   │   ├── __init__.py
│   │   └── manager.py        # SkillManager：SKILL.md 扫描、frontmatter、load_skill
│   ├── mcp/
│   │   ├── __init__.py
│   │   └── manager.py        # McpManager：mcp.json、stdio 连接、tools/list 包装
│   ├── primitives/
│   │   ├── __init__.py       # 前置层装配：skills + mcp → BaseTool 列表 / prompt
│   │   ├── skills.py         # 兼容导出 src.skill
│   │   └── mcp.py            # 兼容导出 src.mcp
│   ├── tool/
│   │   ├── __init__.py       # 工具注册表：name -> BaseTool
│   │   ├── base.py           # BaseTool：统一 schema + 异步 execute
│   │   ├── fs.py             # read/write/edit/list/grep
│   │   ├── shell.py          # run_shell（超时、截断、进程组 kill）
│   │   └── github.py         # GitHub REST 客户端
│   └── webui/                # M7：本地 GUI（FastAPI）
│       ├── server.py         # FastAPI 应用：REST + SSE + 审批接口
│       └── static/index.html
└── tests/
    ├── test_paths.py
    ├── test_testdetect.py
    ├── test_review_parse.py
    ├── test_state.py
    ├── test_session.py
    ├── test_github_payload.py
    ├── test_skills.py
    ├── test_mcp.py
    ├── test_primitives.py
    ├── test_recorder.py
    ├── test_config.py
    ├── test_chat.py
    ├── test_log_redact.py
    └── test_pipeline_fake_llm.py
```

### 5.2 模块职责

| 模块 | 职责 | 不做什么 |
|---|---|---|
| `main.py` | 解析参数、初始化日志、加载配置、创建 RunState、驱动 `primitives.load()` + `phases.run()` | 不含业务判断 |
| `config.py` | Settings（pydantic）、`.env`/环境变量读取、CLI 覆盖、PRELOAD 校验 | 不创建 LLM 客户端；不含业务判断 |
| `log.py` | 日志级别、JSONL 落盘、控制台输出、密钥脱敏、未捕获异常记录 | 不写业务事件语义 |
| `agent/deps.py` | `ChatClient` 统一 `chat()`、普通/流式响应归一化、usage 统计 | 不读环境变量；不含 prompt |
| `agent/agent_loop.py` | 单阶段内「请求 → 执行工具 → 回填 → 再请求」；工具执行委托 `ToolExecutor` | 不知道阶段语义 |
| `agent/executor/*` | 工具执行层：`checker.py` 校验参数、`executor.py` 统一执行/截断/错误包装、`recorder.py` 统计连续失败并生成提示 | 不生成工具 schema；不认识阶段 |
| `agent/prompts.py` | 各阶段 system prompt、技能目录章节、handoff 模板 | 不含执行逻辑 |
| `tool/base.py` | `BaseTool`：name/description/JSON Schema/异步 execute；普通工具传 handler，特殊工具可覆盖 execute | 不做参数检查、不执行确认 |
| `skill/manager.py` | 扫描技能目录、解析 frontmatter、维护优先级、生成 `load_skill` 与目录片段 | 不执行技能内脚本；正文不常驻 prompt |
| `mcp/manager.py` | 读取 mcp.json、stdio 连接、`tools/list` 包装为 `mcp__<server>__<tool>`、`tools/call` 转发与 close | 不做工具语义判断；单服务器失败不阻断 |
| `agent/phases.py` | 阶段门禁、重试、交接、读写 state | 不直接拼 prompt 细节 |
| `memory/session.py` | L1 会话记忆：消息保存、发送窗口截断（保留 system、不以 tool 开头）、快照读写 | 不含阶段语义；不做长期偏好记忆 |
| `memory/state.py` | RunState、原子写盘、恢复 | 不做日志 |
| `primitives/__init__.py` | `load(settings)` 聚合技能/MCP 工具、目录片段与告警；`close()` 回收 MCP | 不直接执行工具；不参与阶段判断 |
| `primitives/skills.py` / `primitives/mcp.py` | 兼容导出 `src.skill` / `src.mcp`，保持 §5.1 的模块边界 | 不重复实现 |
| `confirm.py` | 交互确认：安装命令、仓库外路径、审核门；`--no-input` 拒绝、`--yes` 放行 | 不做业务判断 |
| `tool/*` | 内置工具实现 + JSON schema；统一继承/实例化 `BaseTool`；敏感操作调用 `confirm()` | 不做参数检查与执行编排、不自行安装、不绕过确认 |
| `webui/*` | FastAPI：REST 接口、SSE 推送、审批按钮、静态页面 | 不承载编排逻辑 |

### 5.3 数据流

```
CLI(main)
  │  读 .env → Settings；初始化日志(.agent/logs/<run_id>.jsonl)
  ▼
primitive.load()  ← 前置层，在 Agent Loop 之前
  ├─ skills.scan()   → 技能目录（name/description）+ 按需加载工具
  └─ mcp.connect()   → tools/list 合并为 mcp__<server>__<tool>
  ▼
phases.run(state)
  │  INIT → IMPLEMENT → TEST ⟳ → REVIEW → REFACTOR ⟳ → HUMAN_REVIEW → COMMIT → PUBLISH → DONE
  │        │              │         │          │             │
  │        ▼              ▼         ▼          ▼             ▼
  │    AgentLoop ←→ ToolRegistry(fs, shell, +skills, +mcp)   confirm() 等待 y/N
  │        │                                        GitHub REST (httpx2)
  │        └── OpenAI SDK (chat.completions)
  ▼
RunState(.agent/state.json) + 日志 + review(.agent/review-*.json) + 审批记录 + GUI 事件流
```

**架构原则**：

1. **前置层先于循环**：技能与 MCP 在第一个 LLM 请求之前完成装配；无 skills / 无 mcp.json 时零开销。
2. **阶段门禁由代码强制**，LLM 只在阶段内部自由行动；测试未过、review 未完成不进入下一步。
3. **Review 使用全新上下文**，不继承实现阶段对话，避免「自己审自己」的确认偏差。
4. **单一 Agent 循环 + 多阶段 prompt**：状态集中、成本低、易调试。
5. **工具面最小**：内置 6 个（读/写/改/列目录/grep/shell），git 与 GitHub 由阶段代码直接执行；技能与 MCP 只做增量。
6. **渐进式披露**：技能只把 name/description 放进 prompt，正文按需 `load_skill` 读取，控制 token。

---

## 6. 运行流程与状态机

```
PRELOAD（日志、配置、skills、MCP）
   │
   ▼
INIT ──▶ IMPLEMENT ──(无 tool_call 或 max_steps)──▶ TEST
             ▲                                       │
             │                          ┌────────────┴────────────┐
             │                          ▼                         ▼
             │                    exit=0 绿                  exit≠0 红
             │                          │                         │
             │                          │              修复轮次 <3 且非致命
             │                          │                   └─▶ IMPLEMENT(修复)
             │                          ▼
             ├────────────────────── REVIEW ◀── 需要重审（≤2 轮）
             │                          │
             │                          ▼
             │                     REFACTOR ──▶ 重跑测试（红则修复）
             │                          │
             │                          ▼
             │                     HUMAN_REVIEW ──(n)──▶ 退出 20（保留现场）
             │                          │ (y)
             │                          ▼
             │                       COMMIT
             │                          │
             │                          ▼
             └────────────────────── PUBLISH ──▶ DONE
```

| 阶段 | 输入 | 工具 | 门禁（必须满足才推进） | 产物 |
|---|---|---|---|---|
| PRELOAD | 配置、技能目录、mcp.json | 无 | 日志可用；技能解析失败仅告警；MCP 失败仅告警 | 技能目录、MCP 工具列表、会话快照 |
| INIT | 任务、目录 | 无 | 目录存在；git 仓库就绪（无则 init + baseline commit） | baseline_sha、repo map、AGENT.md |
| IMPLEMENT | 任务、repo map、规范、技能目录 | fs + shell + mcp | 模型主动停止或达 max_steps | 改动文件列表 |
| TEST | 探测出的测试命令 | fs + shell | 退出码 0（最多 3 轮修复）；无测试则先生成最小测试 | 每轮命令/耗时/尾部输出 |
| REVIEW | baseline 以来 diff、改动文件、规范 | 只读 fs + skill | 合法 JSON（失败重试 1 次） | `review-<n>.json`（含 medium/low） |
| REFACTOR | high 问题清单 | fs + shell + mcp | 修改后测试仍为绿（最多 2 轮） | 每轮改动摘要 |
| HUMAN_REVIEW | diff、测试结论、review 摘要 | 无（confirm.py） | 用户输入 `y`；`--yes` 视为通过；拒绝退出 20 | 审批记录（y/n、时间） |
| COMMIT | git status、阶段摘要 | 无（代码执行 git） | 有改动；commit 成功 | commit sha |
| PUBLISH | 已提交内容 | 无（代码调 REST） | 建仓 + tree/commit/ref 成功 | 仓库 URL |

**失败处理**：任一阶段失败 → state 落盘 → 打印失败阶段与原因 → 非零退出码。不自动回滚，保留现场；`baseline_sha` 供手动回滚。

---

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

---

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

---

## 10. 配置项（`.env`）

| 键 | 必填 | 默认 | 说明 |
|---|---|---|---|
| `OPENAI_API_KEY` | 是 | — | 官方或兼容端点的 key |
| `OPENAI_BASE_URL` | 否 | 空（官方） | 兼容端点地址 |
| `OPENAI_MODEL` | 否 | `deepseek-v4.1` | 用户选定；OpenAI 兼容端点，`OPENAI_BASE_URL` 由用户填写 |
| `AGENT_TEMPERATURE` | 否 | `0.2` | review 阶段固定 0 |
| `MAX_STEPS_PER_PHASE` | 否 | `40` | 每阶段工具循环上限 |
| `MAX_TOKENS_TOTAL` | 否 | `1000000` | 单次任务 token 预算 |
| `TEST_COMMAND` | 否 | 空=自动探测 | 如 `python -m pytest -q` |
| `SHELL_TIMEOUT` | 否 | `300` | 秒 |
| `SKILLS_DIRS` | 否 | 内置 `skills/`、`~/.agent-vibecoding/skills/`、`<repo>/.agent/skills/` | 路径分隔符分隔（Linux 为 `:`），后者优先；`<repo>` 替换为目标仓库 |
| `MCP_CONFIG` | 否 | `<repo>/mcp.json` | 无文件则跳过 |
| `LOG_LEVEL` | 否 | `info` | `debug/info/warn/error` |
| `LOG_KEEP_RUNS` | 否 | `20` | 保留最近运行数 |
| `PUBLISH` | 否 | `true` | 是否发布到 GitHub；`false` 或 `--no-publish` 时跳过 |
| `GITHUB_TOKEN` | 发布时必填 | — | 需 `repo` 权限；缺失且 PUBLISH=true → 退出 10 |
| `GITHUB_OWNER` | 发布时必填 | — | 用户或组织；不推导 |
| `GITHUB_REPO` | 发布时必填 | — | 仓库名；不用目录名缺省 |
| `GITHUB_API_URL` | 否 | `https://api.github.com` | GitHub REST 地址 |
| `GIT_REMOTE_URL` | 否 | 空 | 仅记录/展示；发布仍走 REST |
| `GITHUB_PRIVATE` | 否 | `true` | 私有仓库 |

---

## 11. 错误处理与退出码

| 场景 | 行为 | 退出码 |
|---|---|---|
| 成功（含发布跳过） | 打印报告 | 0 |
| 配置错误 / 目录不存在 | 明确提示缺什么 | 10 |
| 测试未通过（修复轮次耗尽） | 打印失败测试与最近 diff | 11 |
| LLM 调用失败（重试后）/ token 超限 | 保存 state | 12 |
| Review 输出无法解析 | 降级为纯文本摘要并继续 | 13 |
| git commit 失败 | 打印 git 输出 | 14 |
| GitHub 发布失败 | 打印 HTTP 状态与响应体 | 15 |
| 用户在审核门拒绝（`n`） | 不提交、不发布，保留工作区与 state | 20 |
| Skill 解析失败 | 告警并跳过该技能（不影响退出码） | — |
| MCP 服务器不可用 | 告警并跳过该服务器（不影响退出码） | — |
| Ctrl-C | 保存 state，提示 `--resume` | 130 |

---

## 12. 测试策略

### 12.0 代码改动提交门槛（必做）

每次代码改动都必须完成以下步骤，缺一不可；未提交、未推送视为改动未完成。

1. **测试全绿**：`.venv/bin/python -m pytest -q` 必须全部通过；涉及入口、编译或配置的改动，再跑 `.venv/bin/python -m compileall -q src tests` 与 `.venv/bin/python -m src.main --help`。
2. **文档同步**：更新本文件 §0 看板与 §15 变更记录；功能、接口、配置、行为变化同步对应章节（§5/§6/§7/§9/§10/§12）。
3. **只提交本次文件**：用显式路径 `git add <file>`，禁止 `git add -A`；提交前确认 `.env`、`.venv/`、`.agent/`、`.pytest_cache/` 未进入暂存区。
4. **提交信息**：按 §9.3 使用 `<type>(<scope>): <subject>`，正文写 3 行以内要点。
5. **推送**：`git push origin <当前分支>` 必须成功；push 失败要报告具体原因，不得静默跳过或只留在本地。

### 12.1 单元测试（不访问网络，只测对外接口）

> 测试原则：每个模块只通过公开类/函数/方法验证行为，不直接测私有实现；协程接口统一用 `asyncio.run(...)` 驱动，不引入 pytest-asyncio（D-06/NFR-01）。

- 路径沙箱：正常 / `..` / 绝对路径 / 符号链接逃逸 / 仓库外确认（mock）
- 工具格式：内置工具全部为 `BaseTool`，注册表可注册/读取/生成定义，执行走 `await tool.execute()`
- 工具参数：合法 / 缺字段 / 类型错误 / 非法枚举 / 多余字段 / 非法 JSON / 可选 null
- 工具失败记录：连续失败计数、成功清零、达到重试上限的提示文案
- 配置：默认值 / 环境变量解析 / CLI 覆盖 / 校验问题汇总
- LLM 接口：普通响应归一化 / 流式 content、tool_call 分片与 usage 聚合 / 请求参数
- 确认框架：交互 y/n、`--yes`、`--no-input`、非 TTY 拒绝、确认事件日志
- 审核门：`y` 才提交、`n` 退出 20、`--yes` 跳过、拒绝后无 commit
- 测试探测：各种项目布局的优先级；无测试时的生成分支
- Review JSON：合法 / 缺字段 / 非法枚举 / 非 JSON
- State：写盘-读回往返、原子替换
- GitHub payload：文件清单 → tree 结构、base64 正确性
- Skill：frontmatter 解析、优先级、按需加载、坏技能告警、目录截断、无技能零工具
- MCP：官方 SDK 封装层（假 `ClientSession` / 假 `stdio_client`）、tools/list 合并、错误/超时、单服务器隔离、close 回收
- 前置层装配：技能工具 + MCP 工具 + prompt 片段 + warnings 聚合
- 日志：脱敏规则、JSONL 结构、轮转

### 12.2 集成测试（假 LLM，不访问网络）

用脚本化 FakeClient 按顺序返回 `tool_calls`，在临时目录（git init）跑 PRELOAD→INIT→IMPLEMENT→TEST→REVIEW→HUMAN_REVIEW（`--yes`）→COMMIT，断言文件内容、测试结果、review 解析、commit 存在；PUBLISH 用 FakeGitHub；技能与 MCP 用假实现。

### 12.3 端到端（需真实 key，手动触发）

1. toy 项目：已存在 bug 的 calculator + 失败测试 → 修绿 → review → commit ；
2. 空项目（无任何测试）：任务「实现 xx 并测试」→ agent 生成最小测试并跑绿；
3. 配好 `GITHUB_TOKEN` 时发布到私有仓库并校验内容一致。

---

## 13. 里程碑

| 里程碑 | 内容 | 验收 |
|---|---|---|
| M0 ✅ | 环境体检、决策 v1/v2、需求文档、架构 | 本文档评审通过 |
| M1 ✅ | 骨架：CLI、配置、日志、state、工具、沙箱、循环、确认框架（`confirm.py`）、会话记忆 L1、全异步化（D-19）、前置层装配接口（技能/MCP 先空实现） | 假客户端跑通一次工具调用；沙箱/确认/日志/会话测试通过（42 项） |
| M2 | INIT/IMPLEMENT/TEST 探测、修复闭环、无测试自写最小测试；会话记忆（L1）接入阶段循环（阶段编排全部 await） | toy 失败测试修绿；空项目生成测试并跑绿；长会话按预算截断 |
| M3 | REVIEW/REFACTOR（含 medium/low 报告） | 生成结构化 review；high 被处理且测试保持绿 |
| M4 | HUMAN_REVIEW 审核门、COMMIT/PUBLISH（发布配置必填） | 审核通过才 commit；拒绝退出 20；真实 token 发布成功 |
| M5 | Skill 前置层 + MCP 前置层（官方 mcp SDK） | 技能按需加载；假 MCP 工具可调用；失败不阻断主流程 |
| M6 | 日志完善、运行报告、resume、自身测试、e2e | `pytest` 全绿；两条 e2e 通过 |
| M7 | GUI（FastAPI，最后） | 浏览器中启动任务、审核、看到实时日志/进度/review/diff |

---

## 14. 待确认事项

| ID | 问题 | 状态 | 结论 |
|---|---|---|---|
| Q1 | 默认模型名 | 已定 | `deepseek-v4.1`（DeepSeek 的 OpenAI 兼容端点；`OPENAI_BASE_URL` 用户填） |
| Q2 | commit 策略 | 已定 | 人工审核通过才 commit + push；INIT 时无仓库则 baseline commit；失败不回滚 |
| Q3 | Prompt 语言 | 已定 | 内部 prompt 与用户面均中文 |
| Q4 | 目标仓库位置 | 待定 | 任意路径；开发测试放 workspace 子目录 |
| Q5 | 目标项目安装依赖 | 已定 | 不允许自动安装；安装动作与仓库外操作必须询问用户；非交互拒绝 |
| Q6 | 仓库名 / owner | 已定 | 用户必须预配 `GITHUB_TOKEN/OWNER/REPO`，不推导 |
| Q7 | GUI 技术栈 | 已定 | FastAPI + uvicorn + sse-starlette |
| Q8 | MCP 传输范围 | 待定 | 仅 stdio；HTTP/SSE 留 P2 |
| Q9 | MCP 实现方式 | 已定 | 官方 `mcp` 2.3.0 SDK（当前事件循环 + `AsyncExitStack`，异步直连） |
| Q10 | GUI 功能范围 | 已定 | 启动/停止 + 进度 + 日志 + review + diff + 审核 + 链接，不含在线编辑代码 |
| Q11 | 审核门拒绝后的交互 | 已定 | v1 直接退出 20；GUI 后续可加「返回修改」按钮 |

---

## 16. 多会话协作规范

本项目由多个会话接力开发，**本文件是唯一契约**，聊天记录不参与交接。

- **开工**：读 §0.1 → 跑 `.venv/bin/python -m pytest -q` → `git status` → 从 §0 看板挑优先级最高的未完成 FR。
- **收尾**：更新 §0 看板与 §15 变更记录；接口/行为变化同步 §5/§6/§9/§10；踩过的坑写进对应 FR 的验收列或 §15。
- **模块归属**：`src/agent/*` 循环、阶段、LLM 接口与工具执行器、`src/tool/*` 工具实现与 `BaseTool`、`src/skill/*` 技能、`src/mcp/*` MCP、`src/primitives/*` 前置层装配、`src/webui/*` GUI、`src/config.py`/`src/log.py`/`src/confirm.py`/`src/memory/state.py` 基础设施；跨模块改动先在 §4 记决策。
- **Git**：agent 只提交本次运行改动的文件，禁止 `git add -A`；禁止 amend/rebase 既有历史；仓库初始化与 remote 由用户完成，之后每次代码改动必须按 §12.0 提交并推送；发布仍走 REST。
- **红线**：不自动安装依赖；不操作仓库外文件（先 `confirm()`）；不伪造测试通过；不绕过 HUMAN_REVIEW 审核门；不把密钥写入日志或文档。
- **代码风格**：面向对象组织（一个模块一个入口类/数据类，状态放实例）；每个文件头部必须写两节——「功能简介」与「对外接口」（列出公开类/函数/方法签名）；关键分支、坑位写中文注释，注释解释「为什么」而不复述代码。
- **异步约定**：公开 API 默认协程；阻塞 IO 必须 `await asyncio.to_thread(...)` 或 asyncio 子进程；不要新增同步工具入口把事件循环卡住；测试用 `asyncio.run` 驱动对外接口。
- **交接最小信息**：当前阶段、未完成 FR 编号、已知坑（写进 §15 或 FR 验收列），下个会话无需追问即可继续。

---

## 15. 变更记录

| 版本 | 日期 | 变更 |
|---|---|---|
| v0.1 | 2026-12-01 | 初稿：环境结论、5 项决策、架构、FR/NFR、接口契约、测试策略、里程碑 |
| v0.2 | 2026-12-01 | 新增：轻量低成本定位（D-06）、无测试库自写最小测试（D-07）、review 含 medium/low（D-08）、结构化日志系统（D-09）、Skill/MCP 前置层（D-10）、GUI 最后做（D-11）；同步更新架构目录、数据流、FR-09/12/13/15/19/23/24/25/26、NFR-08/09、§9.5–9.8、配置项、测试策略、里程碑 M1–M7、待确认事项 |
| v0.3 | 2026-12-01 | 新增人工审核门（D-12/HUMAN_REVIEW/退出码 20）、中文 prompt（D-13）、安装与仓库外操作确认（D-14/FR-27/FR-28）、发布配置必填不推导（D-15）、MCP 改用官方 SDK（D-16）、GUI 改用 FastAPI（D-17）；更新 §0–§2、§4–§7、§8 NFR、§9.1/9.4/9.7/9.8/9.9、§10 配置、§11 退出码、§12 测试、§13 里程碑 M1–M7、§14 待确认；新增 `requirements.txt`、`src/confirm.py` |
| v0.4 | 2026-12-01 | 多会话交接版：新增 §0.1 快速上手、§16 协作规范；模型定为 `deepseek-v4.1`（Q1）；确认安装为「弹确认、批准执行」（D-14）；Q11 定稿（拒绝即退出 20）；新增 `pyproject.toml` 与 M1 骨架代码 |
| v0.5 | 2026-12-01 | M1 完成：CLI/PRELOAD、配置校验、JSONL 日志与脱敏、路径沙箱、6 个工具、Agent 循环、状态持久化；33 个单测通过；`python -m src.main --help` 与 PRELOAD 冒烟验证通过；FR-01 ~ FR-07 完成，剩余 FR-08（编排）转 M2 |
| v0.6 | 2026-12-01 | 会话记忆分层（D-18）：新增 `src/memory/session.py` 与会话快照 §9.10、FR-29；接入 PRELOAD（resume 恢复）；不做长期用户偏好记忆；补充模块「功能简介/对外接口」与 OOP 代码约定（§16）；新增 `.gitignore`；测试 42 全绿 |
| v0.7 | 2026-12-01 | 全异步重构（D-19）：`AsyncOpenAI`、工具 handler 全协程、文件 IO 线程池、shell asyncio 子进程、确认读 stdin 线程池；日志/state 保持同步小写入；测试改为只测对外接口并用 `asyncio.run` 驱动（不引 pytest-asyncio）；新增 NFR-10 异步边界；测试 42 全绿 |
| v0.8 | 2026-12-01 | 工具参数检查：新增 `src/tool/checker.py`（`ToolArgumentChecker` / `ToolArgumentError`）；`tool/__init__.py` 执行前委托 checker，Agent 循环不再重复 JSON 解析；同步 §5.1/§5.2/§9.1/§12.1；新增 `tests/test_checker.py`，测试 45 全绿 |
| v0.9 | 2026-12-01 | 工具执行器拆分：新增 `src/agent/executor/`，迁入 `checker.py`，新增 `executor.py`（`ToolExecutor` 执行/截断/错误包装）与 `recorder.py`（连续失败计数、重试上限提示）；`tool/__init__.py` 退化为纯注册表，`AgentLoop` 改用 `ToolExecutor`；同步 §0/§5.1/§5.2/§9.1/§12.1/§16；新增 `tests/test_recorder.py`，测试 48 全绿 |
| v0.10 | 2026-12-01 | 配置与 LLM 接口分层：配置模型/环境读取/PRELOAD 校验迁入 `src/config.py`；`src/agent/deps.py` 只保留 `ChatClient.chat()` 统一对话接口、`ChatResponse`/`ToolCall`/`TokenUsage` 与流式 chunk 聚合；`AgentLoop`、`main.py` 改用新入口；同步 §0/§5.1/§5.2/§7 FR-03/§12.1/§16；新增 `tests/test_config.py`、`tests/test_chat.py`，测试 56 全绿 |
| v0.11 | 2026-12-04 | 前置层工具统一：新增 `src/tool/base.py` 的 `BaseTool`，内置 6 工具、`load_skill`、MCP 工具统一注册/执行，`ToolRegistry` 改存 `BaseTool`；新增 `src/skill/manager.py`（SKILL.md、优先级、catalog、load_skill）与 `src/mcp/manager.py`（mcp.json、stdio、工具包装、close）；新增 `src/primitives` 装配层并接入 PRELOAD；更新 D-16 为直接异步 `AsyncExitStack`；同步 §0/§5/§9.1/§9.6/§9.7/§10/§12.1/§16；新增技能/MCP/装配测试，测试 69 全绿 |
| v0.12 | 2026-12-04 | 新增 §12.0 代码改动提交门槛：每次改动必须测试全绿、REQUIREMENTS 同步、只提交本次文件并推送 GitHub；同步 §0.1、§0 看板（M1.7）、§16 Git 约定；当前 69 tests 全绿 |
