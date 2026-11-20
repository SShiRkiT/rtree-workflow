# M01 / 01：目录规范、Git 隔离与模板接口

**任务标识：** `01-directory-and-git-isolation`。本详档也记录它与 `03-markdown-and-hook-templates` 的交付接口。

## 任务与边界

- 确立项目本体平铺、单根目录入口和 [.rtree/](<../../>) 集中收口；分开客户说明与研发概览。
- 目标项目只在独立 `workflow` 分支跟踪工作流元数据，启用 `pre-merge-commit` 与 `pre-push` 硬拦截，并核查客户远端保护。
- 母库将入口与示范仓库元数据纳入展示；应用到客户仓库时不得照搬母库跟踪策略。
- 本阶段将上述接口交给 [templates/](<../../../templates/>)；初始化 CLI 单列后续阶段。目标项目的 [Agent 入口模板](<../../../templates/root/AGENTS.md.tpl>) 保留上下文路由、Git 隔离规则、工程命令和会话收尾门禁，R-Tree 核心协作规则由 DSH Agent 预设统一承载。

## 交付与核验

| 交付 | 验收方式 |
| --- | --- |
| [AGENTS.md](<../../../AGENTS.md>)、[README.md](<../../../README.md>)、[OVERVIEW.md](<../../OVERVIEW.md>) | 对照入口、受众分工、项目本体与目录树；按更严格的母库门禁核对入口和状态页。 |
| [STATE.md](<../../STATE.md>)、[DECISION.md](<../../DECISION.md>)、[CONTEXT.md](<../../CONTEXT.md>) | 打开阶段与 ADR 链接，确认热索引精简、术语使用一致，不把示例 SHA 当作基线。 |
| [.gitignore](<../../../.gitignore>)、[.scratch/.gitkeep](<../../.scratch/.gitkeep>) | 验证普通草稿被忽略，空占位文件未被本规则忽略。 |
| [templates/](<../../../templates/>) | 仅在临时 Git 仓库验收 `workflow` 分支与双钩子；保留拒绝与允许场景的证据。 |

**决策依据：** [ADR-0001：Git 隔离](<../../.decisions-files/0001-git-client-zero-pollution-strategy.md>)、[ADR-0002：目录与受众](<../../.decisions-files/0002-directory-naming-and-audience-split.md>)。完成标准以 [M01 阶段验收](<_stage.md>) 为准。
