# 06 里程碑与待确认事项

> 全局章节：§13–§14 ｜ 文档入口：[README](README.md)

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
