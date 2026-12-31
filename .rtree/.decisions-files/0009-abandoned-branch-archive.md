# ADR-0009 · 未合并废弃分支归档

**状态：** 已接受（Accepted），已落地并通过工程终验；由 [ADR-0013](<0013-v3-architecture-and-oss-rebuild.md>) 修订。\
**回退基线** `b04b02b573f9a17bee3e09b9df96b36363b81119`（已验收的 M06）。\
**关联阶段** [M07](<../.state-files/M07-abandoned-branch/_stage.md>) · [工程终验及证据](<../.state-files/M07-abandoned-branch/05-verification.md>)。

> **v4.0 现行边界（见 [ADR-0015](<0015-v4-minimal-core-pr-merge-and-reverse-audit.md>)）**：`confirm_token`、`superseded_by`、11 字段 JSON 附注与 `<tip_oid>` Tag 子路径已退役；`abandoned` 精简为 `--reason` + `--dry-run` + `--yes`，附注 Tag 固定为 `refs/tags/archive/abandoned/<branch>`（纯文本原因）。

## 背景

已经放弃的短期分支可能仍含未合入的提交。安全清理需要保留最后的提交和放弃原因，并防止归档引用或归档对象进入公开远端。

## 决策

1. 新增 `rtree_abandon_branch(path, branch, reason, confirmed=False, superseded_by=None, confirm_token=None)`。默认只读预览，正式执行要求显式确认和当前计划指纹。保留 `rtree_archive_branch` 的签名、回执和两段祖先强校验。
2. 创建指向废弃尖端的附注 Tag `refs/tags/archive/abandoned/<branch>/<完整tip_oid>`。JSON 记录 `kind=rtree.branch-archive`、`schema_version=1`、`status=abandoned`、`branch`、`tip_oid`、`base_oid`（共同祖先）、`workflow_oid`、`reason`、`superseded_by`、`created_at` 和 `plan_fingerprint`。
3. 在单个 Git 引用事务中验证研发尖端、创建归档 Tag，并按预期尖端删除分支。首版只支持 `feat/*`、`fix/*`、`refactor/*`。拒绝常驻分支、符号引用、被工作树占用的分支、空原因、没有未合入提交的分支、过期令牌和归档冲突。提交事务前复查工作树占用。外部 Git 进程仍可并发变更工作树，Git 引用事务只保证引用更新的原子性。
4. 公开推送和可信 CI 门禁检查来源引用名、目标引用名和附注归档对象身份。只有精确命中私有远端白名单、且目标满足既有备份目标约束时，才允许传输归档。历史基线对归档拦截没有豁免效力。
5. `inspect` 识别新版归档与未分类的 legacy 记录。`validate` 将归档排除出公开历史审计。新增取消状态 `[-]`，同步节点与关联 ADR。保留 M06 的全部语义。MCP 工具总数为 10，两种估算下描述符门禁均严格 `<150`。

## 回退

出现回归时暂停新增废弃归档，从已验收的 M06 基线复验现有工作流。保留已经创建的归档引用与证据。

[决策索引](<../DECISION.md>) · [实施契约](<../.state-files/M07-abandoned-branch/00-contract.md>)
