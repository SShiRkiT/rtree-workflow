# M14 07 · 引擎编排（`setup` / `validate` / `state_fold` / 清理 v1）

**状态：** `[ ]` 待办\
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

[M14 阶段详档](<_stage.md>) · [ADR-0013](<../../.decisions-files/0013-v3-architecture-and-oss-rebuild.md>)
