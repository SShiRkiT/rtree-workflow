# rtree-workflow 当前状态

**当前焦点：** 当前无进行中节点。

**状态标记：** `[ ]` 待办，`[>]` 进行中，`[x]` 阶段已定稿或子项已交付（子项交付不等于阶段通过用户验收），`[-]` 已取消（可记录替代方案，不表示验收完成）。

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
  - `[x]` **05-local-model-exclude**：初始化、接管和升级按需设置仓库本地模型文件忽略规则，升级预览只读。｜[任务详档](<.state-files/M04-sync-gates-and-check/05-local-model-exclude.md>)
- `[x]` **M05：发布路径策略与工作区卫生**｜母库已启用，源码、wheel 和双钩子通过技术验收｜[阶段详档](<.state-files/M05-publish-policy/_stage.md>)
  - `[x]` **01-policy**：发布路径策略、清单 schema 和工作区卫生定向验收通过。｜[任务详档](<.state-files/M05-publish-policy/01-policy.md>)
  - `[x]` **02-engine**：已提交策略、清单升级及发布预演定向验收通过。｜[任务详档](<.state-files/M05-publish-policy/02-engine.md>)
  - `[x]` **03-hooks-ci**：双 Git 钩子与可信 CI 检查器定向验收通过。｜[任务详档](<.state-files/M05-publish-policy/03-hooks-ci.md>)
  - `[x]` **04-docs**：文档、Skill 与受管入口迁移定向验收通过。｜[任务详档](<.state-files/M05-publish-policy/04-docs.md>)
  - `[x]` **05-integration**：临时仓库中 CLI 与真实 MCP stdio 协议验收通过。｜[任务详档](<.state-files/M05-publish-policy/05-integration.md>)
- `[x]` **M06：公开历史基线与存量项目修复发布**｜定向与全量验收通过｜[阶段详档](<.state-files/M06-history-baseline/_stage.md>)
- `[x]` **M07：未合并废弃分支归档**｜四叶已合回，工程终验通过｜[阶段详档](<.state-files/M07-abandoned-branch/_stage.md>)
- `[x]` **M08：M06 与 M07 累计复核**｜完整回归、安装验证与主线门禁通过｜[阶段详档](<.state-files/M08-cumulative-review/_stage.md>)
- `[x]` **M09：STATE.md 当前研发焦点去冗余规则与温和提醒**｜Skill、模板、清单指纹与非破坏性提醒已完成｜[阶段详档](<.state-files/M09-state-focus-dedup/_stage.md>)

- `[x]` **M10：校验性能优化**｜同目标加速 11.61 倍；初跑 442 通过、3 失败、1 跳过，定向复验 4 通过；静态工具缺失未验｜[阶段详档](<.state-files/M10-validate-performance/_stage.md>)

## 基线与下一步

- **回退基线：** M02 基线 `08bdc0c`（`main` 空首提交）；M03 基线 `2cd6f6bd63d4657c97f5ae237c7bf59047cb7248`；M04 回退至 `release-base/v2.0.0`。
- **最近完成**　M10 校验性能优化已合回并完成终验，沿用 [M10 阶段详档](<.state-files/M10-validate-performance/_stage.md>) 的验收证据。`v2.3.2` 已通过真实 MCP 纯净发布至本地 `repo-publish`（`6df40fa4384e87e7665a9489a71ac78b5550d5da`）；轻量标签 `v2.3.2` 与该分支同指此提交，`release-base/v2.3.2` 与研发基线同指 `10c7ec1761e1c261c35b5b3711b7717de9998042`。远端状态以远端实际引用为准。
- **发版记录**　`v2.2.0` 纳入 M04 本地模型排除及 M05 发布策略。版本来源、纯净发布和远端核验以 [M05 验收记录](<.state-files/M05-publish-policy/_stage.md>) 及对应 Git 引用为准。
