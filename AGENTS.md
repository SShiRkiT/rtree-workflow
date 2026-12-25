# 仓库协作入口

这里是 rtree-workflow 规范母库。主代理推进任务前必须主动调用 `skill` 工具加载 `rtree-workflow`，遵循持续同步和收尾核验门禁；工具无法加载时读取[本地 Skill](<skills/rtree-workflow/SKILL.md>)。

## 一、渐进式上下文路由

| 何时需要 | 入口 |
| --- | --- |
| 任务启动、恢复或切换前先读 | [STATE.md](<.rtree/STATE.md>) |
| 同任务续接或跨会话交接 | 按 [日常 Skill](<skills/rtree-workflow/SKILL.md>) 判断最小补读范围；无法定位任务时从目标 [STATE.md](<.rtree/STATE.md>) 恢复。 |
| 首次接手或跨模块 | [OVERVIEW.md](<.rtree/OVERVIEW.md>) |
| 术语或实体边界有歧义 | [CONTEXT.md](<.rtree/CONTEXT.md>) |
| 方向或边界取舍前 | [DECISION.md](<.rtree/DECISION.md>) 与 [ADR](<.rtree/.decisions-files/>) |
| 阶段与叶子任务的范围、证据 | [.state-files/](<.rtree/.state-files/>) |
| 内部调研、内部维护说明、内部 Issue 等非公开资产 | 只放 [.scratch/](<.rtree/.scratch/>)，正式状态和 ADR 仍走各自规范路径。 |
| 项目专属规范 | [`.rtree/.misc/`](<.rtree/.misc/>)（按需） |

## 二、Git 分支与纯净发布

- `rtree-workflow` 是全量研发与私有备份主线；`repo-publish` 不含根 `AGENTS.md` 和 `.rtree/`，映射对外 `main`。
- `feat/*`、`fix/*`、`refactor/*` 从 `rtree-workflow` 切出；合回并验收后由 `rtree_archive_branch` 归档，未合入即放弃的分支由 `rtree_abandon_branch` 保留为 `archive/abandoned/*` 附注 Tag 后再删除。两种归档互不替代，取消原因须先提交到研发主线。
- 严禁将研发历史直接合入发布线，不得对客户远端执行 `git push --tags`。详见 [rtree-init Skill](<skills/rtree-init/SKILL.md>)。
- 每次发布前用 `rtree_publish(dry_run=true)` 核对完整树路径清单、违规、文件数与增删改，取得审批后才正式发布。
- 诊断、沙箱、缓存只放 `.rtree/.scratch/.tmp/`、隔离 worktree 或仓库外，结束时清理。根 `.scratch/`、`.state-files/`、`.decisions-files/` 等混淆目录和未登记运行态残留均为 error。

## 三、常用工程命令

| 用途 | 命令 |
| --- | --- |
| 本地安装 | `python -m pip install -e .` |
| 全量测试 | `python -m pytest -q` |
| 工作流校验 | `python -m rtree_workflow validate . --json` |
| stdio MCP 服务 | `python -m rtree_workflow mcp` |

## 四、持续同步与提交门禁（Definition of Done）

详则见 `rtree-workflow` Skill；提交前运行 `rtree_sync_check` 或 `rtree_validate` 核对 `.rtree/` 同步情况。功能取消时按 Skill 写 `[-]` 状态与取消详档字段，先提交取消记录再执行分支归档。

<!-- codegraph-begin -->
## CodeGraph

In repositories indexed by CodeGraph (a `.codegraph/` directory exists at the repo root), reach for it BEFORE grep/find or reading files when you need to understand or locate code:

- **MCP tool** (when available): `codegraph_explore` answers most code questions in one call — the relevant symbols' verbatim source plus the call paths between them, including dynamic-dispatch hops grep can't follow. Name a file or symbol in the query to read its current line-numbered source. If it's listed but deferred, load it by name via tool search.
- **Shell** (always works): `codegraph explore "<symbol names or question>"` prints the same output.

If there is no `.codegraph/` directory, do `codegraph init`.
<!-- codegraph-end -->
