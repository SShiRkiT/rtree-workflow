# M03：v2 分支与纯净发布架构

**状态：** `[x]` 已完成并正式发布 `v2.0.0`（批次 1/2 核心代码、批次 3A 全量单测、批次 3B 母库文档及批次 3C 母库终验与本机 Skill 同步均已完成）。\
**前置依赖：** [M02 跨项目自动化初始化与升级](<../M02-initializer-cli/_stage.md>)已交付；[ADR-0005](<../../.decisions-files/0005-v2-branch-and-publish-model.md>)已采纳并落地。\
**回退基线：** 母库 `full-main` 的 `2cd6f6bd`（完整提交 `2cd6f6bd63d4657c97f5ae237c7bf59047cb7248`）。

## 阶段目标与边界

落实 ADR-0005，以 `rtree-workflow` 承载项目本体和工作流元数据，以 `repo-publish` 承载可对外发布的纯净项目树及其纯净历史。新建项目与接管项目分别建立对应拓扑，接管时保留原 `main` 与上游共同祖先。发布、归档、双钩子、模板和工具入口共同支持研发、发布及热修的可追溯闭环。

## 叶子任务索引

| 状态 | 节点 | 交付范围 | 依赖 |
| --- | --- | --- | --- |
| `[x]` 已完成 | [01 Git 原语与双钩子](<01-git-primitives-and-hooks.md>) | 1A 初始化、纯净发布和分支归档；1B 合并与推送钩子（代码与单测已验收）。 | ADR-0005 |
| `[x]` 已完成 | [02 模板、引擎与协议](<02-templates-engine-and-protocol.md>) | 1C 模板及打包；2A 引擎整合与版本隔离校验；2B MCP、CLI、导出与仓内 Skill（代码与单测已验收）。 | ADR-0005；2A、2B 对接 1A–1C 契约 |

## 整体验收门禁

1. `[x]` **自动化回归：** 全量单元测试 73/73 通过，覆盖新建、接管、发布、归档、钩子、版本隔离及 CLI/MCP 入口。
2. `[x]` **纯净发布：** 单测验证 `repo-publish` 发布树及其祖先提交树均不含根 `AGENTS.md` 和 `.rtree/`；发布提交不以研发提交为父提交，来源完整哈希可追溯，接管保留与原 `main` 的共同祖先。
3. `[x]` **校验门禁与母库自验：** 核心校验覆盖适用 v1/v2 场景；批次 3C 已通过 `upgrade` 刷新双钩子、`.rtree/.scratch/.gitignore` 与 `.rtree/.manifest.json`（`git_model: v2`、`template_version: 2.0.0`），母库 `validate . --json` 达到 0 error、0 warning。
4. `[x]` **交付一致性：** 母库文档、ADR 状态、仓内 Skill 与本机 `~/.dsh/skills/rtree-init/SKILL.md` 已同步对齐 v2（SHA-256 一致），正式版本 Tag 已生成。
5. `[x]` **回退与保护：** 保留回退基线 `2cd6f6bd`，明确禁止对客户历史做破坏性重写。
