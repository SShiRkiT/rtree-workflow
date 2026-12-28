# M14 05 · 统一分支收尾 `close_branch`

**状态：** `[ ]` 待办\
**波次 / 依赖：** Wave 2（依赖 [叶子 01](<01-core-models-policy-markdown.md>)；与 [叶子 03](<03-git-ops-publish-push.md>)、[叶子 04](<04-policy-gate-hooks.md>)、[叶子 06](<06-skill-installer.md>) 并行）\
**决策依据：** [ADR-0013](<../../.decisions-files/0013-v3-architecture-and-oss-rebuild.md>)\
**回退基线：** `b22d1e71a2ef9d2bfcba963643fee10388b1d956`

## 唯一写入范围（Write Scope）

- `src/rtree_workflow/branch_archive.py`
- 本详档 `.rtree/.state-files/M14-v3-open-source-rebuild/05-branch-close.md`

## 交付规格与接口契约

1. **统一入口 `close_branch`**
   - 签名：
     ```python
     def close_branch(
         root: Path,
         *,
         branch: str,
         mode: Literal["merged", "abandoned"],
         reason: str | None = None,
         superseded_by: str | None = None,
         keep_tag: bool = False,
         dry_run: bool = False,
         confirmed: bool = False,
         confirm_token: str | None = None,
     ) -> dict[str, object]:
     ```
   - **放开分支前缀限制，仅保护核心常驻分支：**
     - 允许关闭任意合法本地分支名（不再限定 `feat/*`/`fix/*`/`refactor/*`，支持 `chore/*`、`hotfix/*`、`docs/*`、`wt/*` 或自定义名）；
     - 严格禁止关闭受保护分支：`rtree-workflow`、当前清单中的 `publish_branch`、`main`、`master`；
     - 拒绝符号引用、非法分支名、不存在的分支以及正被任意 Git worktree 检出的分支。

2. **`mode="merged"`（已合入分支收尾）**
   - **免手填 `merge_commit`：** 自动解析 `refs/heads/<branch>` 尖端 `tip_oid` 与 `refs/heads/rtree-workflow` 尖端 `workflow_oid`，使用 `git merge-base --is-ancestor <tip_oid> <workflow_oid>` 验证该分支全部提交已合入研发主线；未合入时硬拒绝并提示改用 `mode="abandoned"`。
   - **默认不强制攒 Tag：**
     - `keep_tag=False`（默认）：`dry_run=True` 返回预览（`branch`、`tip_oid`、`workflow_oid`、`tag: None`）；`dry_run=False` 直接经单条原子引用事务删除 `refs/heads/<branch>`。
     - `keep_tag=True`：先校验 `refs/tags/archive/<branch>` 不存在（不覆盖同名旧 Tag），再在单个 `git update-ref --stdin` 事务中以 `tip_oid`（或研发主线对应锚点）创建 `refs/tags/archive/<branch>` 并删除 `refs/heads/<branch>`。
   - 不要求 `confirm_token`（已合入历史已保留在 `rtree-workflow`，属于可安全收尾的常规动作）。

3. **`mode="abandoned"`（未合入废弃分支留底）**
   - 要求非空 `reason`，且验证分支存在相对 `rtree-workflow` 的未合入独有提交（若已完全合入，提示改用 `mode="merged"`）。
   - 计算计划指纹 `confirm_token`（绑定 `branch`、`tip_oid`、`workflow_oid`、`reason`、`superseded_by`）。
   - `dry_run=True` 或 `not confirmed` 时，返回只读预览：`ok: False, needs_confirmation: True`（当 `dry_run=True` 时 `ok: True, dry_run: True`），附 `tip_oid`、`base_oid`、`unique_commits`、`archive_ref`（`refs/tags/archive/abandoned/<branch>/<tip_oid>`）与 `confirm_token`。
   - `dry_run=False` 且 `confirmed=True` 时，要求传入匹配的 `confirm_token`；先创建并校验带 JSON 载荷（`kind: "rtree.branch-archive"`）的附注 Tag 对象，再在单个 `git update-ref --stdin` 事务中校验 `workflow_oid` 与 `tip_oid`、写入 `archive_ref` 并删除 `refs/heads/<branch>`；任一失败保留原分支。

4. **兼容校验与辅助**
   - 保留 `inspect_abandoned_archives(root)` 供 `validate` 检查既有 `archive/abandoned/*` 附注 Tag 完整性（放开其分支名校验以匹配新规则）。
   - 全量报错文案改为清晰英文，所有子进程显式传 `stdin=subprocess.DEVNULL`。

## 验收条件与命令

1. 模块符合 PEP 8 与完整类型标注，不含硬编码中文报错。
2. 临时 Git 仓库冒烟验证：
   - 拒绝关闭 `main`、`master`、`rtree-workflow` 及清单 `publish_branch`；
   - 自定义分支名 `chore/cleanup` 合入 `rtree-workflow` 后，`close_branch(..., mode="merged")` 无需 `merge_commit` 即成功删分支且不产生多余 Tag；传 `keep_tag=True` 时正确生成 `refs/tags/archive/chore/cleanup`；
   - 未合入分支传 `mode="merged"` 被拒绝；传 `mode="abandoned"` 经 `dry_run=True` 拿到 `confirm_token` 后再以 `confirmed=True` 执行，原子创建 `refs/tags/archive/abandoned/...` 附注 Tag 并删除原分支。
3. 回报改动摘要与自检结果，更新本详档状态。

[M14 阶段详档](<_stage.md>) · [ADR-0013](<../../.decisions-files/0013-v3-architecture-and-oss-rebuild.md>)
