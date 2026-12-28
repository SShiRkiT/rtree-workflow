# M14 05 · 统一分支收尾 `close_branch`

**状态：** `[x]` 已交付（自测通过）\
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


## 交付证据与对外冻结接口清单

**交付状态：** `[x]` 已交付；以下公开签名与返回语义已冻结，Wave 3/4/5 可直接引用。

### 实改文件与自测证据

- 修改：`src/rtree_workflow/branch_archive.py`（完全重写为 v3 自包含实现，不导入 `git_ops`，内部 `_run_git` 封装全部 Git 调用，无输入 `subprocess.run` 显式传 `stdin=subprocess.DEVNULL`）、本详档。
- 冒烟自测：`.rtree/.scratch/.tmp/smoke_leaf05.py`（运行后已删除）→ `python -B` 输出 `ALL SMOKE ASSERTIONS PASSED 141`（退出码 0）；随后将携带 stdin 数据的 Git 调用改为 `subprocess.Popen` 的 `communicate`，使全部无输入 `subprocess.run` 均显式传 `stdin=subprocess.DEVNULL`，重跑精简冒烟输出 `POPUP RUNNER SMOKE PASS`（覆盖 merged 带/不带 Tag、abandoned 全流程与重试、`inspect_abandoned_archives`）；临时 Git 仓库创建在 `.rtree/.scratch/.tmp/leaf05-*` 并已清理。
- 实测覆盖：保护分支拒绝（`main`、`master`、`rtree-workflow`、清单 `publish_branch=repo-publish`）；非法分支名（`bad name`、`a..b`、`-x`、`foo.lock`、`@`、尾斜杠）、不存在分支、子目录与非 Git 目录拒绝；`chore/cleanup` 合入后 `mode="merged"` 预览（`tag: None`）与原子无 Tag 删除；`docs/x` `keep_tag=True` 预览不改引用、执行原子创建 `refs/tags/archive/docs/x` 指向旧尖端并删分支；同名旧 Tag 拒绝覆盖且分支保留（随后 `keep_tag=False` 仍可收尾且旧 Tag 不动）；未合入分支走 `merged` 被拒并提示 `abandoned`；worktree 检出的 `wt/foo` 在 merged/abandoned 两种模式均被拒。
- 实测覆盖（abandoned）：缺 `reason` 或空白拒绝；`feature/unmerged` 的 `dry_run=True` 返回 `ok: true, dry_run: true, needs_confirmation: true` 与 `confirm_token`/`archive_ref`/`tip_oid`/`base_oid`/`unique_commits`/`changed_files`；非 dry-run 且未确认返回 `ok: false, needs_confirmation: true` 附 `confirm_token` 与 `message`；错 token 拒绝且无副作用；正确 token 原子创建附注 Tag（`git cat-file tag` 校验 header 与 JSON 载荷、`git rev-parse <tag>^{commit}` 等于原尖端）并删分支、同 token 重试返回 `already_completed: true`；`superseded_by` 绑定 token 且写入载荷，错值拒绝；已合入分支误走 `abandoned` 拒绝并提示 `merged`；预览后 `rtree-workflow` 前进使旧 token 失效并保留分支，重新预览后成功；`archive_ref` 冲突拒绝并保留分支，清理冲突后原 token 仍可完成；`inspect_abandoned_archives` 合法归档 0 违规、畸形归档单独进 `errors`。
- 清单容错：`.rtree/.manifest.json` 经 `Manifest.from_dict` 解析；字段异常时仍尽力读取 `publish_branch`，文件缺失/非法 JSON 回退默认 `main`（自测 `MANIFEST FALLBACK PASS`）。
- 临时导入说明：与叶子 01 相同，自测使用命名空间包桩绕过尚未迁移的 `__init__.py`（其仍导出已删 v2 符号）；`branch_archive.py` 仅依赖 `models.py` 冻结接口，标准包导入待 Wave 3 重写 `__init__.py`/`engine.py` 后恢复。

### 冻结公开接口

