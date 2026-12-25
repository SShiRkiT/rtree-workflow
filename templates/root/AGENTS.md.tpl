# {{PROJECT_NAME}} · AI Agent 入口

这是目标项目根目录唯一的 AI 协作入口。客户使用说明见 [README.md](README.md)。

主代理推进任务前必须主动调用 `skill` 工具加载 `rtree-workflow`，遵循持续同步和收尾核验门禁；工具无法加载时读取本地 `.rtree/.misc/.skill/rtree-workflow/SKILL.md`。

## 一、渐进式上下文路由表（Context Routing）

任务启动、恢复或切换前先读当前进度，其余按任务需要逐层打开。

[daily-skill]: .rtree/.misc/.skill/rtree-workflow/SKILL.md

| 何时读取 | 入口 |
| --- | --- |
| 任务启动、恢复或切换前先读，确认当前进度、阶段与阻塞 | [STATE.md](.rtree/STATE.md) |
| 同任务续接或跨会话交接 | 按 [日常 Skill][daily-skill] 判断最小补读范围；无法定位任务时从目标 [STATE.md](.rtree/STATE.md) 恢复。 |
| 首次接手或任务跨模块 | [OVERVIEW.md](.rtree/OVERVIEW.md) |
| 术语或实体边界有歧义 | [CONTEXT.md](.rtree/CONTEXT.md) |
| 方向或边界取舍前 | [DECISION.md](.rtree/DECISION.md) 与相关 ADR |
| 阶段任务树与功能详档 | [.state-files/](.rtree/.state-files/) |
| 选型和决策动机 | [.decisions-files/](.rtree/.decisions-files/) |
| 内部调研、内部维护说明、内部 Issue 等非公开资产 | 只放 [.scratch/](.rtree/.scratch/)，正式状态和 ADR 仍走各自规范路径。 |
| 项目专属流程触发时按需读取 | [`.rtree/.misc/`](.rtree/.misc/)（含本地 Skill，可扩展） |

## 二、Git 分支与纯净发布

- `rtree-workflow` 为全量研发主线，跟踪项目本体、根 `AGENTS.md` 与 `.rtree/`；新建项目不建本地 `main`，接管项目保留原 `main`。`repo-publish` 为纯净对外发布分支，映射远端 `main`。
- `feat/*`、`fix/*`、`refactor/*` 从 `rtree-workflow` 切出，只维护各自的 `.rtree/.state-files/<stage>/<feat>.md`，不改总索引 `STATE.md`；验收合回后由 `rtree_archive_branch` 打 `archive/<branch>` 并归档。未合入即放弃的分支用 `rtree_abandon_branch` 保留为 `refs/tags/archive/abandoned/<branch>/<完整tip_oid>` 附注 Tag 后再删除，两种归档互不替代。
- 严禁将 `rtree-workflow` 直接合并到 `repo-publish` 或对外 `main`。用 `rtree_publish` 过滤发布，成对打 `vX.Y.Z` 与 `release-base/vX.Y.Z`；`hotfix/*` 从对应发布基线切出，流程见 `rtree-init` Skill。
- 禁止对外执行 `git push --tags`，只显式推送 `repo-publish:main` 和对应版本 Tag。`archive/*` 与 `release-base/*` 不得改名发往客户，历史基线不豁免归档拦截；只有精确命中私有备份白名单且满足既有备份目标约束才可传输。启用 `pre-merge-commit` 与 `pre-push`；本地钩子非权限边界，客户远端须启用分支保护和 Tag 保护。
- 每次发布前用 `rtree_publish(dry_run=true)` 核对完整树路径清单、违规、文件数与增删改，取得审批后才正式发布。
- 诊断、沙箱、缓存只放 `.rtree/.scratch/.tmp/`、隔离 worktree 或仓库外，结束时清理。根 `.scratch/`、`.state-files/`、`.decisions-files/` 等混淆目录和未登记运行态残留均为 error。

## 三、常用工程命令速查

| 用途 | 命令 |
| --- | --- |
| 构建 | `{{BUILD_CMD}}` |
| 测试 | `{{TEST_CMD}}` |
| 代码检查 | `{{LINT_CMD}}` |

## 四、持续同步与提交门禁（Definition of Done）

详则见 `rtree-workflow` Skill；提交前运行 `rtree_sync_check` 或 `rtree_validate` 核对 `.rtree/` 同步情况。功能取消时按 Skill 写 `[-]` 状态与取消详档字段，先提交取消记录再执行分支归档。

<!-- codegraph-begin -->
## CodeGraph

In repositories indexed by CodeGraph (a `.codegraph/` directory exists at the repo root), reach for it BEFORE grep/find or reading files when you need to understand or locate code:

- **MCP tool** (when available): `codegraph_explore` answers most code questions in one call — the relevant symbols' verbatim source plus the call paths between them, including dynamic-dispatch hops grep can't follow. Name a file or symbol in the query to read its current line-numbered source. If it's listed but deferred, load it by name via tool search.
- **Shell** (always works): `codegraph explore "<symbol names or question>"` prints the same output.

If there is no `.codegraph/` directory, do `codegraph init`.
<!-- codegraph-end -->
