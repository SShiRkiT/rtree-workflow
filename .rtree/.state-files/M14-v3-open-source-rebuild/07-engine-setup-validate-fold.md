# M14 07 · 引擎编排（`setup` / `validate` / `state_fold` / 清理 v1）

**状态：** `[x]` 已交付（自测通过，2026-12-28）\
**波次 / 依赖：** Wave 3（串行，依赖 Wave 2 全部核心模块 [叶子 03](<03-git-ops-publish-push.md>)、[叶子 04](<04-policy-gate-hooks.md>)、[叶子 05](<05-branch-close.md>)）\
**决策依据：** [ADR-0013](<../../.decisions-files/0013-v3-architecture-and-oss-rebuild.md>)\
**回退基线：** `b22d1e71a2ef9d2bfcba963643fee10388b1d956`

## 唯一写入范围（Write Scope）

- `src/rtree_workflow/engine.py`
- `src/rtree_workflow/__init__.py`
- 本详档 `.rtree/.state-files/M14-v3-open-source-rebuild/07-engine-setup-validate-fold.md`

## 交付规格与接口契约

1. **彻底删减废弃入口与噪音逻辑**
   - 删除 `rtree_plan`、`rtree_apply`、`rtree_upgrade`、`rtree_snapshot`、`rtree_sync_check`、`migrate_to_v2`、`_V1_*` 哈希常量、模板 SHA256 指纹比对逻辑（`templates_sha256`）与硬编码 `src/`/`templates/`/`skills/` 目录猜文档逻辑。
   - `__init__.py` 精简为薄重导出（直接导出 `rtree_inspect`、`rtree_setup`、`rtree_validate`、`rtree_publish`、`rtree_push`、`rtree_close_branch`、`rtree_state_fold`、`install_skills`），删除冗余转发包装函数。

2. **`rtree_inspect(path)`（只读体检仪）**
   - 返回目标目录三态（`Empty` / `LocalCodeNoGit` / `GitRepo`）、Git 状态（当前分支、`rtree-workflow` 与 `publish_branch` 指向、祖先仓库检测 `ancestor_root`、脏文件数）、清单状态（`missing` / `v2_legacy` / `v3` / `invalid`）、钩子状态（`enabled` / `installed` / `drifted`）与根目录现存混淆目录列表。

3. **`rtree_setup(...)`（初始化 + 接管 + 钩子刷新 + 无损 v2→v3 迁移）**
   - 签名：
     ```python
     def rtree_setup(
         path: str | Path,
         *,
         lang: Literal["en", "zh"] = "en",
         dry_run: bool = False,
         init_git: bool = True,
         no_hooks: bool = False,
         publish_branch: str | None = None,
         root_resolutions: dict[str, Literal["migrate", "exempt"]] | None = None,
         converge_publish_branch: bool = False,
     ) -> _Result:
     ```
   - **智能混淆根目录协商（反转模型）：**
     - 探测根目录是否存在 `.scratch`、`.state-files`、`.decisions-files`、`.misc`、`.tmp` 且尚未在清单 `exempt_root_entries` 登记；
     - 若存在未决冲突且 `root_resolutions` 未覆盖，返回 `ok: False, needs_decision: True, root_conflicts: [...]`（每个冲突含目录名与可选操作 `["migrate", "exempt"]`），不写入任何文件；
     - 收到 `migrate` 时将目录无损移入 `.rtree/<name>`（冲突时安全报错不覆盖）；收到 `exempt` 时登记至 `workspace_hygiene.exempt_root_entries`。
   - **非破坏式 `AGENTS.md` 与零搬移外部规则：**
     - 使用 `_markdown.inject_rtree_block` 写入或更新 `<!-- rtree-begin/end -->` 块，绝不覆写既有 `AGENTS.md` 外围内容，绝不搬移 `CLAUDE.md`/`.cursorrules`/`GEMINI.md`。
     - 按 `lang` 渲染 `templates/<lang>/` 下缺失的 `.rtree/` 骨架文件（已存在的用户文档绝不覆盖）；仅在新建空仓且无 `README.md` 时渲染 `README.md.tpl`；写入 `.rtree/.scratch/.gitignore`。
   - **双分支与跨平台钩子：**
     - `init_git=True` 时调用 `git_ops.init_v3_repo`（建两分支、接管自动切至 `rtree-workflow`）；
     - `no_hooks=False` 时安装/刷新跨平台双钩子，并调用 `git_ops.record_local_python(root)` 将当前 `sys.executable` 写入 `.git/config`；`no_hooks=True` 时在清单记 `hooks_enabled: False` 且不装钩子。
   - **无损 v2 → v3 自动迁移：**
     - 识别现有 v2 清单：保留原 `publish_branch`（如 `repo-publish`，除非显式传 `converge_publish_branch=True` 且安全收敛至 `main`）；迁移 `publish_policy`（保留用户自定义的 `deny_paths` / `allow_paths` / `history_baseline`，若 `deny_paths` 完全等于旧默认 `["docs/zh/**", ".codegraph/**"]` 则清空为 `[]` 并给提示）；移除 `templates_sha256`、`migrated_rules`、`managed_agents`、`registered_root_entries`；将 `forbidden_root_entries` 更新为 5 个核心混淆目录并保留已有合法豁免；刷新跨平台钩子与 `rtree.python`。
   - 返回中若 `publish_policy.deny_paths` 为空，附带一条温和 `tips` 提醒用户可按需配置排除内部文档路径。

