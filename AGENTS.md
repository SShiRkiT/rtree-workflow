# 仓库协作入口

这里是 rtree-workflow 规范母库。先读 [STATE.md](<.rtree/STATE.md>) 找到当前焦点、阻塞和下一步；只沿任务需要的路径继续阅读，不默认加载全部详档。

## 一、渐进式上下文路由

| 需要知道 | 到这里读 | 何时读 |
| --- | --- | --- |
| 当前阶段、任务、验收与阻塞 | [STATE.md](<.rtree/STATE.md>) | 每次恢复会话先读 |
| 项目全景、约束与最小流程 | [OVERVIEW.md](<.rtree/OVERVIEW.md>) | 首次接手或变更跨模块规则时 |
| 项目术语及其边界 | [CONTEXT.md](<.rtree/CONTEXT.md>) | 术语有歧义或新增领域概念时 |
| 已拍板的架构方向 | [DECISION.md](<.rtree/DECISION.md>) | 拟改方向、目录或隔离边界时 |
| 阶段范围、叶子任务与验收证据 | [.state-files/](<.rtree/.state-files/>) | 根据状态索引按需定位 |
| 决策动机、取舍、回退基线 | [.decisions-files/](<.rtree/.decisions-files/>) | 根据 ADR 索引按编号打开 |
| 调研笔记、推演和中间产物 | [.scratch/](<.rtree/.scratch/>) | 纯文本可跟踪入 `rtree-workflow`，大日志/临时输出放 `.scratch/.tmp/`（由 `.scratch/.gitignore` 忽略），提交前自查敏感信息 |
| 项目专属规范与 Skill | [`.rtree/.misc/`](.rtree/.misc/)（可选），例如 `.rtree/.misc/.skill/` | 项目专属流程触发时按需读取 |

## 二、Git 分支与纯净发布

- **规范母库双常驻分支**：本仓库自身亦遵循 v2 双常驻分支，以 `rtree-workflow` 承载全量研发与私有备份，以 `repo-publish` 作为纯净对外发布映射 `main`；目标项目沿用同一分支模型。
- **双常驻分支**：目标项目以 `rtree-workflow` 为全量研发主线，跟踪项目本体、根 `AGENTS.md` 与 `.rtree/`（新建项目不建本地 `main`，接管项目保留原 `main`）；以 `repo-publish` 为纯净对外发布分支，禁止根 `AGENTS.md` 与 `.rtree/`，映射远端 `main`。
- **短期工作分支**：`feat/*`、`fix/*`、`refactor/*` 从 `rtree-workflow` 切出；并行开发期间只更新各自独立功能详档 `.rtree/.state-files/<stage>/<feat>.md`，合回 `rtree-workflow` 后统一更新 [STATE.md](<.rtree/STATE.md>)，经明确验收后在合并提交打 `archive/<branch>` Tag 并原子删除分支。
- **纯净发布与热修**：严禁将 `rtree-workflow` 直接合并到 `repo-publish` 或对外 `main`，必须经 `rtree_publish` 免切分支过滤生成纯净提交并成对打 `vX.Y.Z`（`repo-publish`）与 `release-base/vX.Y.Z`（`rtree-workflow` 研发源提交）。热修从对应 `release-base/*` 切出 `hotfix/*`，验收后纯净发布补丁并合回研发主线归档。
- **防误推门禁**：禁止对对外或客户远端执行 `git push --tags`，仅显式推送 `repo-publish:main` 与对应版本 Tag `vX.Y.Z`。启用 `pre-merge-commit` 与 `pre-push` 双钩子检查推送目的地、引用、Tag 及提交历史；本地钩子非权限边界，客户远端仍须启用分支保护。

## 三、常用工程命令速查

| 用途 | 命令 |
| --- | --- |
| 本地可编辑安装 | `python -m pip install -e .` |
| 全量单元测试 | `python -m pytest -q` |
| 工作流规范校验 | `python -m rtree_workflow validate . --json` |
| 启动 stdio MCP 服务 | `python -m rtree_workflow mcp` |

## 四、会话收尾同步门禁（Definition of Done）

每完成或取消一个功能节点，须在阶段提交前更新对应功能详档 `.rtree/.state-files/<stage>/<feat>.md`；特性分支并行期间不改总索引，合回 `rtree-workflow` 后统一同步 [STATE.md](<.rtree/STATE.md>)，记录验收结果或取消/回退基线，涉及方向变更时关联 ADR。
