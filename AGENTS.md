<!-- rtree-begin -->
# rtree-workflow · AI Agent 入口

本文件是目标仓库中 AI Coding Agent 的受管入口；面向客户的产品说明见 `README.md`。

主代理推进任务前必须主动加载 `rtree-workflow` Skill（未安装时运行 `rtree install-skills`），并遵循其持续同步与收尾核验门禁。

## 1. 渐进式上下文路由

任务启动、恢复或切换前先读当前进度，其余按任务需要逐层打开；每次从 [.rtree/STATE.md](.rtree/STATE.md) 进入。

| 何时读取 | 入口 |
| --- | --- |
| 任务启动、恢复或切换前 | [.rtree/STATE.md](.rtree/STATE.md) |
| 同任务续接或跨会话交接 | 按 `rtree-workflow` Skill 判断最小补读范围；无法定位任务时从 [STATE.md](.rtree/STATE.md) 恢复。 |
| 首次接手或任务跨模块 | [.rtree/OVERVIEW.md](.rtree/OVERVIEW.md) |
| 术语或实体边界有歧义 | [.rtree/CONTEXT.md](.rtree/CONTEXT.md) |
| 方向或边界取舍前 | [.rtree/DECISION.md](.rtree/DECISION.md) 与相关 ADR |
| 阶段任务树与功能详档 | 按需读 [.rtree/.state-files/](.rtree/.state-files/) |
| 选型和决策动机 | 按需读 [.rtree/.decisions-files/](.rtree/.decisions-files/) |
| 内部调研、内部维护说明、内部 Issue 等非公开资产 | 只放 [.rtree/.scratch/](.rtree/.scratch/)；正式状态和 ADR 仍走各自规范路径。 |

### Do NOT load

- 默认不要加载 `.rtree/.state-files/` 全部历史，只打开当前阶段与正在处理的功能详档。
- 不要加载 `.rtree/.decisions-files/` 中无关的 ADR，只读当前任务引用或方向变更需要的决策。
- 除非任务明确涉及，不要加载 `.rtree/.scratch/` 草稿与日志。
- 除追溯历史外，不要加载 `STATE.md` / `DECISION.md` 中已折叠的旧阶段和归档决策。

## 2. Git 分支与纯净发布

- `rtree-workflow` 为全量研发主线，跟踪项目本体、本 `AGENTS.md` 与 `.rtree/`。纯净发布分支（新仓默认 `main`，接管仓复用原 `main`/`master` 并记入 `publish_branch`）只含公开产品树并映射公开远端。
- `feat/*`、`fix/*`、`refactor/*` 从 `rtree-workflow` 切出；并行期只更新各自的 `.rtree/.state-files/` 详档，由合回验收入口同步总索引。分支收尾统一使用 `rtree branch close`（`--mode merged` 或 `--mode abandoned`）。
- 严禁将 `rtree-workflow` 合入发布分支或对外 `main`。用 `rtree publish` 发布（先运行 `rtree publish --dry-run` 预演），用 `rtree push <remote>` 推送；永远不要执行 `git push --tags`。
- **母库特例（双线推送）**：本仓库为 `rtree-workflow` 母库，`repo-publish` 映射 `origin/main` 供普通用户安装使用，`rtree-workflow` 为全量研发主线供开发者查看研发历史与实践；每次发版均须推送双线：先用 `rtree publish` + `rtree push origin` 推送纯净 `main`，再执行 `git push origin rtree-workflow` 同步研发主线（`origin` 已登记在 `rtree.privateBackupRemote`），仍严禁执行 `git push --tags`。
- 保持本地 `pre-push`、`pre-merge-commit` 钩子启用；钩子用于防误操作，真正的边界仍由远端分支与 Tag 保护承担。
- 运行态缓存只放 `.rtree/.scratch/.tmp/` 或仓库外。仅保护 `.rtree/` 下的隐藏目录；不要在根目录创建 `.scratch/`、`.state-files/`、`.decisions-files/`、`.misc/` 或 `.tmp/`。

## 3. 常用工程命令

以下为母库已实测的工程命令：

| 用途 | 命令 |
| --- | --- |
| 本地安装（editable） | `python -m pip install -e . --no-build-isolation --no-deps` |
| 全量测试 | `python -m pytest -q -p no:cacheprovider` |
| 工作流校验 | `rtree validate . --json` |
| 纯净发布预演 | `rtree publish . --dry-run --json` |
| stdio MCP 服务 | `rtree mcp` |

## 4. 持续同步与提交门禁（Definition of Done）

遵循 `rtree-workflow` Skill：事件发生即更新 `.rtree/`，提交前运行 `rtree validate`，`STATE.md` 保持在 120 行以内（`rtree state fold` 可归并超期已完成阶段）。功能取消时先提交 `[-]` 状态与取消原因；`rtree branch close --mode abandoned` 必须经过 `--dry-run` 预览与 `confirm_token` 确认。
<!-- rtree-end -->
