# M16：v4.0 极简骨架重构与反向修剪

**状态：** `[x]` 已交付（独立 QA PASS：P0: 0 / P1: 0 / P2: 0，用户已批准提交与 v4.0.0 双线发布）
**回退基线：** `84626988e388403459b4bf97456c2dc1ec2751ea`（`rtree-workflow` HEAD）
**决策依据：** [ADR-0015](<../../.decisions-files/0015-v4-minimal-core-pr-merge-and-reverse-audit.md>)（取代 ADR-0014，修订 ADR-0004/0007/0008/0009/0010/0012/0013）

## 目标与范围

将 v3.0.0 约 9,003 行源码收敛至高 ROI 干净骨架，砍掉低 ROI 边角防御、重复实现与自造误报循环，并补齐外部 PR 紫色 `Merged` 与反向修剪两项刚需。**独立 QA 终验 PASS（P0: 0 / P1: 0 / P2: 0）：`src/rtree_workflow/` 收敛至 3,794 行（13 模块，较 v3.0.0 约 9,003 行净减 57.9%），已删除 `mcp_server.py`、`history_policy.py`、`mcp-config.example.json` 与 `manifest-policy.schema.json`，`__pycache__` 无旧 `.pyc` 残留。**

## 8 组拍板决策与两项刚需

- **D1 废分支仪式降级：** `merged` 校验合入后删分支（`--keep-tag` 可选）；`abandoned` 降为 `--reason` + `--dry-run` + `--yes`，Tag 为纯文本附注 `refs/tags/archive/abandoned/<branch>`。
- **D2 彻底 CLI-first：** 移除 `mcp_server.py`、`rtree-mcp`、`rtree mcp`、`mcp-config.example.json` 与 `rtree-workflow` 别名，仅留单一 `rtree` 入口。
- **D3 移除全历史树审计：** 删除 `history_policy.py` 与 `history_baseline`；`publish` 审本次公开树，`push`/`pre-push` 审远端未包含的新增提交并禁止合入 `rtree-workflow`。
- **D4 精简清单与策略：** 仅保留 `publish_policy.deny_paths`；删除 `allow_paths`、`manifest-policy.schema.json` 与根目录 5 目录协商状态机；v4 清单向后容忍 v3 冗余字段。
- **D5 外部 PR 双路径：** 路径 1 用 `rtree publish --merge-pr <ref>`（可重复传参：单 PR 为 `parents = [previous, pr_oid]` 双父合并，多 PR 为 Git 原生 Octopus Merge，一次推送全部变紫）兼容本地 `cherry-pick`/`merge --squash`/`merge`；路径 2 支持 GitHub 网页合并后 fetch 反向同步回 `rtree-workflow`，并在远端领先时提示防覆盖；若双线公开仓误基于 `rtree-workflow` 提 PR，可在 GitHub 直接将 PR base 改为 `rtree-workflow`。
- **D6 精简校验：** 删除 `rtree state fold`、自然语言 ADR 正则、`case_folding_collisions` 与机械催改告警；行数与钩子漂移降为软告警/warning；补齐模板方括号/未填占位词提示与裸 `install-skills` 退出码 2。
- **D7 共享 Git 层与轻量钩子：** `policy_gate.py`、`branch_archive.py` 复用 `git_ops.py`；钩子 ~18 行并支持 `# rtree-managed-begin/end` 自定义块；`pre-merge-commit` 精确匹配 `release/*`；新增 `publish_remote_branch`。
- **D8 消息规范与去文书：** 移除 `message_warnings` 内部词表与 Conventional 正则；`publish` 支持多段 `-m` 与 `-F/--file`（含 `-`），单行消息发 1 条极简提示；`_pending_commits` 过滤纯受管块变更；`setup` 提示单代理安装。
- **反向修剪：** 新增 `rtree audit --json`（~80 行确定性采集：行数超标、孤立 ADR、断链、陈旧状态文件、近 N 条 `fix`/`revert`/`refactor` 提交、`.scratch/` 笔记与修订过的旧 ADR）与 Skill 4 步反向修剪 SOP（先出对比清单经用户确认再落盘）。

## 并行波次与写入边界