4. **`rtree_validate(path)`（去噪确定性门禁，无 `diff` 参数）**
   - 签名：`rtree_validate(path: str | Path) -> _Result`。
   - **硬错误（`errors`，导致 `ok: False`）：**
     1. 必备文件缺失（`AGENTS.md`、`.rtree/{OVERVIEW,CONTEXT,STATE,DECISION}.md`）；
     2. 行数超限（`AGENTS.md > 85`、`.rtree/STATE.md > 120`、`.rtree/DECISION.md > 100`）；
     3. `AGENTS.md` 与 `.rtree/`（排除 `.scratch/`）内 Markdown 断链与未替换模板占位符；
     4. 严格显式状态交叉核对（`STATE.md` vs `.state-files/`，仅认 `[x]`/`[>]`/`[-]`/`[ ]`）与修复后的 ADR 交叉核对（`DECISION.md` vs `.decisions-files/`）；
     5. `.rtree/` 跨平台大小写文件名冲突（`_markdown.case_folding_collisions`）；
     6. 根目录存在未豁免的混淆目录（`policy.scan_root`）；
     7. Git 拓扑与隔离错误：缺失 `rtree-workflow` 或 `publish_branch`、公开分支含 `.rtree/` 或残留 `<!-- rtree-begin -->` 块、`hooks_enabled=True` 时钩子缺失/漂移/无执行权限（报错中给出 `rtree setup` 修复命令）。
   - **非阻塞温和提醒（`warnings`）：**
     1. 工作区存在未提交改动（列出数量与前若干路径，提醒发布前提交）；
     2. 通用代码同步提醒：工作区存在任意非 `.rtree/` 文件改动且 `.rtree/` 无任何改动时，输出一条通用英文提醒（不挑目录名）；
     3. `STATE.md` 当前焦点去冗余提醒（焦点区残留 `[x]`/`[-]` 项）与可折叠已完成阶段提醒（提示运行 `rtree state fold`）。

5. **门面函数与 `rtree_state_fold`**
   - 统一导出 `rtree_publish`、`rtree_push`、`rtree_close_branch`（转发至 `git_ops` / `branch_archive` 并统一捕获 `WorkflowError` 返回标准结构）。
   - 新增 `rtree_state_fold(path: str | Path, *, keep_recent: int = 2, dry_run: bool = False) -> _Result`：读取 `.rtree/STATE.md`，调用 `_markdown.fold_state_md`，`dry_run=True` 返回折叠前后行数与被折叠阶段 ID，`dry_run=False` 原地写回。

## 验收条件与命令

