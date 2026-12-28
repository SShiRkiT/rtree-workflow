# ADR-0006：持续同步门禁、校验增强与差异诊断

**状态：** Superseded by [ADR-0013](<0013-v3-architecture-and-oss-rebuild.md>)。\
**回退基线：** `release-base/v2.0.0`。\
**关联阶段：** [M04 持续同步门禁、校验增强与同步诊断](<../.state-files/M04-sync-gates-and-check/_stage.md>)。\

## 背景与问题

现有流程主要依赖 Persona 或外部 preset 的弱提示来提醒主从代理同步状态与详档；在代理切换、并行分支或工具受限时，容易遗漏功能详档、状态索引和 ADR 的即时写入。将完整同步门禁直接堆入 `AGENTS.md` 或其模板会使入口膨胀，且把规范正确性绑定到外部 preset；主代理工具受限时，当前 `rtree_validate` 也缺少状态/决策文档的双向交叉核对和不改文件的只读同步诊断入口。MCP 描述符过长还会增加协议上下文负担并削弱工具发现的一致性。

## 核心决策

1. **独立 Skill 承载完整同步规范。** 新增正式的 [rtree-workflow Skill](<../../skills/rtree-workflow/SKILL.md>)，并随模板复制到目标项目的 `.rtree/.misc/.skill/rtree-workflow/SKILL.md`（`../../templates/.rtree/.misc/.skill/rtree-workflow/SKILL.md`），完整沉淀读时机、事件驱动写时机、四类文档即时写入触发矩阵、主从分工与收尾核验门禁；规范不依赖外部 Persona 或 preset 才能生效。
2. **入口文档保持精简指向。** 根 `AGENTS.md` 与 `templates/root/AGENTS.md.tpl` 只保留流程/指向定位，清理仅面向“新会话”的措辞，并增加极简强制指向，要求应用 rtree-workflow 的主代理主动使用 `skill` 工具读取独立 `rtree-workflow` Skill；不在入口复制完整同步细则。
3. **增强 `rtree_validate`。** 对 `STATE.md` 与阶段/功能详档、`DECISION.md` 与 ADR 文件执行双向结构化交叉核对，识别状态漂移、孤儿节点、断链、缺失索引和反向未登记项；`validate --diff` 只提供轻量差异提醒，不自动修复。
4. **新增只读 `rtree_sync_check`。** 在 Engine、CLI、MCP 三层提供一致的同步诊断结果，汇总文档索引、状态、ADR、模板指纹和工作区差异；工具不得提交、切分支或修改任何文件。
5. **收紧 MCP 描述符。** `initialize.instructions` 及全部 MCP 工具描述符严格 `<150 tokens`，以自动化门禁逐项测量实际发送文本，超限即失败。

## 影响范围

| 范围 | 影响 |
| --- | --- |
| 入口与模板 | 根入口和模板保持精简，仅提供流程路由并强制指向独立 Skill；不再承载完整同步矩阵和门禁细则。 |
| 独立同步规范 | [母库 rtree-workflow Skill](<../../skills/rtree-workflow/SKILL.md>)；目标项目本地兜底 Skill（`../../templates/.rtree/.misc/.skill/rtree-workflow/SKILL.md`） 作为读写时机、四类文档矩阵、主从责任与收尾核验的详细权威载体。 |
| 概览与生成 | `OVERVIEW.md`、模板概览、Markdown 生成器和 `rtree-init` Skill 只需说明边界并指向独立规范，避免多处复制产生漂移。 |
| 校验引擎 | `rtree_validate` 增加状态/ADR 双向核对；`validate --diff` 增加只读提醒，不改变正式错误门禁。 |
| 工具协议 | 新增 `rtree_sync_check` Engine、CLI、MCP 入口；所有 MCP 描述符受 `<150 tokens` 限制。 |
| 并行协作 | 子代理继续独占功能详档，不修改 `.rtree/STATE.md`；主代理在合回 `rtree-workflow` 后统一同步总索引。 |
| 兼容与回退 | 保留 v2 双常驻分支、纯净发布和本地钩子边界；必要时可回退至 `release-base/v2.0.0`。 |

## 备选方案与取舍

| 方向 | 核心思路 | 代价 / 风险 | 结论 |
| --- | --- | --- | --- |
| A：继续依赖 Persona 弱提示 | 仅在会话提示中提醒同步 | 工具受限或代理切换时容易漏写，无法形成机器可检验门禁 | 放弃 |
| B：把完整规则写入 AGENTS.md | 在根入口和模板直接堆入读写时机、矩阵与门禁 | 入口膨胀、模板维护成本高，且容易与外部 preset 责任重叠 | 放弃 |
| C：独立 Skill 加精简入口指向 | Skill 承载完整规范，AGENTS.md/模板只负责流程路由和强制读取 | 需要同步入口、概览和初始化 Skill 的指向 | 采用 |
| D：只增强 `rtree_validate` | 将交叉核对并入现有校验，不新增规范载体或诊断入口 | 不能解决详细规范归属和受限工具下的轻量诊断问题 | 放弃 |

## 后果与回退

正面后果是同步规范拥有独立、可主动读取的权威载体，入口文档保持可扫描且不依赖会话提示；状态/决策漂移可在校验阶段被发现，主代理在受限工具环境仍有统一的只读诊断路径。代价是需要持续维护母库 Skill、目标项目本地兜底、入口、概览、生成器与初始化 Skill 的契约一致；描述符长度门禁也会增加协议回归维护成本。

若独立 Skill 路径确认后无法稳定分发、交叉核对产生误报、诊断工具产生写入副作用或 MCP 描述符无法稳定控制在 `<150 tokens`，停止扩大使用，以 `release-base/v2.0.0` 为回退基线复验 M03；保留当前分支与失败证据，不重写共享历史，不修改 `.rtree/STATE.md`。

返回 [决策索引](<../DECISION.md>)。
