# M01：工作流规范定稿与标准模板库建设

**状态：** `[x]` 已完成（用户定稿）。  
**目标：** 交付一套可阅读、可复用的 R-Tree 规范，且不要求改造目标仓库的项目本体。  
**范围边界：** 规范、活体示范与模板库；不开发 CLI，不在真实客户仓库试运行。

## 阶段交付

| 叶子 | 交付物 | 验收入口 |
| --- | --- | --- |
| `01-directory-and-git-isolation` | 根目录收口、独立 `workflow` 分支与双钩子硬拦截、受众分工与母库活体文档 | [任务详档](<01-directory-and-templates.md>) |
| `03-markdown-and-hook-templates` | 可复用 Markdown 骨架、轻量 Agent 入口模板及 `pre-merge-commit`、`pre-push`；R-Tree 核心协作规则由 DSH Agent 预设承载 | [templates/](<../../../templates/>)、[ADR-0001](<../../.decisions-files/0001-git-client-zero-pollution-strategy.md>) |

## 定稿结论

- Git 隔离采用单一独立 `workflow` 分支，配合 `pre-merge-commit`、`pre-push` 在钩子覆盖范围内硬拦截。
- Agent 入口采用精简版 35 行 [AGENTS.md.tpl](<../../../templates/root/AGENTS.md.tpl>)。

## 验收清单

- [x] 核对母库示范的目录结构和文档链接；当时入口 31 行（上限 85），状态页 20 行（上限 90），决策索引 11 行（上限 100）。
- [ ] 在临时 Git 仓库验证：工作流元数据只在 `workflow` 分支保留历史；合并和推送在钩子覆盖范围内被拦截，纯产品改动可通过。
- [x] 用户已确认规范与模板作为项目基线；可核验提交尚未在此记录。

阶段子项的交付标记见 [STATE.md](<../../STATE.md>)。用户已定稿，[M02](<../M02-initializer-cli/_stage.md>) 已启动架构选型调研；未勾选的实测项保留，不视为已通过。