1. `engine.py` 与 `__init__.py` 严格遵循 PEP 8、完整类型标注与全英文输出，无 v1/snapshot/DSH/CodeGraph/目录硬编码残留。
2. 临时目录冒烟验证：
   - `rtree_setup` 新建 `en` 与 `zh` 两套项目均 `rtree_validate` 返回 `ok: True`；
   - 含根目录 `.tmp/` 的旧仓 `rtree_setup` 首次返回 `needs_decision: True`，传入 `{"migrate"}` 与 `{"exempt"}` 两条分支均通过校验；
   - 模拟 v2 清单仓执行 `rtree_setup` 成功平滑升级为 v3；
   - `rtree_state_fold` 正确折叠超期 `[x]` 阶段且幂等。
3. 回报改动摘要与自检结果，更新本详档状态。

## 交付证据与对外冻结接口清单

**交付状态：** `[x]` 已交付；以下公开签名、参数默认值与返回字典结构已冻结，Wave 4（`cli.py` / `mcp_server.py` / `__main__.py`）与 Wave 5 测试可直接引用。

### 实改文件与自测证据

- 修改：`src/rtree_workflow/engine.py`（v3 全量重写，2258 行）、`src/rtree_workflow/__init__.py`（25 行薄重导出）、本详档。未触碰任何写域外文件。
- 自测：临时脚本 `.rtree/.scratch/.tmp/test_leaf07.py`（测完已删除）→ `ALL LEAF07 SELFTEST ASSERTIONS PASSED`；合并回归冒烟 `ALL FINAL SMOKE ASSERTIONS PASSED`；全部测试仓位于系统临时目录并在 `finally` 清理。
- 实测覆盖：
  - 新建空仓 `en` / `zh`：`rtree_setup` 成功，`rtree_validate` 返回 `ok: True, errors: []`；仅 `main` + `rtree-workflow` 两条分支、`HEAD=rtree-workflow`；`git config --local rtree.python` 已写入；双钩子已安装；`rtree_inspect` 报 `manifest.status=v3` / `hooks.status=installed` / `root_conflicts=[]`；空仓渲染 `README.md` 与全部 `.rtree/` 模板。
  - 接管旧仓：首次 `rtree_setup` 返回 `ok: False, needs_decision: True, root_conflicts=[{"name": ".tmp", "resolutions": ["migrate", "exempt"]}]`，`.tmp` / `AGENTS.md` / Git 状态零改动；传 `{"migrate"}` 后 `.tmp` 无损移入 `.rtree/.tmp`、`AGENTS.md` 用户前缀与段落保留且含 `<!-- rtree-begin/end -->` 块、`CLAUDE.md` 字节未变、非空仓不渲染 `README.md`、`HEAD` 切至 `rtree-workflow`、`rtree_validate` 通过；传 `{"exempt"}` 保留根 `.tmp`、写入 `workspace_hygiene.exempt_root_entries` 且 `rtree_validate` 通过；同仓 `.tmp=migrate` + `.misc=exempt` 混合通过。
  - v2 → v3 迁移：含 `git_model: "v2"`、`publish_branch: "repo-publish"`、`templates_sha256` / `migrated_rules` / `managed_agents` / `registered_root_entries` 与旧默认 `deny_paths` 的仓执行 `rtree_setup` 后：清单升为 `3.0.0` / `v3`、`publish_branch` 保留 `repo-publish`、旧默认 `deny_paths` 清空 `[]` 并附 `tips`、旧字段全部移除、`forbidden_root_entries` 归一为 5 个核心混淆目录、`registered_root_entries` 转存 `exempt_root_entries`、`AGENTS.md` 注入块、`rtree_validate` 通过。自定义 `deny_paths`（含母库 4 项 `["docs/zh/**", ".codegraph/**", ".deja/**", ".dsh-orchestrator/**"]` 形态）无损保留且无重置 tip；`converge_publish_branch=True` 在 `main` 既存且干净时安全收敛 `main`，`rtree_validate` 通过。
  - `rtree_publish(dry_run=True)`：未提交清单仓返回 `ok: False` + `error` + 完整冻结键集；提交初始化后返回 `ok: True, dry_run: True, publish_branch: "main", dirty_files: [], audit.violations: [], tags: []`，`tips` 提示空 `deny_paths`；正式 `rtree_publish(message=...)` 成功且不创建 `release-base/*` 或版本 Tag。
  - `rtree_close_branch`：分支 `feat/demo`（等于主线尖端）`mode="merged"` 返回 `ok: True, deleted: True` 并删除分支；保护分支 `main` 返回 `ok: False + error`。`rtree_push(root, "origin", dry_run=True)` 返回 `ok: True, refspecs: ["refs/heads/main:refs/heads/main"], pushed: False`；未配置远端返回 `ok: False + error`。
  - `rtree_state_fold`：`dry_run=True` 返回 `changed: True, written: False, folded_stages: ["M01", "M02"]` 且文件字节不变；实写缩行并写入 `(folded)` 摘要；重复执行返回 `changed: False` 幂等。
  - `no_hooks=True`：清单 `hooks_enabled: False`、不安装钩子、`rtree_validate` 通过、`rtree_inspect.hooks.status="disabled"`；`init_git=False`：不创建 `.git`、`rtree_validate` 通过（非 Git 仓仅 `info` 说明跳过 Git 拓扑与钩子检查）。
  - `dry_run=True` setup：`changed: False`，`files` / `changes` / `git` 计划齐全；`git status` 与清单字节不变；传入非法 `root_resolutions` 值返回 `ok: False + error`。
  - `rtree_validate` 负向与提醒：仅改根 `README.md` 输出通用同步提醒；`Current Focus` 残留 `- [x]` 项输出焦点去冗余 warning（均不阻断 `ok: True`）；详档状态冲突输出 `State mismatch` 硬错误；未登记 Accepted ADR 输出 `ADR is missing from DECISION.md` 硬错误，登记进 Active 表后消除；归档表状态冲突输出 `ADR status mismatch`。
  - 标准入口：`python -B -m rtree_workflow.policy_gate --help` 退出码 0；`import rtree_workflow` 解析到 `src/rtree_workflow/__init__.py`。
  - 母库只读核验：`rtree_validate('.')` 无状态 / ADR / 行数 / 大小写 / 根目录误报；`rtree_setup('.', lang='zh', dry_run=True)` 返回 `ok: True, dry_run: True, publish_branch: "repo-publish"`，保留 4 项自定义 `deny_paths`、计划更新 `AGENTS.md`、刷新双钩子、写入 v3 清单并创建 3 个缺失 v3 模板文件；执行前后 `git status --porcelain` 校验和一致（零写盘）。

