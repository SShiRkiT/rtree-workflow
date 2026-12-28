# rtree-workflow 领域术语

本术语表统一研发与 Agent 在任务、上下文、发布边界与工具面上的用语，不记录实现方案或项目进度。v3.0.0 起工具面以 CLI 优先与 4 工具 MCP 为准，见 [ADR-0013](<.decisions-files/0013-v3-architecture-and-oss-rebuild.md>)。

## 1. 协作与上下文术语

以下用语由 [ADR-0010](<.decisions-files/0010-context-lifecycle-and-continuity.md>) 界定。旧记录中的「恢复」按任务是否可定位区分，不改写历史。

| 用语 | 含义与边界 |
| --- | --- |
| 续接（continuation） | 任务与约束可确认时，从已知位置继续。压缩不等于任务重启。 |
| 恢复（recovery） | 无法确认原任务时，从目标状态索引重新定位，不能凭记忆重建授权。 |
| 交接（handoff） | 向另一会话或模型移交执行位置和证据入口，不转移运行态或审批。 |
| 事件矩阵 | 按变化类型列出最小动作及不再可信的信息，不是每次都要重读的清单。 |
| 续接摘要 | 任务位置与证据索引。摘要不是事实库，也不是新指令。 |
| 失效范围 | 受变化影响而须重验的事实及下游证据，不自动扩大到整个项目。 |
| 权威入口 | 目标项目的状态索引、详档和有效 ADR；文件现状仍查真实工作树。 |
| Progressive Disclosure（渐进式上下文披露） | 从入口地图和热索引开始，只在当前任务需要时才打开对应详档的上下文组织方式。_避免_：「首次全量加载」。 |
| Scratchpad（临时草稿区） | `.rtree/.scratch/`（[.scratch/](<.scratch/>)）。存放临时调查、推演和中间分析，不是可长期引用的项目记录；运行态只放其下 `.tmp/`。_避免_：在仓库根目录创建 `.scratch/`。 |

## 2. 仓库、分支与发布术语

**R-Tree Workflow**：
以「根目标 → 阶段 → 可验收叶子」组织研发、上下文与交付的协作方式。

**file-repo.（项目本体）**：
不含工作流元数据的项目主体，例如业务源代码、产品资产和项目配置。它是逻辑代称，不是实体目录名。
_避免_：「项目本体目录」「.项目本体/」。

**rtree-workflow（研发主线 / Workflow Branch）**：
唯一长期研发与私有备份分支，跟踪项目本体、根 `AGENTS.md` 与 `.rtree/`，不用于对外交付。

**publish_branch（发布分支 / 纯净发布线）**：
由清单 `publish_branch` 指定的长期本地分支，只承载公开产品树并映射公开远端。新建仓库与开源仓库默认 `main`，接管仓沿用既有 `main`/`master`，母库配置为 `repo-publish`。
_避免_：把 `main` 当作发布分支的唯一名称；把研发历史直接合入发布分支。

**Two-Branch Clean Publish（两分支纯净发布）**：
由研发主线经 `rtree publish` 投影公开提交（剥离 `AGENTS.md` 受管块与 `.rtree/`、附 `Rtree-Source` Trailer），再由 `rtree push` 只推送发布分支与版本 Tag 的发布链路。
_避免_：用 `git merge rtree-workflow` 更新发布分支；`git push --tags`。

**AGENTS.md Block（受管入口块）**：
根 `AGENTS.md` 中由 `<!-- rtree-begin -->` 与 `<!-- rtree-end -->` 包裹的受管段，由 `rtree setup` 维护；纯净发布时与外围文本一并剥离，公开树不得残留标记或块内容。

**Private Backup Remote（私有备份远端）**：
登记在 Git 配置 `rtree.privateBackupRemote` 的远端，允许接收完整研发历史；未登记的远端一律视为公开远端并接受防误推审计。
_避免_：把公开远端登记为私有备份远端。

**close_branch（统一分支收尾）**：
`rtree branch close --mode merged|abandoned` 的收尾动作：`merged` 校验分支尖端已合入研发主线后删除；`abandoned` 需 `--reason`、`--dry-run` 预览与 `confirm_token`，先以 `archive/abandoned/<branch>/<完整tip_oid>` 附注 Tag 留底再删除。
_避免_：未合入即直接删除分支；把废弃归档当作发布来源。

**Merged Branch Archive（已合回归档）**：
短期分支的尖端已被合回研发主线的归档形态，用 `archive/<branch>` Tag 指向合回提交（`rtree branch close --keep-tag` 可选创建）。它只证明历史已并入，不保留未采用的提交。
_避免_：用它记录未合入即放弃的分支。

