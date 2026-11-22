# M04 / 02：校验与同步诊断

**状态：** `[x]` 已完成。\
**任务标识：** `02-validate-and-sync-check`。\
**决策依据：** [ADR-0006](<../../.decisions-files/0006-continuous-sync-gates-and-diff-check.md>)；完成标准以 [M04 阶段验收](<_stage.md>) 为准。

## 任务与边界

- **状态/ADR 双向核对：** 增强 `rtree_validate`，核对 `STATE.md` ↔ 阶段/功能详档的状态、链接与节点覆盖，以及 `DECISION.md` ↔ ADR 文件的编号、状态、链接与回退基线；缺项、断链、反向孤儿或状态不一致必须结构化报告。
- **差异提醒：** 为 `validate --diff` 增加轻量提醒模式，面向工作区与已登记文档的同步差异给出可读 warning；提醒不替代正式校验，也不修改任何文件。
- **只读诊断工具：** 交付 `rtree_sync_check` 的 Engine、CLI 与 MCP 三层入口，汇总文档索引、状态、ADR、模板指纹和工作区差异，保证只读且结果契约一致。
- **协议描述符门禁：** 调整 MCP `initialize.instructions` 与全部 MCP 工具描述符，逐项验证严格少于 150 tokens；超限在测试或校验阶段明确失败。

## 接口契约

| 入口 | 契约 |
| --- | --- |
| `rtree_validate` | 默认执行结构化状态、ADR、链接、分支拓扑、模板/钩子与发布隔离校验；报告 errors/warnings，保持 JSON 输出可机器解析。 |
| `validate --diff` | 在正式校验结果之外提示未登记或未同步的工作区差异；只读、轻量、不改变既有门禁语义。 |
| `rtree_sync_check` Engine | 接收项目路径与可选基线，返回统一的同步检查结果；不得写入工作区、索引、状态索引或决策文件。 |
| `rtree_sync_check` CLI | 以与 Engine 一致的 JSON/人类可读结果暴露只读诊断；失败使用稳定退出码，不吞掉结构化错误。 |
| `rtree_sync_check` MCP | 通过只读工具暴露诊断结果；描述符短、参数明确，不执行提交、分支切换或文件修复。 |
| MCP 描述符 | `initialize.instructions` 及每个工具的 description 均严格 `<150 tokens`，并通过自动化长度门禁。 |

## 交付与核验

| 交付 | 状态 | 验收结果与证据 |
| --- | --- | --- |
| `rtree_validate` 双向核对 | `[x]` 已完成 | 已加入 STATE/详档及 DECISION/ADR 双向核对；当前特性分支允许总索引暂缓。 |
| `validate --diff` | `[x]` 已完成 | 只读调用同步诊断并写入 `warnings` 与 `info.sync_check`。 |
| `rtree_sync_check` Engine/CLI/MCP | `[x]` 已完成 | Git 暂存/工作区/未跟踪变更诊断，CLI `sync-check` 与 MCP 工具已接入。 |
| MCP 长度门禁 | `[x]` 已完成 | 9 个工具描述符逐项实测均 `<150` token；详见下表。 |

### MCP 描述符实测

| 工具 | UTF-8 字节 | 保守 token | `len(utf8)/3` |
| --- | ---: | ---: | ---: |
| `rtree_inspect` | 198 | 78 | 66 |
| `rtree_plan` | 249 | 104 | 83 |
| `rtree_apply` | 346 | 144 | 115 |
| `rtree_validate` | 229 | 94 | 76 |
| `rtree_upgrade` | 271 | 107 | 90 |
| `rtree_snapshot` | 224 | 91 | 74 |
| `rtree_publish` | 330 | 139 | 110 |
| `rtree_archive_branch` | 345 | 139 | 115 |
| `rtree_sync_check` | 195 | 76 | 65 |

## 风险与边界

- 差异提醒不得将正常的并行分支未合并状态误判为总索引错误；总索引仍由主代理在合回研发主线后统一更新。
- 诊断工具只报告事实，不自动修复或写入；修复必须回到对应模板、详档、ADR 或代码变更流程。
- 描述符长度以实际 MCP 协议发送文本为准，不能只按源码注释或本地展示文本估算。
