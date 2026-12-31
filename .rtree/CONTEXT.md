# rtree-workflow 领域术语

本术语表统一研发与 Agent 在任务、上下文、发布边界与工具面上的用语，不记录实现细节或项目进度。v4.0.0 起为纯 CLI 与单一 Skill 架构，见 [ADR-0015](<.decisions-files/0015-v4-minimal-core-pr-merge-and-reverse-audit.md>)。

## 1. 协作与上下文术语

- **续接（continuation）**：项目、工作树与任务约束可确认时，从当前详档继续；上下文压缩不等于任务重启。
- **恢复（recovery）**：无法确认原任务时，从 [STATE.md](<STATE.md>) 重新定位，不凭摘要重建授权。
- **交接（handoff）**：向另一会话或代理移交执行位置与证据入口，不转移运行态或审批。
- **最小补读原则**：同任务续接只补读当前阶段详档；身份或任务不明先查 `STATE.md`；外部提交/分支变更后重验真实工作树。
- **Scratchpad（临时草稿区）**：`.rtree/.scratch/`（[.scratch/](<.scratch/>)），存放临时调查与笔记，非长期事实库；运行态只放其下 `.tmp/`。

## 2. 仓库、分支与发布术语

**rtree-workflow（研发主线 / Workflow Branch）**：
唯一长期研发与私有备份分支，跟踪项目源文件、根 `AGENTS.md` 与 `.rtree/`，不用于对外交付，严禁直接合入发布分支。

**publish_branch（发布分支 / 纯净发布线）**：
清单 `publish_branch` 指定的长期本地分支，只承载公开产品树；可另配 `publish_remote_branch` 指定推送的远端分支（取代旧硬编码映射）。

**Two-Branch Clean Publish（两分支纯净发布）**：
由研发主线经 `rtree publish` 投影纯净公开提交（剥离 `.rtree/` 与 `AGENTS.md` 受管块、剔除 `deny_paths`、附 `Rtree-Source` Trailer），再由 `rtree push` 只推送发布分支与指定版本 Tag。

**AGENTS.md 受管块（Managed Block）**：
根 `AGENTS.md` 中 `<!-- rtree-begin -->` 至 `<!-- rtree-end -->` 之间的段落。纯净发布时被剔除，块外用户自有正文保留；仅当剥离后内容为空时才在公开树省略整个文件。

**Private Backup Remote（私有备份远端）**：
登记在 Git 配置 `rtree.privateBackupRemote` 的远端，允许接收完整研发历史；未登记的远端一律视为公开远端并接受增量防误推审计。

**close_branch（统一分支收尾）**：
`rtree branch close --mode merged|abandoned`：`merged` 校验已合入研发主线后删分支（`--keep-tag` 可选轻量 Tag）；`abandoned` 用 `--reason` + `--dry-run` 预览 + `--yes` 执行，创建纯文本附注 Tag `refs/tags/archive/abandoned/<branch>` 后原子删除分支。

**--merge-pr（外部 PR 本地合入发布）**：
`rtree publish --merge-pr <ref>` 校验 `rtree-workflow` 非 `<ref>` 祖先且 `<previous>..<ref>` 提交树干净后投影纯净提交，推上 GitHub 显示紫色 `Merged`；支持重复传参，单 PR 为双父提交 `parents = [previous, pr_oid]`，多 PR 生成 Octopus Merge。

**Decision ADR（方向决策记录）**：
一项架构方向的持久记录，说明背景、选定方案、放弃方案与回退基线；区别于任务状态或决策索引 [DECISION.md](<DECISION.md>)。

**Baseline Commit（基线提交）**：
可核验的 Git 提交哈希，用作某项方向决策比较、复查或回退的锚点。

## 3. 工具面与工程边界术语

**CLI-first（纯 CLI 优先）**：
唯一入口为 `rtree`，子命令包括 `inspect`、`setup`、`validate`、`publish`、`push`、`branch close`、`audit`、`install-skills`；统一支持 `--json` 与退出码 0（成功）/1（失败）/2（参数缺失或需用户确认）。

**rtree audit（反向审查）**：
`rtree audit --json` 确定性采集行数超标、孤立 ADR、相对断链、陈旧状态文件、近期 `fix`/`revert`/`refactor` 提交、`.scratch/` 笔记与修订过的旧 ADR，供 Skill 4 步反向修剪 SOP 生成修剪清单（经用户确认后落盘）。

**install-skills（多宿主 Skill 安装器）**：
`rtree install-skills --target claude|cursor|codex|gemini [--project] [--dir PATH]` 将单一 Skill 分发到指定宿主；裸调用缺少目标时退出码为 2 并提示单代理安装。

**Threat Model（威胁模型）**：
防开发者与 AI 手滑把工作流元数据或内部分支推向公开远端；由本地双钩子（`pre-push`、`pre-merge-commit`）、确定性发布/推送工具与远端保护共同承担。

**Publish Policy（公开路径策略）**：
仅含 `publish_policy.deny_paths` 剔除规则与公开树相对链接检查；不含 `allow_paths`、根目录目录协商或全历史基线审计。

## 4. 外部依赖与系统边界

| 外部概念 | 本域对应 | 边界说明 |
| --- | --- | --- |
| Git（branch / tag / remote / hook） | 研发主线、发布分支、归档 Tag、私有备份远端、本地双钩子 | `Rtree-Source` Trailer 与 `rtree.*` 配置键是本域约定；钩子以 `# rtree-managed-begin/end` 允许追加用户命令 |
| Coding agent host（Claude Code / Cursor / Codex / Gemini） | 宿主（host）与宿主 Skill 目录 | 目录约定由各宿主维护，`install-skills` 只写入指定单一宿主的 `rtree-workflow/SKILL.md` |
| CodeGraph（可选） | 可选外部代码图谱工具 | 不捆绑进本工具链；见 [docs/integrations/codegraph.md](<../docs/integrations/codegraph.md>) |