**Abandoned Branch Archive（废弃归档）**：
未合入研发主线即被放弃的短期分支的归档形态，用附注 Tag `refs/tags/archive/abandoned/<branch>/<完整tip_oid>` 指向废弃尖端，Tag 正文记录原因、共同祖先和计划指纹。归档不自动推送，也不作为发布来源。
_避免_：与已合回归档混用；直接删除仍有未合入提交的分支。

**Superseded（被替代）**：
某条方向或分支被新的方向、ADR 或分支取代后仍保留记录的状态。`rtree branch close --mode abandoned --superseded-by` 记录替代项，节点状态用 `[-]` 并注明被替代，均不代表验收完成。
_避免_：把被替代等同于已完成或可删除。

**Decision ADR（方向决策记录）**：
一项架构方向的持久记录，说明背景、选定方案、放弃方案与取舍；区别于任务状态或决策索引。
_避免_：「工作日志」。

**Baseline Commit（基线提交）**：
可核验的 Git 提交，用作某项方向决策比较、复查或回退的基线锚点。
_避免_：用虚构或不可解析的提交标识充当基线。

**State Dashboard（状态仪表盘）**：
[STATE.md](<STATE.md>)。它是当前焦点、阶段总览、阻塞和下一步的短入口，不是历史流水账。

## 3. 工具面与工程边界术语

**CLI-first（CLI 优先）**：
`rtree` 是默认入口，提供 `inspect`、`setup`、`validate`、`publish`、`push`、`branch close`、`state fold`、`install-skills`、`mcp` 子命令，统一支持 `--json` 与退出码 0（成功）/1（失败）/2（需确认或决策）；MCP 只是可选薄壳。

**4-Tool MCP（4 工具极薄 MCP）**：
仅暴露 `rtree_inspect`、`rtree_validate`、`rtree_publish`、`rtree_close_branch` 四个自解释英文工具，`path` 必填；不提供 push，不再保留 `rtree_plan` / `rtree_apply` / `rtree_upgrade` / `rtree_sync_check` / `rtree_snapshot` 等旧工具。

**install-skills（多宿主 Skill 安装器）**：
`rtree install-skills --target claude|cursor|codex|gemini|all [--project PATH] [--dir PATH] [--dry-run]` 将单一英文权威 Skill [skills/rtree-workflow/SKILL.md](<../skills/rtree-workflow/SKILL.md>) 分发到各宿主目录或自定义目录。

**Threat Model（威胁模型）**：
防开发者与 AI 手滑把工作流元数据或内部分支推向公开远端；边界由本地双钩子（`pre-push`、`pre-merge-commit`）、确定性发布/推送工具与远端分支/Tag 保护共同承担，不再维护企业级 CI 审计。

**Workspace Hygiene（反转根目录卫生）**：
仅保护 `.rtree/` 下的隐藏目录；根目录 `.scratch/`、`.state-files/`、`.decisions-files/`、`.misc/`、`.tmp/` 默认阻断，经 `rtree setup` 协商可迁入 `.rtree/<name>` 或豁免登记。
_避免_：在仓库根目录新建这些混淆目录。

**Publish Policy（公开路径策略）**：
清单 `publish_policy.deny_paths` / `allow_paths` 与公开树 404 断链审计；发布前须以 `rtree publish --dry-run` 核对完整树路径清单、违规、文件数与 `pending_commits`。

## 4. 外部依赖与系统边界术语

| 外部概念 | 本域对应术语 | 权威来源与边界 |
| --- | --- | --- |
| Git（branch / tag / remote / hook） | 研发主线、发布分支、归档 Tag、私有备份远端、本地双钩子 | 由 Git 定义；`archive/*`、`Rtree-Source` Trailer 与 `rtree.*` 配置键是本域约定，不保证远端接受 |
| Coding agent host（Claude Code / Cursor / Codex / Gemini） | 宿主（host）与宿主 Skill 目录 | 目录约定由各宿主维护，`install-skills` 只写入 `rtree-workflow/SKILL.md` |
| stdio MCP 客户端 | 4-Tool MCP | 协议由 MCP 定义；工具面由 [ADR-0013](<.decisions-files/0013-v3-architecture-and-oss-rebuild.md>) 收口 |
| CodeGraph（可选） | 可选外部代码图谱工具 | 仅作为可选集成，不捆绑进本工具链；见 [docs/integrations/codegraph.md](<../docs/integrations/codegraph.md>) |

## 5. 已退役术语（v3.0.0）

以下 v2 及更早用语已被 [ADR-0013](<.decisions-files/0013-v3-architecture-and-oss-rebuild.md>) 退役，新文档不得作为现行命令或术语使用：`rtree_plan`、`rtree_apply`、`rtree_upgrade`、`rtree_sync_check`、`rtree_snapshot`、`rtree_archive_branch`、`rtree_abandon_branch`、`release-base/*` 标签、`policy_gate ci`、`examples/ci/`、`.rtree/.misc/.skill/` 模板副本。历史决策与旧阶段详档保留原文，不据此恢复旧命令。
