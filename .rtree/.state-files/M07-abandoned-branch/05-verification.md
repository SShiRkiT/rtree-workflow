# 05-verification · M07 合回终验

**状态** `[x]` 工程终验通过。\
**依据** [M07 阶段](<_stage.md>) 与 [ADR-0009](<../../.decisions-files/0009-abandoned-branch-archive.md>)。\
**回退基线** `b04b02b573f9a17bee3e09b9df96b36363b81119`（已验收的 M06）。

## 已合回的交付

| 节点 | 合回提交 | 叶子验收 |
| --- | --- | --- |
| [01-core](<01-core.md>) | `8486a1b4` | 36 项定向测试通过 |
| [02-interface](<02-interface.md>) | `f41a5bea` | 34 项定向测试通过，独立工作树中 3 项待核心合回 |
| [03-gates](<03-gates.md>) | `cba98a6a` | 58 项定向测试通过 |
| [04-docs](<04-docs.md>) | `9761dc0c` | 通过文档链接、三份 Skill 一致性和行数检查 |

## 合回终验

- 开始时母库同步诊断通过。`validate --diff` 仅报告 `模板 SHA256 已过期：.rtree/.manifest.json`。母库存在 [.scratch/.gitignore](<../../.scratch/.gitignore>)。
- 通过 `rtree_upgrade` 先预演再应用，均使用 `upgrade_root_agents=false`。预演只列出 [清单](<../../.manifest.json>)，正式应用也只更改该文件。与合回提交比较，四项模板指纹得到刷新，其余清单字段完全相同。
- 唯一完整回归使用 Python 3.14.0。结果为 286 passed、1 failed、1 skipped、4960 warnings，耗时 561.16 秒，退出码 1。警告来自 pytest-asyncio 的弃用调用。唯一跳过的原因为 `当前平台无法创建目录符号链接`。[跳过位置](<../../../tests/test_m05_policy.py#L234>)
- 唯一失败为 `test_agents_render_contains_v2_branch_and_push_rules`，报 `AssertionError: '分支保护' not found`。将 AGENTS 模板措辞改为「客户远端须启用分支保护和 Tag 保护。」后，复跑完整模板测试文件，结果为 9 passed、1 warning，耗时 0.71 秒，退出码 0。全量和补验合计为 287 个不同的非跳过用例提供了通过证据。[测试断言](<../../../tests/test_templates_v2.py#L115>) · [AGENTS 模板](<../../../templates/root/AGENTS.md.tpl#L27>)
- 修订后再次标准预演及应用升级，`upgrade_root_agents=false`，仅刷新清单的 `templates_sha256["AGENTS.md"]`。发布策略、工作区卫生、历史基线和其他清单字段均一致。[清单](<../../.manifest.json>)
- 全量 JUnit 确认合回前跳过的 3 项均已运行并通过，覆盖延迟导入适配、临时 Git 仓中的预览与确认令牌归档、MCP 应用与 CLI 升级本地排除规则。[接口测试](<../../../tests/test_branch_archive_interfaces.py#L213>) · [归档测试](<../../../tests/test_branch_archive_interfaces.py#L477>) · [升级集成测试](<../../../tests/test_cli_mcp_v2.py#L256>)
- 在仓外隔离 Git 仓运行真实 CLI。预览前后 refs 完全一致，执行通过 `--confirmed --confirm-token`，六项计划字段逐一相符。附注 Tag 的对象 OID 与回执一致，解引用后是废弃分支尖端，分支引用已移除。`inspect` 返回一条匹配归档，`sync-check` 和 `validate --diff` 均通过。
- 源码 CLI 与真实 MCP stdio `sync-check`、`validate --diff` 的结构化回执一致，各为 0 错误、0 警告、0 违规、0 同步提醒。`git diff --check` 通过，Git 仅提示相关文件后续会将 CRLF 归一为 LF。
- [仓库 Skill](<../../../skills/rtree-workflow/SKILL.md>)、[模板 Skill](<../../../templates/.rtree/.misc/.skill/rtree-workflow/SKILL.md>)、[已安装 Skill](<../../.misc/.skill/rtree-workflow/SKILL.md>) 字节相同，各 5197 字节，SHA256 为 `0778309040e16217b3b4b4d20b84f71d03f47f1eb3f5e6175b3b1a3b77c00f86`。

## 真实 MCP stdio 描述符预算

`initialize` 协商 `2024-11-05`，说明的两种估算均为 16。`tools/list` 通过紧凑 UTF-8 JSON 序列化后计数，10 个描述符的双预算均严格小于 150。新增 `rtree_abandon_branch` 在两种估算中均为最大项。[预算测试](<../../../tests/test_protocol.py#L99>)

| 工具 | 正则估算 | UTF-8 字节数整除 3 |
| --- | ---: | ---: |
| `rtree_abandon_branch` | 149 | 118 |
| `rtree_apply` | 144 | 115 |
| `rtree_archive_branch` | 139 | 115 |
| `rtree_inspect` | 78 | 66 |
| `rtree_plan` | 104 | 83 |
| `rtree_publish` | 147 | 116 |
| `rtree_snapshot` | 91 | 74 |
| `rtree_sync_check` | 76 | 65 |
| `rtree_upgrade` | 107 | 90 |
| `rtree_validate` | 94 | 76 |