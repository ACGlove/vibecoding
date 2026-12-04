# 01 产品定位、范围与决策

> 全局章节：§1–§4 ｜ 文档入口：[README](README.md)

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
