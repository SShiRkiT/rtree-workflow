# rtree-workflow 当前状态

**当前焦点：** M03（ADR-0005 v2 分支与纯净发布架构）已落地并迁入 v2 双常驻分支，正式发布 `v2.0.0`（`repo-publish` 与 `release-base/v2.0.0`）。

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

## 基线与下一步

- **回退基线：** M02 基线 `08bdc0c`（`main` 空首提交）；M03 基线提交 `2cd6f6bd`（完整提交 `2cd6f6bd63d4657c97f5ae237c7bf59047cb7248`），已由 v2 双常驻分支承载。
- **完成状态：** `rtree-workflow` 与 `repo-publish` 已建立，`v2.0.0` 与 `release-base/v2.0.0` 已成对生成，终验与远端同步按发布记录完成。