### 冻结公开接口（`__init__.py` 包级导出）

`__all__ = ["WorkflowError", "install_skills", "rtree_close_branch", "rtree_inspect", "rtree_publish", "rtree_push", "rtree_setup", "rtree_state_fold", "rtree_validate"]`

- `WorkflowError`：`engine.py` 重导出 `models.WorkflowError`（同一异常类；下游 `except WorkflowError` 可一并捕获 `git_ops` / `policy_gate` / `branch_archive` / `skill_installer` 抛出的错误）。
- `install_skills`：直接重导出 `skill_installer.install_skills`（签名与返回结构见叶子 06）。

### 冻结公开接口（`engine.py`）

所有门面函数不向调用方抛出预期异常（捕获 `OSError / UnicodeError / ValueError / WorkflowError / shutil.Error`）：成功返回含 `ok: True` 的 dict，失败返回含 `ok: False` 与英文 `error` 的 dict。

```python
def rtree_inspect(path: str | Path) -> _Result
```

- 成功键：`ok=True, path, project_name, state ("Empty"|"LocalCodeNoGit"|"GitRepo"), git, manifest, hooks, root_conflicts, exempt_root_entries, branch_archives, warnings`。
- `git`：`repository, current_branch, head, workflow_branch, workflow_branch_exists, workflow_oid, publish_branch, publish_branch_exists, publish_oid, branches, dirty_count, dirty_files, ancestor_root, hooks_dir, hooks_sha256, private_backup_remotes`。
- `manifest`：`status ("missing"|"v2_legacy"|"v3"|"invalid"), path (".rtree/.manifest.json"), abs_path, data (原始 dict|None), error, legacy, lang`。
- `hooks`：`enabled, status ("disabled"|"installed"|"drifted"|"missing"), installed[], drifted[], missing[], not_executable[], directory, digests`。
- `root_conflicts`：`[{"name": ".tmp", "resolutions": ["migrate", "exempt"]}]`（仅列未豁免的现存 5 类混淆根目录）。
- `branch_archives`：`count, records[], errors[], warnings[], info[]`。
- 失败：`{"ok": False, "error": str}`。

