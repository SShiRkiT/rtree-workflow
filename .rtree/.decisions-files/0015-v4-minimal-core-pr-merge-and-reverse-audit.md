# ADR-0015：v4.0 极简骨架重构、外部 PR 紫色 Merged 与反向修剪机制

**状态：** 已接受（Accepted）。
**日期：** 2026-12-31
**决策者：** rtree-workflow 维护者
**回退基线：** `84626988e388403459b4bf97456c2dc1ec2751ea`（`rtree-workflow` HEAD）
**演进关系：** 取代 [ADR-0014](<0014-publish-message-structure-and-consistency-fixes.md>)（吸收其有效修复项，废弃启发式词表/正则补丁），修订 [ADR-0004](<0004-m02-mcp-hybrid-architecture.md>)、[ADR-0007](<0007-publication-policy-and-hygiene.md>)、[ADR-0008](<0008-public-history-baseline.md>)、[ADR-0009](<0009-abandoned-branch-archive.md>)、[ADR-0010](<0010-context-lifecycle-and-continuity.md>)、[ADR-0012](<0012-custom-publish-message.md>)、[ADR-0013](<0013-v3-architecture-and-oss-rebuild.md>)。

## 背景与问题

全量从 0 对照初心审计表明，v3.0.0 虽跑通骨架，但 9,003 行源码中超半数为低 ROI 边角防御、重复实现与自造误报循环，需收敛至 ~3,500 行干净骨架并补齐两项刚需：外部 PR 合并后必须在 GitHub 显示紫色 `Merged`，以及工具自身具备可执行的反向修剪能力。

## 核心决策

### D1 废分支仪式降级

- `branch close --mode merged` 仅校验分支尖端已合入 `rtree-workflow` 后删除分支，`--keep-tag` 可选创建轻量 Tag。
- `--mode abandoned` 砍掉 64 位 `confirm_token`、11 字段 JSON 附注 Tag、`<tip_oid>` 路径、`superseded_by` 与跨模块 Tag 链拦截，降为 `--reason` + `--dry-run` 预览 + `--yes` 执行：创建纯文本附注 Tag `refs/tags/archive/abandoned/<branch>` 后原子删除分支。

### D2 彻底 CLI-first

- 移除 `mcp_server.py`、`rtree-mcp`、`rtree mcp`、`mcp-config.example.json` 与重复别名 `rtree-workflow`，`pyproject.toml` 仅留单一 `rtree` 入口。

### D3 砍掉全历史树审计与 `history_baseline`

- 移除 `history_policy.py` 与 282 行二进制 tree 扫描器。
- `publish` 仅审计本次公开树；`push` 与 `pre-push` 仅审计远端尚未包含的新增提交并禁止合入 `rtree-workflow`。

### D4 砍掉 `allow_paths`、无用 Schema 与根目录 5 目录协商

- 仅保留 `publish_policy.deny_paths` 剔除语义。
- 删除 `manifest-policy.schema.json` 与 `--migrate-root`/`--exempt-root`/`needs_decision` 协商状态机；新 v4 清单精简并向后容忍旧 v3 冗余字段。

### D5 外部 PR 必须显示 GitHub 紫色 `Merged`（双路径）

- **路径 1（本地先审/改/测）：** 砍掉默认空转的 `--upstream-commit` + `--strategy ff_only|allow_clean_merge`，改为参数 `rtree publish --merge-pr <ref>`——仅校验 `rtree-workflow` 非 `<ref>` 祖先且 `<previous>..<ref>` 新增提交树干净，直接投影纯净公开提交，兼容 `cherry-pick` / `merge --squash` / `merge` 任意本地合入方式，推上 GitHub 必显紫色 `Merged`。`--merge-pr` **支持可重复传参**：单个 PR 生成 `parents = [previous, pr_oid]` 双父合并提交；多个 PR 生成 Git 原生 Octopus Merge（`parents = [previous, ...pr_oids]`），一次推送全部变紫。
- **路径 2（GitHub 网页直接点 Merge）：** 支持先在 GitHub 合并，再 `git fetch` 将远端合并提交反向同步回 `rtree-workflow`；`publish` 在检测到远端领先时发出防覆盖提示。若双线公开仓有人误基于 `rtree-workflow` 提 PR，可在 GitHub 直接将 PR base 改为 `rtree-workflow`（改基后即可审阅合并或走 `--merge-pr`）。
- **落地实测：** 核心源码已从 v3 的 9,003 行收敛至 **3,767 行（13 模块）**，`mcp_server.py`、`history_policy.py`、`mcp-config.example.json` 与 `manifest-policy.schema.json` 已删除。

