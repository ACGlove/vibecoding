# 技能格式

每个技能一个目录：

```text
skills/
└── <skill-name>/
    └── SKILL.md
```

`SKILL.md` 以 frontmatter 开头，字段只用 `name` 和 `description`：

```markdown
---
name: git-commit
description: 按仓库约定生成提交信息
---

这里写完整使用说明。
```

规则：

- `name` 是 `load_skill` 的查找键，建议与目录名一致；
- `description` 是一句话摘要，会进入常驻 prompt 的技能目录；
- 正文只在调用 `load_skill` 时读取，不占用常驻上下文；
- 同名技能按“目标仓库 > 用户目录 > 内置目录”覆盖；
- 扫描目录：`skills/`、`~/.agent-vibecoding/skills/`、`<repo>/.agent/skills/`；
- 目录不存在或没有技能时不产生任何工具和 prompt 开销。

解析器是轻量的 `key: value`，不引入 PyYAML；frontmatter 只支持单行值。
