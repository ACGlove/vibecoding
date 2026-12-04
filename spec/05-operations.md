# 05 配置、错误处理与测试

> 全局章节：§10–§12 ｜ 文档入口：[README](README.md)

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
2. **文档同步**：更新 [00-status.md](00-status.md) 看板与 [07-changelog.md](07-changelog.md) 变更记录；功能、接口、配置、行为变化同步对应分册（§5/§6/§7/§9/§10/§12）。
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
