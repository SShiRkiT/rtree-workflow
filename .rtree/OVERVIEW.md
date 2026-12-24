# rtree-workflow 研发全景

rtree-workflow 为 Git 项目提供可跨会话恢复的 Agent 编排方式：主代理拆分阶段和可交付叶子，子代理独立执行；代码与工作流元数据在 `rtree-workflow` 研发历史中可追溯，`repo-publish` 只承载纯净发布树。完整的日常协作与持续同步规范见 [rtree-workflow Skill](<../skills/rtree-workflow/SKILL.md>)。

## 受众边界

[README.md](<../README.md>) 面向客户或首次评估者；本页面向研发与 Agent，说明分工、上下文路由、目录边界和验收方式。目标项目的产品说明和本体不因引入工作流而迁移，领域术语统一查 [CONTEXT.md](<CONTEXT.md>)。

## 文档与触发矩阵

| 文档 | 读取时机 | 事件驱动写入时机 |
| --- | --- | --- |
| [STATE.md](<STATE.md>) / [.state-files/](<.state-files/>) | 任务启动、恢复或切换前；执行阶段或叶子时读相关详档 | 节点开工、阻塞、验收完成、取消或回退时立即更新详档；特性分支并行期不改总索引，合回 `rtree-workflow` 后立即同步 `STATE.md`。取消节点用 `[-]` 标记并写明非空原因与归档引用，取消文档须先提交到研发主线。 |
| [DECISION.md](<DECISION.md>) / [.decisions-files/](<.decisions-files/>) | 方向或边界取舍前；需要追溯决策动机时 | 方向拍板、取代或回滚时立即新增或更新 ADR，并同步索引。 |
| [CONTEXT.md](<CONTEXT.md>) | 术语有歧义或实体边界不清时 | 新增、改名、废弃领域术语，或实体边界变化时立即更新。 |
| [OVERVIEW.md](<OVERVIEW.md>) | 首次接手或任务跨模块时 | 目录拓扑、核心模块职责、边界或主链路变化时立即更新。 |

事件写入不等会话结束或提交前集中补写。主代理为每份详档指定唯一写入者，并把 `.rtree/` 更新纳入叶子 DoD；里程碑和提交前优先运行只读 `rtree_sync_check`，或 `python -m rtree_workflow sync-check .` / `python -m rtree_workflow validate . --diff`。

## 目录与职责

- [AGENTS.md](<../AGENTS.md>) 和目标项目根入口只保留流程与指向；完整读写矩阵、主从责任和收尾核验由 Skill 统一承载。
- [ADR-0010](<.decisions-files/0010-context-lifecycle-and-continuity.md>) 界定续接与恢复。[M11 详档](<.state-files/M11-context-continuity/_stage.md>) 记录日常 Skill、模板副本与契约测试的验收依据。
- [templates/](<../templates/>) 提供入口、`.rtree/` 文档和 Git 双钩子模板；`.rtree/.misc/.skill/` 可随模板复制项目级 Skill，作为本地兜底。
- CodeGraph MCP 是 rtree 项目的标准代码图谱接入能力；配置示例、项目初始化和索引边界见 [日常 Skill](<../skills/rtree-workflow/SKILL.md>) 与 [ADR-0011](<.decisions-files/0011-codegraph-mcp-integration.md>)。
- [branch_archive.py](<../src/rtree_workflow/branch_archive.py>) 实现未合并废弃分支的只读预览和计划指纹、附注 Tag 对象构造与身份校验、工作树占用复查和单事务引用更新，并向 `inspect` 提供新版归档与 legacy 归档识别。
- 内部调研、内部维护说明、内部 Issue 等非公开资产必须且只能放在 [.scratch/](<.scratch/>)。经敏感信息检查的纯文本可跟踪入 `rtree-workflow`。正式状态、ADR、术语和项目规范仍走各自规范路径。
- 诊断、沙箱和缓存等运行态只放 `.rtree/.scratch/.tmp/`、隔离 worktree 或仓库外，收尾清理。根 `.scratch/`、`.state-files/`、`.decisions-files/` 等混淆目录和未登记运行态残留均报 error。

## Git 隔离与最小闭环

`rtree-workflow` 跟踪项目本体、根入口与 `.rtree/`；`repo-publish` 不含工作流元数据。短期分支只写自己的功能详档，合回后由主代理同步总索引并按确认流程归档为 `archive/<branch>`；未合入即放弃的分支先提交取消原因到研发主线，再由 `rtree_abandon_branch` 以 `archive/abandoned/<branch>/<完整tip_oid>` 附注 Tag 保留尖端后删除。纯净发布、热修、双钩子与服务端保护见 [rtree-init Skill](<../skills/rtree-init/SKILL.md>)。

1. **Bootstrap**：检查路径冲突，按模板建立入口、索引、详档和钩子。
2. **Resume**：按 Skill 的事件矩阵续接；无法定位原任务时，从目标状态索引恢复。
3. **Execute**：主代理拆树，按写入边界派工；调度关闭时直接执行并同步详档。
4. **Sync & Commit** 运行只读同步诊断，核对已更新文件、暂缓原因和责任节点，再提交研发历史。
5. **Publish** 每次调用 `rtree_publish(dry_run=true)` 核对完整树路径清单、违规、文件数与增删改，依据当次预演取得正式发布审批。允许路径内的正文仍需人工审阅。

存量项目可通过升级预览确认旧公开尖端的完整 OID，将批准的 `publish_policy.history_baseline` 提交到研发主线。该固定边界允许在保留旧公开历史的同时发布纯净修复提交。新候选树和基线后的公开历史仍受项目策略约束，完整公开历史仍受工作流元数据禁令约束。可信远端 CI 使用同一固定基线。[ADR-0008](<.decisions-files/0008-public-history-baseline.md>)
