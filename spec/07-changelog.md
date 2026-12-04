# 07 变更记录

> 全局章节：§15 ｜ 文档入口：[README](README.md)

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
| v0.13 | 2026-12-04 | 需求文档拆分为 `spec/` 分册：新增 README 导航与分类标准，按主题拆为 00–08；章节号保持 §0–§16 不变；同步代码注释引用与提交门槛文档路径 |
