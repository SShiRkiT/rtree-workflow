# rtree-workflow 研发全景

rtree-workflow 为 Git 项目提供可跨会话恢复的 Agent 编排方式：主代理拆分阶段和可交付叶子，子代理独立执行；代码与工作流元数据在 `rtree-workflow` 研发历史中可追溯，`repo-publish` 只承载纯净发布树。完整的日常协作与持续同步规范见 [rtree-workflow Skill](<../skills/rtree-workflow/SKILL.md>)。

## 受众边界

[README.md](<../README.md>) 面向客户或首次评估者；本页面向研发与 Agent，说明分工、上下文路由、目录边界和验收方式。目标项目的产品说明和本体不因引入工作流而迁移，领域术语统一查 [CONTEXT.md](<CONTEXT.md>)。

## 文档与触发矩阵

| 文档 | 读取时机 | 事件驱动写入时机 |
| --- | --- | --- |
| [STATE.md](<STATE.md>) / [.state-files/](<.state-files/>) | 任务启动、恢复或切换前；执行阶段或叶子时读相关详档 | 节点开工、阻塞、验收完成、取消或回退时立即更新详档；特性分支并行期不改总索引，合回 `rtree-workflow` 后立即同步 `STATE.md`。 |
| [DECISION.md](<DECISION.md>) / [.decisions-files/](<.decisions-files/>) | 方向或边界取舍前；需要追溯决策动机时 | 方向拍板、取代或回滚时立即新增或更新 ADR，并同步索引。 |
| [CONTEXT.md](<CONTEXT.md>) | 术语有歧义或实体边界不清时 | 新增、改名、废弃领域术语，或实体边界变化时立即更新。 |
| [OVERVIEW.md](<OVERVIEW.md>) | 首次接手或任务跨模块时 | 目录拓扑、核心模块职责、边界或主链路变化时立即更新。 |

事件写入不等会话结束或提交前集中补写。主代理在 `writeScope` 中为每份详档指定唯一写入子代理，并把 `.rtree/` 更新纳入叶子 DoD；里程碑和提交前优先运行只读 `rtree_sync_check`，或 `python -m rtree_workflow sync-check .` / `python -m rtree_workflow validate . --diff`。

## 目录与职责

- [AGENTS.md](<../AGENTS.md>) 和目标项目根入口只保留流程与指向；完整读写矩阵、主从责任和收尾核验由 Skill 统一承载。
- [templates/](<../templates/>) 提供入口、`.rtree/` 文档和 Git 双钩子模板；`.rtree/.misc/.skill/` 可随模板复制项目级 Skill，作为本地兜底。
- `.rtree/.scratch/` 允许跟踪纯文本调研和分析草稿，临时输出由 `.scratch/.gitignore` 忽略，提交前检查敏感信息。

## Git 隔离与最小闭环

`rtree-workflow` 跟踪项目本体、根入口与 `.rtree/`；`repo-publish` 不含工作流元数据。短期分支只写自己的功能详档，合回后由主代理同步总索引并按确认流程归档；纯净发布、热修、双钩子与服务端保护见 [rtree-init Skill](<../skills/rtree-init/SKILL.md>)。

1. **Bootstrap**：检查路径冲突，按模板建立入口、索引、详档和钩子。
2. **Resume**：按 Skill 的读时机恢复焦点、依赖、边界和验收方式。
3. **Execute**：主代理拆树并行派工，子代理独占文件边界，按事件即时留痕。
4. **Sync & Commit**：主代理运行只读同步诊断，核对已更新文件、暂缓原因和责任节点，再提交研发历史。