1. **Wave 1（决策与母库自举记录，本任务）：** 落盘 ADR-0015、修订旧 ADR 边界提示与断链、重写 `DECISION.md`/`CONTEXT.md`、新建 M16 详档并更新 `STATE.md`。写入范围仅限 `.rtree/DECISION.md`、`.rtree/STATE.md`、`.rtree/CONTEXT.md`、`.rtree/.decisions-files/**`、`.rtree/.state-files/M16-v4-minimal-rebuild/**`。
2. **Wave 2（核心引擎与 CLI 并行重构）：** 拆分清单/策略、Git 投影与 `--merge-pr`、分支收尾、校验与 `rtree audit`、钩子模板；各叶子写入互不重叠的模块文件与对应单测。
3. **Wave 3（CLI 收口、Skill 与文档对齐）：** 收口 `cli.py` / `pyproject.toml`、更新 `SKILL.md`（4 步反向修剪 SOP 与事件 3 条常识）及双语 README/安装文档。母库自举第一步（Wave 3 叶子 1）已完成并实测：editable 安装 v4.0.0、单一 `rtree` 入口、清单升级 4.0.0 且显式 `publish_remote_branch: main`、双钩子 v4 轻量段哈希一致、`AGENTS.md` 56 行纯受管块（含双线推送与 6 条实测命令）、本机两处 DSH 宿主 `SKILL.md` 与仓库源文件 SHA-256 同为 `88913059a0314c346e980ae50a183dfbcc11f8088b8c03b8eed558bc939885ec`。实测发现并已闭环修复 `rtree setup` 覆盖存量仓工作区 `README.md`/生成样板的 P0 缺陷。
4. **Wave 4（集成终验与自举修剪，独立 QA 已 PASS）：** 独立 QA（`agent-56`）复验结论 **PASS（P0: 0 / P1: 0 / P2: 0）**：
   - 体量与清理：13 模块 3,794 行（净减 57.9%），4 个退役文件已删，`__pycache__` 无旧 `.pyc`；
   - 缺陷闭环：P0 `rtree setup` 存量仓覆盖 `README.md`/生成样板已修复（`engine.py` + 回归用例 #59）；P1 `rtree push origin` 单位置参数误绑 `path` 已修复（`cli.py` 新增 `_resolve_push_args` + 7 分支回归用例 #60）；
   - 全量测试：`python -m pytest -q -p no:cacheprovider` → `60 passed, 0 failed, 0 skipped, 0 xfail`（102.64s）；
   - 隔离克隆预演：`rtree publish` 64 文件、0 违规、0 `.rtree/`、不含根 `AGENTS.md`、14/14 视觉资产；`rtree push origin --dry-run --json` 映射 `refs/heads/repo-publish:refs/heads/main` 且退出码为 0；
   - 母库门禁与文档：`rtree validate . --json`、`rtree audit . --json`、`rtree inspect . --json` 均 `ok: true`（`publish_remote_branch` 为 `main`）；三方 `SKILL.md` SHA-256 同为 `88913059a0314c346e980ae50a183dfbcc11f8088b8c03b8eed558bc939885ec`；双语 `README.md`/`README.zh-CN.md` 均 218 行 1:1 对称，公开文档与模板对 12 个退役词 0 命中。
   - 剩余步骤：保持 `[>]` 待用户审批后执行 `git commit` + `rtree publish` + `rtree push origin --version v4.0.0` + `git push origin rtree-workflow`。

## 完成标准

- 源码收敛至 ~3,500 行量级，`pyproject.toml` 仅保留 `rtree` 入口，退役模块与参数无残留引用。
- `--merge-pr` 双父提交、网页合并反向同步提示、`publish_remote_branch`、轻量 `branch close`、自定义钩子块、`publish -m/-F` 与 `rtree audit --json` 均通过测试。
- `STATE.md` ≤120 行、`DECISION.md` ≤100 行、`AGENTS.md` 受管块 ≤85 行，`rtree validate` 0 error，公开树 0 违规、0 断链。

[STATE.md](<../../STATE.md>) · [ADR-0015](<../../.decisions-files/0015-v4-minimal-core-pr-merge-and-reverse-audit.md>)