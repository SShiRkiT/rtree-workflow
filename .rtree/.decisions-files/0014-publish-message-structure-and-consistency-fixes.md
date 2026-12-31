# ADR-0014：发布提交消息结构化规范与 v3 规则一致性修复

**状态：** 已被 [ADR-0015](<0015-v4-minimal-core-pr-merge-and-reverse-audit.md>) 取代（Superseded）。\
**日期：** 2026-12-31\
**决策者：** rtree-workflow 维护者\
**回退基线：** `84626988e388403459b4bf97456c2dc1ec2751ea`（`rtree-workflow` HEAD）\
**演进关系：** 修订 [ADR-0012](<0012-custom-publish-message.md>)（发布消息多行传参、结构化改动要点提示与条件化 `AGENTS.md` 告警）与 [ADR-0013](<0013-v3-architecture-and-oss-rebuild.md>)（`AGENTS.md` 块级行数上限、`_pending_commits` 过滤、`setup` 提示对齐与 Skill/MCP 约束）。

> 本 ADR 已被 ADR-0015 取代：多段 `-m`、`-F`、受管块行数、`_pending_commits` 过滤与单代理提示等有效项已合入 ADR-0015，启发式内部词表与 Conventional 正则补丁废弃。

## 背景与问题

v3 精简后，`skills/rtree-workflow/SKILL.md`、`src/rtree_workflow/cli.py`、`src/rtree_workflow/mcp_server.py` 与 `_publish_message_warnings()` 均未引导或支持多行结构化提交消息，导致公开分支提交退化为单行标题，缺少面向外部读者的变动要点清单。

全库规则排查同时暴露 5 处 v3 规则前后冲突：`AGENTS.md` 公开发布（净化后保留）与内部词告警打架；`AGENTS.md` 85 行整文件限额与保留用户自有正文打架；`_pending_commits` 混入纯受管块 `AGENTS.md` 提交；`setup` 下一步仍推荐 `--target all`；`_CONVENTIONAL_SUBJECT` 漏逗号误报多 scope。

## 核心决策

### 1. CLI `rtree publish` 多行消息传参增强与帮助文本（`src/rtree_workflow/cli.py`）

- `-m` / `--message` 改为 `action="append"`，多次传入时以空行 `\n\n` 自动拼接，对齐 `git commit -m <subject> -m <body>` 习惯。
- 新增 `-F` / `--file`，支持从文件路径或 `-`（stdin / HEREDOC）读取多行提交消息，与 `-m` 互斥。
- 为 `-m` / `-F` 补充清晰 `help` 文本，写明推荐结构：`<type>(<scope>): <summary>` + 空行 + `- <change>` 改动要点列表；同步更新 `README.md` 命令速查。

### 2. 精简 Skill 与 MCP 描述，明确 Agent 自动生成并应用提交/发布消息（`skills/rtree-workflow/SKILL.md`、`src/rtree_workflow/mcp_server.py`）

- `SKILL.md` 增量描述保持极简，明确要求开发提交（`commit`）与纯净发布（`publish`）消息均由 Agent 根据本次任务与实际改动（发版时参考 `pending_commits` 与公开 diff）自动生成并直接应用，采用「`<=72` 字符 Conventional Commit 概要标题 + 空行 + 2–6 条 `- ` 改动要点列表」；对外发版不泄露内部元数据词。
- 同步更新 `mcp_server.py` 中 `rtree_publish.message` 字段描述；落地实现时同步刷新本机 DSH 宿主 `SKILL.md` 副本。

### 3. 发布消息质量提示增强与 5 处 v3 规则冲突修复

- **新增第 4 条非阻断 `message_warnings`（方案 A）：** 当发布消息仅有单行标题、缺少空行与正文/改动要点时，返回非阻断告警提示补充公开改动清单（`src/rtree_workflow/git_ops.py` 的 `_publish_message_warnings`）。
- **冲突 1 — `AGENTS.md` 内部词告警按公开投影状态条件判定（`src/rtree_workflow/git_ops.py`）：** 仅当公开树实际省略/不含 `AGENTS.md`（`agents_state in ("absent", "omitted")`）时，发版消息提及 `AGENTS.md` 才告警；若保留用户自有正文公开发布（`agents_state in ("plain", "sanitized")`），不再误报。`"rtree-workflow"` 仍保留在 `_INTERNAL_MESSAGE_TERMS`，以防业务仓库误泄内部研发分支名。
- **冲突 2 — `AGENTS.md` 85 行上限仅约束受管块自身（`src/rtree_workflow/engine.py`）：** `rtree validate` 对 `AGENTS.md` 仅统计 `<!-- rtree-begin -->` 到 `<!-- rtree-end -->` 受管块行数（≤ 85 行；无受管块标记时才统计整文件），不限制用户自有项目规则行数。
- **冲突 3 — `_pending_commits` 过滤纯受管块 `AGENTS.md` 变更（`src/rtree_workflow/git_ops.py`）：** 若开发提交仅改动 `.rtree/` 或仅改动 `AGENTS.md` 受管块内文本（剥离受管块后公开树无差异），不计入 `pending_commits`，防止误导 Agent 将内部改动写入公开提交说明。
- **冲突 4 — `cli.py` `setup` 下一步提示对齐单代理安装原则：** 将 `rtree install-skills --target all` 改为 `rtree install-skills --target <claude|cursor|codex|gemini>`，与 `docs/install.md` / `README.md` 保持一致。
- **冲突 5 — 修复 `_CONVENTIONAL_SUBJECT` 多 scope 逗号正则（`src/rtree_workflow/git_ops.py`）：** 在 scope 字符集中补充 `,`（如允许 `feat(docs,publish):`），消除标准多 scope 误报。

## 备选方案与取舍

- **缺失改动要点正文时硬报错阻断（方案 B）：** 放弃，保持与现有 3 条风格告警一致的非阻断策略，不破坏手工/脚本单行调用；主要靠精简 Skill + CLI help + MCP schema 驱动 Agent 产出结构化多行消息。
- **无条件从 `_INTERNAL_MESSAGE_TERMS` 删除 `AGENTS.md`：** 放弃，新仓纯受管 `AGENTS.md` 会被省略，仍需防公开消息误提不存在的 `AGENTS.md`，按 `agents_state` 条件判定最精准。
- **从 `_INTERNAL_MESSAGE_TERMS` 删除 `rtree-workflow`：** 放弃，普通业务仓仍需防误泄内部研发分支名。

## 后果、落地前置与回退

- 本 ADR 当前为**待实现**状态，暂未改动任何代码；将在用户确认并完成全量工作流目标对齐审核（从 0 对照最初设计目标排查历史遗留的臃肿、无必要与冲突决策）后统筹安排实现与回归测试。
- 落地验收范围：CLI 多行传参单测、第 4 条 `_publish_message_warnings` 与条件 `AGENTS.md` 告警、`AGENTS.md` 受管块行数限额、`_pending_commits` 过滤、`setup` 提示对齐、`_CONVENTIONAL_SUBJECT` 多 scope 正则，以及 `SKILL.md` / MCP 描述与本机 DSH 宿主 `SKILL.md` 副本同步。
- 若需回退，回退基线为 `84626988e388403459b4bf97456c2dc1ec2751ea`（`rtree-workflow` HEAD）。

[决策索引](<../DECISION.md>) · [ADR-0012](<0012-custom-publish-message.md>) · [ADR-0013](<0013-v3-architecture-and-oss-rebuild.md>)