- `branch_archive.close_branch(root: Path, *, branch: str, mode: Literal["merged", "abandoned"], reason: str | None = None, superseded_by: str | None = None, keep_tag: bool = False, dry_run: bool = False, confirmed: bool = False, confirm_token: str | None = None) -> dict[str, object]`：永不以异常向外逃逸（捕获 `OSError`/`ValueError`/`WorkflowError` 并返回 `ok: False` + `error` 英文文案；结果恒含 `ok, mode, branch, dry_run, executed, deleted`）。
- 保护集合冻结为 `{rtree-workflow, main, master, manifest publish_branch}`（清单容错回退 `main`）；任意其他经 `git check-ref-format refs/heads/<branch>` 校验的合法本地分支可关闭（含 `chore/*`、`docs/*`、`hotfix/*`、`wt/*` 及自定义名）。
- `mode="merged"` 返回值：`branch, mode="merged", tip_oid, workflow_oid, tag`（`keep_tag=False` 时为 `None`，否则 `refs/tags/archive/<branch>`）、`keep_tag, needs_confirmation: False, ok, dry_run, executed, deleted`；执行成功另含 `tag_oid`（保留 Tag 时等于原 `tip_oid`，否则 `None`）。预览不写入任何引用；执行使用单个 `git update-ref --stdin` 事务（`verify rtree-workflow <workflow_oid>` + 可选 `create refs/tags/archive/<branch> <tip_oid>` + `delete refs/heads/<branch> <tip_oid>`）。
- `mode="abandoned"` 计划与预览字段：`branch, mode="abandoned", tip_oid, base_oid, workflow_oid, unique_commit_count, unique_commits, changed_files, archive_ref`（`refs/tags/archive/abandoned/<branch>/<tip_oid>`）、`reason, superseded_by, confirm_token`。`dry_run=True` 额外 `ok: True, needs_confirmation: True`；`confirmed=False` 非 dry-run 额外 `ok: False, needs_confirmation: True, message`；确认执行成功额外 `archive_oid, executed: True, needs_confirmation: False, deleted: True, already_completed: False`；同 token 重试命中已归档 Tag 返回 `already_completed: True, executed: False, deleted: True`。
- `confirm_token` 定义：`sha256(JSON.dumps({"branch", "tip_oid", "workflow_oid", "reason", "superseded_by"}, sort_keys=True, ensure_ascii=True, separators=(",", ":")))` 的小写十六进制 64 位；`reason` 去首尾空白，`superseded_by` 去首尾空白（空串视为 `None`）。
- 附注 Tag 载荷冻结（`schema_version=1` 精确 11 字段）：`kind="rtree.branch-archive"`, `schema_version=1`, `status="abandoned"`, `branch`, `tip_oid`, `base_oid`, `workflow_oid`, `reason`, `superseded_by`, `created_at`（UTC ISO8601）, `plan_fingerprint`（等于 `confirm_token`）。Tag header 为 `object <tip_oid> / type commit / tag archive/abandoned/<branch>/<tip_oid> / tagger <ident>`，正文为排序键 JSON。
- 原子事务：`verify refs/heads/rtree-workflow <workflow_oid>` + `create <archive_ref> <tag_oid>` + `delete refs/heads/<branch> <tip_oid>`；任一失败不移动任何引用并保留原分支（仅在失败事务前可能产生悬挂 tag 对象）。
- `branch_archive.inspect_abandoned_archives(root: Path) -> dict[str, object]`：返回 `{"records": [...], "errors": [...], "warnings": [...], "info": [...]}`；仅枚举 `refs/tags/archive/abandoned/*`；逐条校验附注 Tag header、JSON 字段集、身份/版本/状态、branch/tip 与引用名一致、OID 为完整提交、reason/superseded_by 规范化、UTC 时间、`base_oid` 重算与 tip 未合入归档时 workflow；接受任意合法分支名（含含斜杠自定义分支与旧 `feat|fix|refactor`）；畸形引用单独写 `errors` 不抛异常；有效 record 在载荷字段外附 `archive_ref, archive_oid, format="annotated"`。
- 已移除旧 `abandon_branch`、`inspect_archives` 及 legacy 归档分类逻辑；模块 `__all__ = ["close_branch", "inspect_abandoned_archives"]`。

### 给下游 Wave 3/4/5 衔接提示

- `engine.rtree_close_branch` 直接转发上述签名并透传返回 dict；`needs_confirmation: True` 对应 CLI 退出码 `2`（`dry_run=True` 的 `ok: true` 与未确认的非 dry-run `ok: false` 均由该字段区分）。
- `validate` 可直接调用 `inspect_abandoned_archives(root)`，将其 `errors` 并入硬错误（无归档时为空）。
- 所有报错英文且不含中文；外部调用依赖 `models.Manifest`、`Manifest.from_dict`、`WORKFLOW_REF`、`ARCHIVE_TAG_PREFIX`、`MANIFEST_PATH` 冻结导出，无 `git_ops` 依赖。

[M14 阶段详档](<_stage.md>) · [ADR-0013](<../../.decisions-files/0013-v3-architecture-and-oss-rebuild.md>)
