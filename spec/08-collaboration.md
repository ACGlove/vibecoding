# 08 多会话协作规范

> 全局章节：§16 ｜ 文档入口：[README](README.md)

## 16. 多会话协作规范

本项目由多个会话接力开发，**`spec/` 是唯一契约**，聊天记录不参与交接。

- **开工**：读 `spec/README.md` → §0.1 → 跑 `.venv/bin/python -m pytest -q` → `git status` → 从 §0 看板挑优先级最高的未完成 FR。
- **收尾**：更新 [00-status.md](00-status.md) 看板与 [07-changelog.md](07-changelog.md) 变更记录；接口/行为变化同步 §5/§6/§9/§10；踩过的坑写进对应 FR 的验收列或 §15。
- **模块归属**：`src/agent/*` 循环、阶段、LLM 接口与工具执行器、`src/tool/*` 工具实现与 `BaseTool`、`src/skill/*` 技能、`src/mcp/*` MCP、`src/primitives/*` 前置层装配、`src/webui/*` GUI、`src/config.py`/`src/log.py`/`src/confirm.py`/`src/memory/state.py` 基础设施；跨模块改动先在 §4 记决策。
- **Git**：agent 只提交本次运行改动的文件，禁止 `git add -A`；禁止 amend/rebase 既有历史；仓库初始化与 remote 由用户完成，之后每次代码改动必须按 §12.0 提交并推送；发布仍走 REST。
- **红线**：不自动安装依赖；不操作仓库外文件（先 `confirm()`）；不伪造测试通过；不绕过 HUMAN_REVIEW 审核门；不把密钥写入日志或文档。
- **代码风格**：面向对象组织（一个模块一个入口类/数据类，状态放实例）；每个文件头部必须写两节——「功能简介」与「对外接口」（列出公开类/函数/方法签名）；关键分支、坑位写中文注释，注释解释「为什么」而不复述代码。
- **异步约定**：公开 API 默认协程；阻塞 IO 必须 `await asyncio.to_thread(...)` 或 asyncio 子进程；不要新增同步工具入口把事件循环卡住；测试用 `asyncio.run` 驱动对外接口。
- **交接最小信息**：当前阶段、未完成 FR 编号、已知坑（写进 §15 或 FR 验收列），下个会话无需追问即可继续。
