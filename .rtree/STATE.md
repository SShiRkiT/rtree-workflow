# rtree-workflow 当前状态

**当前焦点：** M02 交付及规范母库严格零警告验收已完成；下一阶段待定。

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

## 基线与下一步

- 已建立三分支基线：`main` 仅跟踪项目本体，`rtree-workflow` 仅跟踪工作流元数据，`full-main` 保留完整母库工作区。回退点为 `main` 的空首提交 `08bdc0c`。
- 规范母库例外已归入校验结果的 `info`，不计入 `warnings`；钩子和模板漂移检查继续生效。下一阶段待定。
