# M03 / 02：模板、引擎与协议

**状态：** `[x]` 已完成（代码与单测已验收通过）。\
**任务标识：** `02-templates-engine-and-protocol`。\
**决策依据：** [ADR-0005](<../../.decisions-files/0005-v2-branch-and-publish-model.md>)；完成标准以 [M03 阶段验收](<_stage.md>) 为准。

## 任务与边界

- **1C 模板与打包：** 更新 [模板目录](<../../../templates/>)、[pyproject.toml](<../../../pyproject.toml>) 及 [AGENTS.md 模板](<../../../templates/root/AGENTS.md.tpl>)，交付 [.scratch/.gitignore](<../../../templates/.rtree/.scratch/.gitignore>) 和 v2 使用规则。
- **2A 引擎整合：** 在 [engine.py](<../../../src/rtree_workflow/engine.py>)接入 v2 初始化、发布、归档与校验，保持 v1、v2 模型隔离并识别各自适用的规则。
- **2B 协议与入口：** 更新 [MCP Server](<../../../src/rtree_workflow/mcp_server.py>)、[CLI](<../../../src/rtree_workflow/cli.py>)、公共导出及 [rtree-init Skill](<../../../skills/rtree-init/SKILL.md>)，使调用方可使用一致的 v2 契约。

## 交付与核验

| 交付 | 状态 | 验收结果与证据 |
| --- | --- | --- |
| 1C 草稿模板 | `[x]` 已完成 | 已交付 [草稿忽略规则](<../../../templates/.rtree/.scratch/.gitignore>)；[v2 模板单测](<../../../tests/test_templates_v2.py>) 验证允许跟踪 `.rtree/.scratch/` 纯文本草稿并忽略 `.tmp/`、`*.log`、`*.dump`、`*.zip`、`*.env`。 |
| 1C 打包与入口模板 | `[x]` 已完成 | [pyproject.toml](<../../../pyproject.toml>) 已纳入 `.scratch/.gitignore` 与 v2 模板打包；[AGENTS.md 模板](<../../../templates/root/AGENTS.md.tpl>) 已更新至 v2 规则并通过安装态校验。 |
| 2A 引擎与版本隔离 | `[x]` 已完成 | [v2 引擎单测](<../../../tests/test_engine_v2.py>) 与 [原有引擎单测](<../../../tests/test_engine.py>) 验证 v2 初始化、接管、发布、归档及 v1/v2 模型规则隔离（无交叉误判）。 |
| 2A `rtree_validate` | `[x]` 已完成 | 已覆写校验分支拓扑、发布树与祖先纯净度、Tag、双钩子与模板漂移，有效场景全绿、异常场景准确报错。 |
| 2B MCP、CLI 与公共导出 | `[x]` 已完成 | CLI 新增 `publish` / `archive-branch`，MCP 新增 `rtree_publish` / `rtree_archive_branch`；[v2 协议单测](<../../../tests/test_cli_mcp_v2.py>) 与 [协议基线单测](<../../../tests/test_protocol.py>) 验证参数、退出码与 stdio 纯净性。 |
| 2B Skill 同步 | `[x]` 已完成 | 仓内 [rtree-init Skill](<../../../skills/rtree-init/SKILL.md>) 已同步 v2 八工具、双常驻分支、归档与纯净发布流程（本机 Skill 安装路径同步归口批次 3C 终验）。 |