### D6 精简校验与去文书噪音

- 删除 `rtree state fold`、148 行自然语言 ADR 正则、`case_folding_collisions` 与机械催改 `.rtree/` 告警。
- `AGENTS.md`（仅受管块 ≤85 行）、`STATE.md`（≤120 行）、`DECISION.md`（≤100 行）降为软告警。
- 补齐 `[...]`/`TBD` 模板占位提示与裸 `rtree install-skills` 退出码 2 校验。

### D7 共享 Git 层与轻量可扩钩子

- `policy_gate.py` 与 `branch_archive.py` 复用 `git_ops.py` 原语。
- 钩子 shell 压缩至 ~18 行并以 `# rtree-managed-begin/end` 允许用户追加自定义命令；钩子漂移降为 warning。
- `pre-merge-commit` 精确匹配 `release/*`；新增可选清单字段 `publish_remote_branch` 取代硬编码 `repo-publish -> main`。

### D8 重构消息规范与清黑话

- 砍掉 `message_warnings` 内部词表与 Conventional 正则；`publish` 支持多段 `-m` 拼接与 `-F/--file`（含 `-` stdin），单行消息发 1 条极简非阻断正文提示。
- `_pending_commits` 过滤纯受管块 `AGENTS.md` 变更；`setup` 提示改为单代理安装。
- 将 ADR-0010 八行事件矩阵精简为 3 条常识并修正 `CONTEXT.md`。

### 反向审查与修剪（`rtree audit` + Skill 4 步 SOP）

- 新增约 80 行确定性 `rtree audit --json`，采集：行数超标、孤立 ADR、相对断链、陈旧状态文件、近 N 条 `fix`/`revert`/`refactor` 踩坑提交、`.scratch/` 笔记与修订过的旧 ADR。
- 配合 `SKILL.md` 4 步反向修剪 SOP，让 AI 定期拿历史踩坑记录反审并修剪现有 ADR 与状态记录；先出对比清单经用户确认再落盘。

## 备选方案与取舍

| 备选方向 | 放弃原因 |
| --- | --- |
| 保留 4 工具 MCP 薄壳 | 现代 Coding Agent 均具备终端能力，MCP 与 CLI 重复维护且增加上下文与测试负担。 |
| 保留 `confirm_token` 与 11 字段归档 Tag | 防手滑定位下 `--dry-run` + `--yes` 已足够，重型仪式只增加理解成本。 |
| 继续扩充启发式词表/正则补丁（ADR-0014 路线） | 词表和正则必然持续误报并诱发补丁循环，直接删除判断逻辑比修补更干净。 |
| 仅靠 GitHub 网页合并外部 PR | 本地先审/改/测场景无法覆盖，需 `--merge-pr` 本地双父投影与网页反向同步双路径。 |

## 回退与验收

- **回退基线：** `84626988e388403459b4bf97456c2dc1ec2751ea`（`rtree-workflow` HEAD）。实施在独立分支进行，若出现阻塞性回归，基于该基线整体回退，不重写共享远端历史。
- **验收标准：**
  1. `pyproject.toml` 仅保留 `rtree` 单一入口，源码收敛至 ~3,500 行量级，无 MCP / `history_baseline` / `allow_paths` / `state fold` / `confirm_token` 残留引用。
  2. `rtree publish --merge-pr <ref>` 生成的公开提交 `parents` 为 `[previous, pr_oid]` 且公开树干净，兼容本地三种合入方式；远端领先提示与 `publish_remote_branch` 生效。
  3. `branch close` 两种模式、钩子自定义块与漂移 warning、`publish -m/-F` 与单行正文提示、`install-skills` 裸调用退出码 2、`rtree audit --json` 均通过定向回归测试。
  4. `STATE.md` ≤120 行、`DECISION.md` ≤100 行、`AGENTS.md` 受管块 ≤85 行，`CONTEXT.md` 与 Skill 不含退役命令黑话，全库无新增断链。

[决策索引](<../DECISION.md>) · [M16 阶段详档](<../.state-files/M16-v4-minimal-rebuild/_stage.md>)