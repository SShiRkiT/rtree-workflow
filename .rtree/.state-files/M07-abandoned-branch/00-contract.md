# 00-contract · 废弃归档契约

**状态** `[x]` 已登记批准的契约。\
**依据** [ADR-0009](<../../.decisions-files/0009-abandoned-branch-archive.md>)。

## 接口与执行条件

- `rtree_abandon_branch(path, branch, reason, confirmed=False, superseded_by=None, confirm_token=None)` 默认只读预览。正式执行必须显式确认，并提供与当前计划指纹相符的 `confirm_token`。
- `rtree_archive_branch` 沿用原签名、回执和两段祖先强校验，用于已合回分支。
- 首版只接受 `feat/*`、`fix/*`、`refactor/*`。常驻分支、符号引用、被任一工作树占用的分支、空原因、没有未合入提交、过期令牌和归档冲突均拒绝。

## 归档记录与事务

附注 Tag 为 `refs/tags/archive/abandoned/<branch>/<完整tip_oid>`，指向废弃分支的尖端。附注使用以下 JSON 字段。

| 字段 | 内容 |
| --- | --- |
| `kind` | `rtree.branch-archive` |
| `schema_version` | `1` |
| `status` | `abandoned` |
| `branch` | 废弃分支名称 |
| `tip_oid` | 废弃尖端完整 OID |
| `base_oid` | 与研发尖端的共同祖先 OID |
| `workflow_oid` | 研发尖端 OID |
| `reason` | 废弃原因 |
| `superseded_by` | 可选的替代项 |
| `created_at` | 创建时间 |
| `plan_fingerprint` | 归档计划指纹 |

同一个 Git 引用事务验证研发尖端、创建归档 Tag，并按预期尖端删除分支。执行前检查工作树占用。来自外部 Git 进程的工作树变更与引用事务不能共用同一原子边界。

## 门禁与工作流状态

- 公开推送与可信 CI 检查来源引用名、目标引用名和附注归档对象身份。私有远端须精确命中白名单，同时满足既有备份目标约束，才可传输归档。历史基线不豁免归档拦截。
- `inspect` 识别新版记录和未分类的 legacy 记录。`validate` 将归档排除出公开历史审计。其余 M06 语义保持。
- 规范新增 `[-]` 取消状态，并将节点和关联 ADR 的状态纳入同步校验。
- MCP 合计 10 个工具。两种长度估算下，描述符均须严格小于 150 tokens。