```python
def rtree_setup(
    path: str | Path,
    *,
    lang: Literal["en", "zh"] = "en",
    dry_run: bool = False,
    init_git: bool = True,
    no_hooks: bool = False,
    publish_branch: str | None = None,
    root_resolutions: dict[str, Literal["migrate", "exempt"]] | None = None,
    converge_publish_branch: bool = False,
) -> _Result
```

- 未决混淆根目录（零写盘）：`ok=False, needs_decision=True, path, state, root_conflicts:[{"name", "resolutions":["migrate","exempt"]}], required_resolutions:[name...], message`（CLI 退出码 2 依据 `needs_decision=True`）。
- 成功键（dry-run 与否同构）：`ok=True, needs_decision=False, path, state (setup 前状态), lang, dry_run, changed (仅真实写盘为 True), changes:[str], files:{"create":[], "update":[], "preserve":[]}, root_actions:[{"name", "action":"migrate"|"exempt", "target": ".rtree/<name>"|None}], exempt_root_entries:[str], publish_branch, git, hooks:{"enabled", "installed", "status", "python", "directory"}, manifest:{"status" (setup 前状态), "migrated_from_v2", "path", "changed", "data" (新 v3 dict)}, warnings:[str], tips:[str]`。
- `dry_run=True` 附加计划：`git = {"dry_run": True, "init_git", "state", "publish_branch", "current_branch", "would_initialize", "would_create_branches", "would_switch_to_workflow"}`；`hooks` 含 `"planned":[hook names], "installed": []`；`changed=False`，`files` / `changes` 为将执行项。
- 真实执行 `git`：`init_git=True` 时透传 `git_ops.init_v3_repo` 返回（`ok/base_commit/workflow_commit/publish_commit/publish_branch/changed/switched/current_branch/warning`，失败另附 `error`）；`init_git=False` 时 `{"ok": True, "init_git": False, "base_commit", "workflow_commit", "publish_commit", "publish_branch", "changed": False, "switched": False, "current_branch", "warning": None}`。
- 失败：`ok=False, needs_decision=False, path, dry_run, error`（Git 失败另附 `git`）；包装层异常兜底 `{"ok": False, "dry_run", "error"}`。
- 语义要点：新仓仅 `Empty` 且无 `README.md` 时渲染 `README.md.tpl`；已有 `.rtree/*.md` 与 `README.md` 默认保留；`AGENTS.md` 用 `inject_rtree_block` 原位更新或尾部追加，不改写块外用户文本；`no_hooks=True` 时不安装钩子并写 `hooks_enabled=False`；`init_git=False` 且非 Git 仓时 `hooks_enabled=False`；损坏清单报错不改写；v3 重跑保留既有 `publish_policy`（含自定义 `deny_paths`/`allow_paths`/`history_baseline`）与额外 `forbidden_root_entries`；对已有 `zh` v3 仓重跑刷新钩子/清单须显式传 `lang="zh"`（否则 `manifest.lang` 与 `AGENTS.md` 块模板切换为 en，已有 `.rtree/*.md` 不覆盖）。

```python
def rtree_validate(path: str | Path) -> _Result
```

