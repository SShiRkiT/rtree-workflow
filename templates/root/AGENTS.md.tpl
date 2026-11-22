# {{PROJECT_NAME}} · AI Agent 入口

这是目标项目根目录唯一的 AI 协作入口。客户使用说明见 [README.md](README.md)。

## 一、渐进式上下文路由表（Context Routing）

新会话先读当前进度，其余按任务需要逐层打开。

| 何时读取或写入 | 入口 |
| --- | --- |
| 新会话必读，确认当前进度、阶段与阻塞 | [STATE.md](.rtree/STATE.md) |
| 需要了解深度架构与开发全景 | [OVERVIEW.md](.rtree/OVERVIEW.md) |
| 需要确认领域专有名词及概念边界 | [CONTEXT.md](.rtree/CONTEXT.md) |
| 需要查阅产品或技术方向决策 | [DECISION.md](.rtree/DECISION.md) |
| 需要查看当前阶段任务树与功能详档 | [.state-files/](.rtree/.state-files/) |
| 需要追溯历史选型和决策动机 | [.decisions-files/](.rtree/.decisions-files/) |
| 调研笔记与分析草稿 | [.scratch/](.rtree/.scratch/)（纯文本可跟踪入 `rtree-workflow`，大日志/临时输出放 `.scratch/.tmp/`，由 `.scratch/.gitignore` 忽略，提交前自查敏感信息） |
| 项目专属流程触发时按需读取 | [`.rtree/.misc/`](.rtree/.misc/)（可选），承接项目专属规范和 Skill，如 `.rtree/.misc/.skill/` |

## 二、Git 分支与纯净发布

- **双常驻分支**。`rtree-workflow` 为全量研发主线，跟踪项目本体、根 `AGENTS.md` 与 `.rtree/`。新建项目不建本地 `main`，接管项目保留原 `main`。`repo-publish` 为纯净对外发布分支，映射远端 `main`。
- **短期工作分支**。`feat/*`、`fix/*`、`refactor/*` 从 `rtree-workflow` 切出。并行开发时，特性分支只写各自独立功能详档 `.rtree/.state-files/<stage>/<feat>.md`，不改总索引 `STATE.md`。合回 `rtree-workflow` 后统一更新 `STATE.md`，经明确验收确认，在合并提交打 `archive/<branch>` Tag，归档成功后再删除分支。
- **纯净发布与热修**。严禁将 `rtree-workflow` 直接合并到 `repo-publish` 或对外 `main`，必须经 `rtree_publish` 过滤生成纯净提交。发版成对打 `vX.Y.Z`（`repo-publish`）与 `release-base/vX.Y.Z`（`rtree-workflow` 对应研发源提交）。热修从对应 `release-base/*` 切出 `hotfix/*`，验收后纯净发布补丁版本、补齐对应 `release-base/*`，再合回研发主线并归档。
- **防误推门禁**。禁止对对外或客户远端执行 `git push --tags`，仅显式推送 `repo-publish:main` 与对应纯净版本 Tag `vX.Y.Z`。启用 `pre-merge-commit` 与 `pre-push` 双钩子，检查推送目的地、引用及提交范围。本地钩子非权限边界，客户远端仍须启用分支保护。

## 三、常用工程命令速查

| 用途 | 命令 |
| --- | --- |
| 构建 | `{{BUILD_CMD}}` |
| 测试 | `{{TEST_CMD}}` |
| 代码检查 | `{{LINT_CMD}}` |

## 四、会话收尾同步门禁（Definition of Done）

每完成或取消一个功能节点，都必须在阶段 Commit 前更新对应功能详档 `.rtree/.state-files/<stage>/<feat>.md`。特性分支并行开发期间不改总索引，合回 `rtree-workflow` 后统一同步 [STATE.md](.rtree/STATE.md)。完成时记录验收结果，取消时记录原因、是否回退及回退基线，涉及方向变更时关联 ADR。
