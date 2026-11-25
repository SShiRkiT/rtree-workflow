# rtree-workflow 当前状态

**当前焦点：** M04 持续同步门禁、校验增强与同步诊断已合回 `rtree-workflow`；M03 的 v2 双常驻分支与 `v2.0.0` 发布基线不变。

**状态标记：** `[ ]` 待办，`[>]` 进行中，`[x]` 阶段已定稿或子项已交付（子项交付不等于阶段通过用户验收）。

## 阶段进度树

- `[x]` **M01：工作流规范定稿与标准模板库建设**｜已完成（已定稿）｜[阶段详档](<.state-files/M01-spec-and-templates/_stage.md>)
  - `[x]` **01-directory-and-git-isolation**：定稿 [.rtree/](<./>) 目录收口、研发概览分离、三类子目录命名和客户 Git 零污染策略。｜[任务详档](<.state-files/M01-spec-and-templates/01-directory-and-templates.md>)
  - `[x]` **02-layered-interactive-canvas**：历史交付已退役，项目不再采用画布呈现。｜[历史 ADR](<.decisions-files/0003-layered-canvas-navigation-design.md>)
  - `[x]` **03-markdown-and-hook-templates**：生成全套 Markdown 与 Git 保护钩子 [模板](<../templates/>)。
- `[x]` **M02：跨项目自动化初始化与升级**｜交付及母库严格零警告验收已完成｜[阶段详档](<.state-files/M02-initializer-cli/_stage.md>)
  - `[x]` **架构选型**：采用 Python 核心、stdio MCP 与薄 Skill。｜[ADR-0004](<.decisions-files/0004-m02-mcp-hybrid-architecture.md>)
  - `[x]` **实现与契约**：交付核心、CLI、六个 MCP 工具及薄 Skill；工作流分支名统一为 `rtree-workflow`，保留双钩子。
  - `[x]` **母库热升级与回归**：升级前校验 → 预览 → 更新根入口、钩子、清单 → 升级后校验；原有错误全部消除，自动化复测 15/15。
- `[x]` **M03：v2 分支与纯净发布架构**｜已完成并发布 `v2.0.0`｜[阶段详档](<.state-files/M03-v2-branch-and-publish/_stage.md>)
  - `[x]` **01-git-primitives-and-hooks**：落地 `init_v2_repo`、`publish_clean_tree`、`archive_branch` 及 v2 `pre-merge-commit` / `pre-push`，单测已验收。｜[任务详档](<.state-files/M03-v2-branch-and-publish/01-git-primitives-and-hooks.md>)
  - `[x]` **02-templates-engine-and-protocol**：落地 `.scratch/.gitignore`、v2 入口模板、引擎与隔离校验、CLI（`publish`/`archive-branch`）、MCP（`rtree_publish`/`rtree_archive_branch`）及仓内 Skill，全量单测 73/73 通过。｜[任务详档](<.state-files/M03-v2-branch-and-publish/02-templates-engine-and-protocol.md>)
  - `[x]` **批次 3B/3C 收尾**：母库文档、旧 ADR 状态、`rtree_validate` 零警告终验、受管指纹刷新、本机 Skill 同步及 `v2.0.0` 成对 Tag 已完成。
- `[x]` **M04：持续同步门禁、校验增强与同步诊断**｜技术验收完成，已合回研发主线｜[阶段详档](<.state-files/M04-sync-gates-and-check/_stage.md>)
  - `[x]` **01-templates-and-docs**：落地持续同步 Skill、入口模板路由与兼容升级。｜[任务详档](<.state-files/M04-sync-gates-and-check/01-templates-and-docs.md>)
  - `[x]` **02-validate-and-sync-check**：交付状态/ADR 交叉校验、只读 `rtree_sync_check`、`validate --diff` 与 MCP 描述符长度门禁。｜[任务详档](<.state-files/M04-sync-gates-and-check/02-validate-and-sync-check.md>)
  - `[x]` **03-fix-mcp-publish-dry-run**：恢复 `rtree_publish.dry_run`、非空参数校验与 Engine/MCP 参数契约防回归测试。｜[任务详档](<.state-files/M04-sync-gates-and-check/03-fix-mcp-publish-dry-run.md>)
  - `[x]` **04-skill-upstream-pr-sop**：在 `rtree-init` Skill 补充外部 PR 与远端 `main` 超前处理 SOP。｜[任务详档](<.state-files/M04-sync-gates-and-check/04-skill-upstream-pr-sop.md>)

## 基线与下一步

- **回退基线：** M02 基线 `08bdc0c`（`main` 空首提交）；M03 基线 `2cd6f6bd63d4657c97f5ae237c7bf59047cb7248`；M04 回退至 `release-base/v2.0.0`。
- **最近完成：** 合回 `rtree_publish.dry_run` 回归修复（`b5c974f`）、补充 `rtree-init` Skill 外部 PR / 远端 `main` 超前处理 SOP，并准备发布 `v2.1.1`。
- **下一步：** 发布 `v2.1.1` 并推送私仓 `origin` 后，按需同步本机 DSH 全局 `skills/rtree-init/SKILL.md` 与验证 wheel 包安装下的 `apply`/`upgrade`。