- 键：`ok, path, state, errors:[str], warnings:[str], info:[str], violations:[{"path", "rule", "reason"}], metrics:{"line_counts", "line_limits", "markdown_files", "hooks_sha256"}, manifest:{"status", "path", "error"}, git:{"repository", "current_branch", "workflow_branch_exists", "publish_branch", "publish_branch_exists", "dirty_count"}, hooks:_hook_report, archives:{"count", "errors", "warnings"}`；失败时附 `error = "; ".join(errors)`。
- 硬错误（`errors`）：(1) 必备文件缺失；(2) `AGENTS.md > 85` / `.rtree/STATE.md > 120` / `.rtree/DECISION.md > 100` 行数超限；(3) `AGENTS.md` 与 `.rtree/**`（排除 `.scratch/`）Markdown 断链与双花括号未替换模板占位符（含非 UTF-8）；(4) `STATE.md` 显式 `[x]/[>]/[-]/[ ]` 状态与 `.state-files/` 详档（含三级阶段标题 vs `_stage.md`）冲突、`DECISION.md` 与 `.decisions-files/` 编号/文件名/状态冲突及已采纳/被替代/废弃/回滚 ADR 未登记；(5) `.rtree/` 大小写文件名冲突；(6) 未豁免混淆根目录；(7) 清单缺失/非 v3（含 v2 遗留）/无效、`rtree-workflow` 或 `publish_branch` 缺失、公开分支尖端/历史含 `.rtree/` 或 `AGENTS.md` 块、`hooks_enabled=True` 时钩子缺失/漂移/无执行权限、废弃归档 Tag 损坏（并入 `inspect_abandoned_archives.errors`）。
- 非阻塞 `warnings`：存在未提交改动（数量 + 前 5 路径）；仅非 `.rtree/` 改动且 `.rtree/` 无改动时的通用同步提醒（不挑目录名）；`Current Focus` / `当前研发焦点` 区残留显式 `[x]` / `[-]` 项；可折叠已完成阶段提示运行 `rtree state fold`。
- 非 Git 目录：跳过 Git 拓扑/钩子/改动检查并写入 `info`；`hooks_enabled=False` 清单接受钩子不安装/不检查。

```python
def rtree_publish(
    path: str | Path,
    *,
    message: str | None = None,
    source: str | None = None,
    version: str | None = None,
    upstream_commit: str | None = None,
    strategy: str = "ff_only",
    allow_dirty: bool = False,
    dry_run: bool = False,
) -> _Result
```

- 转发 `git_ops.publish_clean_tree(root, source=..., version=..., upstream_commit=..., strategy=..., dry_run=..., message=..., allow_dirty=...)`，透传完整返回键：`ok/source_commit/previous_publish/publish_commit/publish_branch/tree/parents/changed/tags/dry_run/audit/message/message_warnings/pending_commits/dirty_files/warnings/tips`（失败保留 `audit` / `dirty_files` / `warnings` / `tips` / `message_warnings` / `pending_commits` 并附 `error`）。门面层失败（`project_root` 失败或非字符串参数）返回同构键集 + `error`。正式发布 `dry_run=False` 必填 `message`；预演可省略；`pending_commits` 仅当上次发布提交正文含 `Rtree-Source` Trailer 时非空，首次发布前为 `[]` 属正常。

```python
def rtree_push(
    path: str | Path,
    remote: str = "origin",
    *,
    remote_branch: str | None = None,
    version: str | None = None,
    dry_run: bool = False,
) -> _Result
```

- 转发 `git_ops.safe_push(root, remote=remote, remote_branch=..., version=..., dry_run=...)`，透传 `ok/remote/remote_branch/publish_branch/refspecs/version/dry_run/pushed/output`（失败附 `error`）；门面失败返回同构键集 + `error`。

```python
def rtree_close_branch(
    path: str | Path,
    *,
    branch: str,
    mode: Literal["merged", "abandoned"],
    reason: str | None = None,
    superseded_by: str | None = None,
    keep_tag: bool = False,
    dry_run: bool = False,
    confirmed: bool = False,
    confirm_token: str | None = None,
) -> _Result
```

