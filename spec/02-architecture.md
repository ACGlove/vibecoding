# 02 总体架构与运行流程

> 全局章节：§5–§6 ｜ 文档入口：[README](README.md)

## 5. 总体架构

### 5.1 目录结构

```
agent-vibecoding/
├── AGENT.md                  # 项目规范（也是 agent 读目标仓库时的同类输入）
├── spec/                     # 需求文档入口（README.md + 分册）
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
