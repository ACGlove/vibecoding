# 00 状态看板与快速上手

> 全局章节：§0 ｜ 文档入口：[README](README.md)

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
| D-08 | 需求文档 v0.4：多会话交接规范、模型定为 DeepSeek v4.1、安装确认方式落定 | 00-status §0.1、08-collaboration §16 |
| M1 | 骨架代码与单测：CLI/PRELOAD、配置校验、JSONL 日志、路径沙箱、6 个内置工具、Agent 循环、状态持久化 | `src/`、`tests/`（33 tests 通过） |
| M1.1 | 会话记忆 L1：`src/memory/session.py`（预算截断、tool_calls 安全边界、原子快照、resume 恢复）、接入 PRELOAD | `tests/test_session.py`（42 tests 通过） |
| M1.2 | 全异步重构：模型客户端 `AsyncOpenAI`、工具公共接口全部协程、文件 IO 走线程池、shell 用 asyncio 子进程、确认/路径沙箱/Agent 循环 async；测试改为只测对外接口（`asyncio.run` 驱动，不引 pytest-asyncio） | `src/confirm.py`、`src/tool/*`、`src/agent/agent_loop.py`、`tests/`（42 tests 通过） |
| M1.3 | 工具参数检查：新增 `src/tool/checker.py`（M1.4 已迁入 `src/agent/executor/checker.py`），执行前按 JSON Schema 校验参数（缺字段 / 类型 / 枚举 / 多余字段 / 非法 JSON），失败以文本回给模型；`tool/__init__.py` 保留注册表与执行入口（M1.4 起执行入口移至 executor），Agent 循环不再重复解析参数 | `src/tool/checker.py`、`src/tool/__init__.py`、`tests/test_checker.py`（45 tests 通过） |
| M1.4 | 工具执行器拆分：新增 `src/agent/executor/`，把 checker 迁入并新增 `executor.py`（执行/截断/错误包装）与 `recorder.py`（连续失败计数、达到重试上限的错误文案）；`tool/__init__.py` 退化为纯注册表，`AgentLoop` 改用 `ToolExecutor` | `src/agent/executor/*`、`src/tool/__init__.py`、`src/agent/agent_loop.py`、`tests/test_recorder.py`（48 tests 通过） |
| M1.5 | 配置与 LLM 接口分层：配置模型/环境读取/校验迁入 `src/config.py`；`src/agent/deps.py` 只保留 `ChatClient`（统一 `chat()`）、`ChatResponse`/`ToolCall`/`TokenUsage` 与流式 chunk 聚合；`AgentLoop` 不再接触 SDK 对象 | `src/config.py`、`src/agent/deps.py`、`src/agent/agent_loop.py`、`tests/test_config.py`、`tests/test_chat.py`（56 tests 通过） |
| M1.6 | 前置层工具统一：新增 `BaseTool`，内置工具、`load_skill`、MCP 工具统一注册与执行；新增 `src/skill/`、`src/mcp/` 管理器与 `primitives.load(settings)` 装配；PRELOAD 加载技能目录/MCP 并记录告警 | `src/tool/base.py`、`src/skill/*`、`src/mcp/*`、`src/primitives/*`、`src/main.py`、`tests/test_skills.py`、`tests/test_mcp.py`、`tests/test_primitives.py`（69 tests 通过） |
| M1.7 | 代码改动提交门槛：每次代码改动必须单测全绿、spec/ 同步、只提交本次文件并推送 GitHub | §12.0、§16 |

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

**`spec/` 是唯一契约**：决策、FR、配置、接口以本目录分册为准，不要依赖聊天记录。多个会话接力开发时，每个会话先读 `spec/README.md` 再读本节。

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