- 转发 `branch_archive.close_branch` 并透传返回 dict；恒含 `ok, mode, branch, dry_run, executed, deleted`；`abandoned` 预览与未确认返回含 `needs_confirmation: True`（CLI 退出码 2 依据）；门面失败附 `error`。

```python
def rtree_state_fold(
    path: str | Path,
    *,
    keep_recent: int = 2,
    dry_run: bool = False,
) -> _Result
```

- 成功：`ok=True, path, file=".rtree/STATE.md", dry_run, changed, written, folded_stages:[stage ids], lines_before, lines_after`；`dry_run=True` 恒 `written=False`。失败：`{"ok": False, "dry_run", "error"}`（`STATE.md` 缺失、非 UTF-8 或 `keep_recent` 非法）。

### 给 Wave 4 / Wave 5 / Wave 6 衔接提醒

- **CLI（叶子 08）：** `rtree setup` 遇 `needs_decision=True` 退出码 2；TTY 交互时逐项询问 `root_conflicts` 后以 `root_resolutions` 重跑；`--migrate-root NAME` / `--exempt-root NAME` 映射同一参数；`--no-git` 对应 `init_git=False`；`--converge-publish-branch` 直传。`rtree validate` 无 `--diff`，展示 `errors` / `warnings` / `info`，退出码仅看 `ok`。`rtree push <remote>` 调 `rtree_push(path, remote=...)`。`rtree branch close` 转发 `rtree_close_branch`，`needs_confirmation=True` 退出码 2。`rtree state fold --keep-recent --dry-run` 直传。
- **MCP（叶子 08）：** 4 工具 `rtree_inspect(path)` / `rtree_validate(path)` / `rtree_publish(path, ...)` / `rtree_close_branch(path, ...)` 与上述精确签名对齐且 `path` 必填；`rtree_publish` 参数为 `message` / `source` / `version` / `upstream_commit` / `strategy` / `allow_dirty` / `dry_run`。
- **测试（叶子 10）：** 创建尚未 `git init` 的空目录测试“新建空仓”时，务必放在系统临时目录或母库之外；不要放在母库内部——`git_ops._discover_git_dir` 会向上发现母库 `.git`，把空目录误判为既有仓库并让 `init_v3_repo` 拒绝非根目录。
- **母库自举（叶子 11）：** 当前母库只读 `rtree_validate('.')` 有 47 条错误：1 条 v2 清单待迁移、2 条旧钩子漂移（`rtree setup` 自动刷新）、44 条历史断链（指向叶子 02 已删除的 `skills/rtree-init/SKILL.md`、`templates/root/**`、`templates/.rtree/**`、`examples/ci/**` 以及 `.rtree/.misc/.skill/rtree-workflow/SKILL.md`），分布于 `AGENTS.md`、`.rtree/OVERVIEW.md`、旧 ADR（0002/0005/0006）与 `.rtree/.state-files/M01–M11` 旧详档；除清理 `.rtree/.misc/.skill/` 与改写 `AGENTS.md`/`OVERVIEW.md` 外，历史 ADR 与旧详档中的断链须在自举/文档收口时一并处理（改写或明确剥离）才能达成终验 `ok: True, errors: []`。`rtree_setup('.', lang='zh', dry_run=True)` 已核验零写盘、保留 `publish_branch: repo-publish` 与 4 项自定义 `deny_paths`；实跑会额外创建 3 个缺失 v3 模板文件（`.rtree/.decisions-files/0000-adr-template.md`、`.rtree/.state-files/M01-foundation/{_stage,01-feature-template}.md`），如母库不需要示例模板可在自举后移除。
- **警告基线：** 母库当前 `rtree_validate` 仅 2 条非阻塞 warning（未提交改动、`STATE.md` 可折叠 M06–M12 提示运行 `rtree state fold`）；焦点去冗余与折叠提醒在全部新仓 / 迁移仓均只作 warning，不阻断 `ok: True`。

[M14 阶段详档](<_stage.md>) · [ADR-0013](<../../.decisions-files/0013-v3-architecture-and-oss-rebuild.md>)
