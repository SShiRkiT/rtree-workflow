# {{PROJECT_NAME}} · AI Agent 入口

这是目标项目根目录唯一的 AI 协作入口。客户使用说明见 [README.md](README.md)。

## 一、渐进式上下文路由表（Context Routing）

新会话先读当前进度；其余按任务需要逐层打开，不要一次性加载全部文档或递归扫描目录。

| 何时读取或写入 | 入口 |
| --- | --- |
| 新会话必读：当前进度、阶段与阻塞 | [STATE.md](.rtree/STATE.md) |
| 需要了解深度架构与开发全景 | [OVERVIEW.md](.rtree/OVERVIEW.md) |
| 需要确认领域专有名词及概念边界 | [CONTEXT.md](.rtree/CONTEXT.md) |
| 需要查阅产品或技术方向决策 | [DECISION.md](.rtree/DECISION.md) |
| 需要查看当前阶段任务树与功能详档 | [.state-files/](.rtree/.state-files/) |
| 需要追溯历史选型：为何选 A 而非 B | [.decisions-files/](.rtree/.decisions-files/) |
| 需要输出临时调查、报错分析或日志草稿 | [.scratch/](.rtree/.scratch/)；不提交至任何分支（含 `rtree-workflow`），按需清理 |
| 项目专属流程触发时按需读取 | [`.rtree/.misc/`](.rtree/.misc/)（可选）：承接既有项目的专属规范和 Skill，如 `.rtree/.misc/.skill/` |

## 二、Git `rtree-workflow` 分支隔离

- 仅在独立的 `rtree-workflow` 分支跟踪 `AGENTS.md` 与 `.rtree/` 内的工作流元数据，禁止混入产品分支或发布到客户远端。
- 启用 `pre-merge-commit` 和 `pre-push` 硬拦截。前者拒绝包含工作流元数据改动的自动合并提交，并拦截 `rtree-workflow` 向 `main`、`master` 或 `release*` 的自动合并提交；后者拒绝推送 `rtree-workflow`，并检查待推送提交是否包含工作流元数据。
- 本地钩子不是权限边界：快进合并及冲突后手动提交不会经过 `pre-merge-commit`。客户远端须另启分支保护和服务端路径校验。

## 三、常用工程命令速查

| 用途 | 命令 |
| --- | --- |
| 构建 | `{{BUILD_CMD}}` |
| 测试 | `{{TEST_CMD}}` |
| 代码检查 | `{{LINT_CMD}}` |

## 四、会话收尾同步门禁（Definition of Done）

每完成或取消一个功能节点，都必须在阶段 Commit 前同步更新 [STATE.md](.rtree/STATE.md) 与对应的 `.rtree/.state-files/<stage>/<feature>.md`，确保状态一致。完成时记录验收结果；取消时记录原因、是否回退及回退基线，涉及方向变更时一并关联 ADR。
