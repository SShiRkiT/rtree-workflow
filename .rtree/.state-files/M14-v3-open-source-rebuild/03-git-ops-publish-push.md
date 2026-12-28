# M14 03 · Git 两分支原语、安全纯净发布与一键推送

**状态：** `[x]` 已交付（自测通过）\
**波次 / 依赖：** Wave 2（依赖 [叶子 01](<01-core-models-policy-markdown.md>)、[叶子 02](<02-templates-skills-packaging.md>)；与 [叶子 04](<04-policy-gate-hooks.md>)、[叶子 05](<05-branch-close.md>)、[叶子 06](<06-skill-installer.md>) 并行）\
**决策依据：** [ADR-0013](<../../.decisions-files/0013-v3-architecture-and-oss-rebuild.md>)\
**回退基线：** `b22d1e71a2ef9d2bfcba963643fee10388b1d956`

## 唯一写入范围（Write Scope）

- `src/rtree_workflow/git_ops.py`
- 本详档 `.rtree/.state-files/M14-v3-open-source-rebuild/03-git-ops-publish-push.md`

## 交付规格与接口契约

1. **彻底清理历史包袱与私有耦合**
   - 删除 `ensure_local_model_exclude` 与 `LOCAL_EXCLUDE_CHANGE`（不再往 `.git/info/exclude` 写入 `/dsh-orchestrator-model.md`）。
   - 删除 `snapshot_to_workflow_branch`（v1 快照路径）。
   - 删除旧版 `archive_branch`（统一移至 `branch_archive.py` 的 `close_branch`）。
   - 删除 `release-base/*` 标签创建、校验与相关常量逻辑。
   - 检查所有 `subprocess.run` 调用，无输入时统一传 `stdin=subprocess.DEVNULL`（根治 Windows Python 3.14 `WinError 6`）。

2. **极简两分支初始化与接管（`init_v3_repo`）**
   - 签名：`init_v3_repo(root: Path, *, publish_branch: str | None = None, base_commit: str | None = None) -> dict[str, object]`。
   - **新建空仓**：以 `git init --template= -b rtree-workflow` 创建仓库，生成空根提交，同时创建 `<publish_branch>`（默认 `"main"`）与 `rtree-workflow`，`HEAD` 停留在 `rtree-workflow`。
   - **接管已有仓库**：
     - 若未指定 `publish_branch`，自动优先识别 `refs/heads/main` → `refs/heads/master` → 当前分支名（且不为 `rtree-workflow`）；
     - 校验接管基线历史中**不得含 `.rtree/`**（注意：既有仓库历史中原本存在的普通 `AGENTS.md` **允许存在**，不再误杀！仅拦截 `.rtree/` 或残留 `<!-- rtree-begin -->` 块）；
     - 基于基线提交建立 `rtree-workflow` 与 `<publish_branch>`（若尚不存在）；
     - **自动切换研发分支**：当工作区干净且当前不在 `rtree-workflow` 时，自动 `git checkout rtree-workflow`（工作区脏时返回明确提示但不强切丢改动）。
   - **本地解释器配置**：提供 `record_local_python(root: Path, executable: str | None = None) -> str`，写入 `git config --local rtree.python <sys.executable>` 供跨平台钩子优先定位当前环境。

3. **纯净发布增强（`publish_clean_tree`）**
   - 签名：`publish_clean_tree(root: Path, *, source: str | None = None, version: str | None = None, upstream_commit: str | None = None, strategy: str = "ff_only", dry_run: bool = False, message: str | None = None, allow_dirty: bool = False) -> dict[str, object]`。
   - **动态发布分支**：从 `rtree-workflow` 已提交清单读取 `publish_branch`（兼容 `main` / `master` / v2 迁移保留的 `repo-publish`）。
   - **脏工作区硬拦截（防漏发）**：
     - 正式发布与预演默认检查 `worktree_changes(root)`（排除 `.gitignore` 忽略项）；
     - 当存在未提交改动且 `allow_dirty=False` 时，**直接拒绝发布**（`ok: False`）并返回 `dirty_files` 清单，提示先 `git commit` 或显式传 `allow_dirty=True` / `--allow-dirty`。
   - **`AGENTS.md` 片段级剥离与 `.rtree/` 全量剥离**：
     - 在临时 Git 索引中先移除整棵 `.rtree/`；
     - 若来源提交含根目录 `AGENTS.md`，读取其正文调用 `_markdown.strip_rtree_block()`：
       - 返回 `None`（剥离后仅剩空白）→ 从临时索引删除 `AGENTS.md`（零 AI 痕迹）；
       - 返回非空净化文本 → 经 `git hash-object -w --stdin` 写入纯净 blob 并 `update-index --cacheinfo` 替换公开树中的 `AGENTS.md`。
     - 同步确保公开树审计（`audit.paths` / `audit.diff`）精确反映块剥离后的最终文件与 blob 哈希。
   - **公开树 Markdown 404 死链硬拦截**：
     - 读取投影公开树中所有 `.md` 文件正文（含净化后的 `AGENTS.md`），调用 `_markdown.public_broken_links(public_md_files, all_public_paths)`；
     - 发现任意指向已剥离路径（如 `.rtree/`、`deny_paths`、已省略 `AGENTS.md`）或不存在路径的相对链接时，写入 `audit.violations`（`scope: "public_dead_link"`）并硬拒绝发布。
   - **保留与精简项**：
     - 保留 M13 的 `message`、`pending_commits`、`message_warnings` 与 `Rtree-Source: <source_oid>` Trailer（消息内部词检查同步移除 `release-base/`）。
     - 传 `version="vX.Y.Z"` 时**仅在公开提交上打 `refs/tags/<version>`**，不再创建 `release-base/<version>`。
     - 当 `publish_policy.deny_paths` 为空时，在返回 `tips`（非阻断提示）中温和告知用户可按需配置排除内部文档路径。

4. **一键安全推送（`safe_push`）**
   - 签名：`safe_push(root: Path, *, remote: str = "origin", remote_branch: str | None = None, version: str | None = None, dry_run: bool = False) -> dict[str, object]`。
   - 校验 `<remote>` 已配置且 `<publish_branch>` 存在；确定远端目标分支（若未传 `remote_branch`：当 `publish_branch == "repo-publish"` 时默认映射 `"main"`，否则默认同名 `<publish_branch>`）。
   - 仅构造显式 refspec：`refs/heads/<publish_branch>:refs/heads/<remote_branch>`，传 `version` 时先校验该 Tag 确实指向 `<publish_branch>` 历史（绝非内部 `archive/*` Tag）再追加 `refs/tags/<version>:refs/tags/<version>`；**严禁使用 `--tags`**。
   - `dry_run=True` 时透传 `git push --dry-run`（或展示精确命令与待推送 refspec）而不修改远端。

5. **公开历史与树检查兼容块级 `AGENTS.md`**
   - 更新 `tree_contains_workflow_metadata` 与 `history_contains_workflow_metadata`：`.rtree` 仍为无条件禁项；根目录 `AGENTS.md` 仅在其包含 `<!-- rtree-begin -->` 块标记时视为工作流元数据泄露，普通用户 `AGENTS.md` 合法放行。

## 验收条件与命令

1. 模块内无任何 `/dsh-orchestrator-model.md`、`release-base/`、`snapshot_to_workflow_branch`、硬编码中文报错残留。
2. 在临时目录运行 Python 冒烟脚本验证：
   - 新仓 `init_v3_repo` 仅建 `main` + `rtree-workflow` 且 `HEAD` 在 `rtree-workflow`；
   - 含老 `AGENTS.md` 的旧仓接管成功且自动切至 `rtree-workflow`；
   - 脏工作区调用 `publish_clean_tree` 被拒绝，`allow_dirty=True` 可显式放行；
   - `AGENTS.md` 纯块整文件省略、混合文本仅剔除 rtree 块；
   - 公开 `README.md` 链接 `.rtree/STATE.md` 时发布被硬拦截；
   - 正式发布带 `version="v3.0.0"` 仅打 `v3.0.0` 且正文末行含 `Rtree-Source: <oid>`，不生成 `release-base/v3.0.0`；
   - 针对本地 bare 远端执行 `safe_push` 仅推送纯净分支与指定版本 Tag。
3. 回报改动摘要与自检输出，更新本详档状态。


## 交付证据与对外冻结接口清单

**交付状态：** `[x]` 已交付；以下公开签名与返回语义已冻结，Wave 3（`engine.py`）与 Wave 4（`cli.py`/`mcp_server.py`）可直接引用。

### 实改文件与自测证据

- 修改：`src/rtree_workflow/git_ops.py`（v3 重写，移除全部 v1/v2 遗留与 DSH 私有耦合）、本详档。未触碰任何写域外文件。
- 冒烟自测：`python -B .rtree/.scratch/.tmp/smoke_leaf03.py` → 输出 `ALL LEAF03 SMOKE ASSERTIONS PASSED`（退出码 0，临时脚本与检查脚本已删除）。
- 静态核验：`py_compile` 通过；源码中 CJK 命中 0，`/dsh-orchestrator-model.md`、`release-base`、`snapshot_to_workflow_branch`、`ensure_local_model_exclude`、`init_v2_repo`、`archive_branch(`、`LOCAL_EXCLUDE` 命中 0；导入仅含 `_files`/`_markdown`/`history_policy`/`models`/`policy` 与标准库，不导入 `policy_gate`/`branch_archive`/`engine`。
- 实测覆盖（临时 Git 仓库）：
  - 空仓 `init_v3_repo`：仅 `main` + `rtree-workflow`，`HEAD` 在 `rtree-workflow`，两分支同指空根提交；自定义 `publish_branch="trunk"` 生效；提交清单后可重跑识别清单声明的发布分支且幂等。
  - 接管旧仓：含普通 `AGENTS.md` 历史允许接管、原 `main` 提交保留、仅两条常驻分支并自动切至 `rtree-workflow`；`master`-only 与当前分支 `develop` 均正确识别；历史含 `.rtree/` 或 `AGENTS.md` 块标记时拒绝接管且不改引用；脏工作区接管成功但停在原分支并返回 `warning`，清理后重跑自动切换。
  - `record_local_python` 写入 `git config --local rtree.python`（绝对路径归一化为 POSIX 斜杠；命令名原样保存）。
  - `publish_clean_tree`：`dry_run` 可省略消息并返回 `pending_commits`/`message_warnings`/`tips`；正式发布缺消息与空白消息硬拒绝；脏工作区默认拒绝并返回排序后的 `dirty_files`（`.gitignore` 忽略项不计入），`allow_dirty=True` 放行并在 `warnings` 提示；纯块 `AGENTS.md` 整文件省略，混合文本仅剔除 rtree 块且 `audit.paths`/`audit.diff` 精确反映净化后文件与 blob；`README.md` 链接 `.rtree/STATE.md` 或已省略 `AGENTS.md` 时以 `scope: "public_dead_link"` 硬拒绝；`deny_paths` 违规硬拒绝且 `tips` 仅在 `deny_paths` 为空时出现；`history_baseline` 合法时写入 `audit.history_baseline`、非法时拒绝；`version="v3.0.0"` 仅创建 `refs/tags/v3.0.0`（无 `release-base/*`），正文末行含 `Rtree-Source: <source_oid>`；`hotfix/*` 来源可用、无关提交来源被拒；标签格式非法/已存在被拒。
  - `safe_push`：`dry_run=True` 透传 `git push --dry-run` 且远端不被修改；显式 refspec 仅 `refs/heads/<publish_branch>:refs/heads/<target>`（`repo-publish` 默认映射 `main`；显式 `remote_branch` 生效）并按需追加 `refs/tags/<version>:refs/tags/<version>`；裸远端最终仅含目标分支与版本 Tag，无 `rtree-workflow` 与多余引用；未配置远端、缺失/非法 Tag、Tag 未指向发布分支历史（如指向 `rtree-workflow` 提交）、发布分支尖端或历史含 `.rtree/` 或 `AGENTS.md` 块均被拒绝。
  - 元数据检查：`tree_contains_workflow_metadata`/`history_contains_workflow_metadata` 对 `.rtree` 无条件命中、对普通 `AGENTS.md`（含 `r2` 旧仓历史）放行、对含 `<!-- rtree-begin -->` 块的 `AGENTS.md` 命中（返回顺序 `AGENTS.md`, `.rtree`）；`projected_paths` 仅剔除 `.rtree/` 下路径。

### 冻结公开接口（`git_ops.py`）

- `init_v3_repo(root: Path, *, publish_branch: str | None = None, base_commit: str | None = None) -> dict[str, object]`：返回键 `ok/base_commit/workflow_commit/publish_commit/publish_branch/changed/switched/current_branch/warning`（失败附 `error`）；空仓建两分支并置 `HEAD=rtree-workflow`；接管优先按 `rtree-workflow` 已提交清单 `publish_branch`（若分支已存在）→ `main` → `master` → 当前分支（非 `rtree-workflow`）→ `repo-publish` → 默认 `main`；只创建缺失分支（既有分支保留不校验基线）；基线历史禁用 `.rtree/` 与 AGENTS 块；空基线创建空根提交并切 `HEAD`；工作区干净时 `git checkout --quiet rtree-workflow` 并置 `switched=True/changed=True`，脏时 `switched=False` 且 `warning` 给出手动切换指引。
- `record_local_python(root: Path, executable: str | None = None) -> str`：写 `git config --local rtree.python <value>` 并返回写入值；`executable=None` 用 `sys.executable`；绝对路径转 POSIX 斜杠；空值抛 `WorkflowError`。
- `publish_clean_tree(root: Path, *, source: str | None = None, version: str | None = None, upstream_commit: str | None = None, strategy: str = "ff_only", dry_run: bool = False, message: str | None = None, allow_dirty: bool = False) -> dict[str, object]`：返回键 `ok/source_commit/previous_publish/publish_commit/publish_branch/tree/parents/changed/tags/dry_run/audit/message/message_warnings/pending_commits/dirty_files/warnings/tips`（失败附 `error`，保留已填充的 `audit`/`dirty_files`/`tips` 等）。`audit` 键：`policy_commit/paths/file_count/diff{added,deleted,modified}/violations` 及可选 `history_baseline`；`violations` 项含 `path/rule/reason/scope`，`scope` 取值 `source`/`workspace_root`/`public_history`（附 `parent`）/`public_dead_link`，元数据违规另含 `kind: "metadata"`。发布分支由 `rtree-workflow` 已提交清单 `publish_branch` 动态决定；`tags` 仅含 `[version]`；`message` 为规范化后含 `Rtree-Source: <source_oid>` 的最终正文；`dirty_files` 为排序去重的相对路径 `list[str]`。
- `safe_push(root: Path, *, remote: str = "origin", remote_branch: str | None = None, version: str | None = None, dry_run: bool = False) -> dict[str, object]`：返回键 `ok/remote/remote_branch/publish_branch/refspecs/version/dry_run/pushed/output`（失败附 `error`）；仅构造显式 refspec（分支 + 可选版本 Tag），绝不使用 `--tags`/`--force`/`--all`；`repo-publish` 未显式指定时默认映射远端 `main`，否则默认同名；推送前校验远端已配置、发布分支存在、Tag 格式合法且指向发布分支历史、分支尖端与历史无工作流元数据；`dry_run=True` 运行 `git push --dry-run` 且 `pushed=False`。
- Manifest/分支辅助：`publish_branch_name(manifest: dict) -> str`（默认 `DEFAULT_PUBLISH_BRANCH`，拒绝非法分支名与 `rtree-workflow`）、`publish_ref(manifest: dict) -> str`、`publish_manifest(root: Path, workflow_oid: str) -> dict`（校验 v3 清单与发布分支）、`public_tip(root: Path, manifest: dict | None = None) -> str | None`（未传清单时读 `rtree-workflow` 已提交清单；缺失清单或分支返回 `None`）、`public_history_baseline(root: Path, manifest: dict, tip: str | None) -> str | None`（签名不变）。
- 审计与检查：`audit_tree(root: Path, manifest: dict, oid: str, *, historical_exemption: bool = False, project_tree: bool = False) -> list[dict]`、`audit_history(root: Path, manifest: dict, oid: str) -> list[dict]`、`metadata_violations(paths: Iterable[str]) -> list[dict]`、`projected_paths(paths: Iterable[str]) -> list[str]`（仅剔除 `.rtree` 根路径，保留公开 `AGENTS.md`）、`tree_contains_workflow_metadata(root: Path, rev: str) -> list[str]`、`history_contains_workflow_metadata(root: Path, rev_range: str) -> list[str]`（均要求完整历史；`.rtree` 无条件命中，根 `AGENTS.md` 仅含块标记时命中）。`project_tree=True` 时 `.rtree` 全量剥离、纯块 `AGENTS.md` 省略、净化后 `AGENTS.md` 纳入路径审计；`project_tree=False` 时额外产出根 `.rtree` 与泄露 `AGENTS.md` 的 `kind:"metadata"` 违规。
- Git/清单/钩子基础（保留原签名）：`git(root, *args, data=None) -> bytes`、`git_result(root, *args, data=None) -> CompletedProcess[bytes]`（无输入显式 `stdin=subprocess.DEVNULL`）、`ref_commit`、`current_branch`、`assert_git_root`、`find_ancestor_git_root`、`worktree_changes(root) -> list[dict[str, str]]`、`tree_entries(root, oid) -> dict[str, tuple[str, str, str]]`、`decode_manifest(data) -> dict`、`committed_manifest(root, commit) -> dict | None`、`get_private_backup_remotes(root) -> list[str]`、`hooks_directory(root, *, for_write=False) -> Path`、`hook_digests(root) -> dict[str, str]`、`plan_hooks(root, previous, *, upgrade=False) -> tuple[Path, dict[str, bytes]]`、`install_hooks(directory, changes) -> list[str]`。
- 已删除（Wave 3 旧调用需清理）：`ensure_local_model_exclude`、`LOCAL_EXCLUDE_RULE`、`LOCAL_EXCLUDE_CHANGE`、`snapshot_to_workflow_branch`、`archive_branch`、`init_v2_repo`、`init_main`、`ensure_workflow_branch`、`release-base/*` 全部常量与逻辑、`_legacy_template` 旧模板兼容；不再从 `.git/info/exclude` 写入任何 DSH 规则。

### 给下游 Wave 3/4 的衔接提醒

- `engine.py` 现有对 `PUBLISH_REF`/`PUBLISH_BRANCH` 与上述已删函数的调用需替换：发布分支请用 `git_ops.publish_branch_name(manifest)`/`publish_ref(manifest)`/`ref_commit(root, publish_ref(manifest))`，或直接 `git_ops.public_tip(root, manifest)`；`audit_tree`/`audit_history` 签名不变。
- 引擎 `rtree_publish` 门面：`publish_manifest(path, workflow)` 后调用 `publish_clean_tree(..., allow_dirty=allow_dirty)`；失败返回需保留 `audit`、`dirty_files`、`warnings`、`tips`、`message_warnings`、`pending_commits` 键供 CLI 展示。
- 引擎 `rtree_push` 门面：直接转发 `git_ops.safe_push(root, remote=remote, remote_branch=..., version=..., dry_run=...)` 并统一捕获 `WorkflowError`（返回字典已自带 `error`）；CLI 应展示 `refspecs`、`output` 与 `pushed`。MCP 不暴露 push。
- `init_v3_repo` 已幂等：既有两分支与已提交清单场景可重复调用不产生第三条常驻分支；`rtree_setup` 传 `no_hooks=False` 时调用 `git_ops.record_local_python(root)`。
- `plan_hooks` 不再兼容旧 Python 模板（`_legacy_template` 已删）；从 v2 升级请传入旧清单 `hooks_sha256` 且 `upgrade=True`，托管钩子通过哈希匹配替换。
- `publish_clean_tree` 仍保留对工作区根目录 `scan_root` 的 `workspace_root` 违规检查；清空 `deny_paths` 时的温和提示在 `result["tips"]`（非阻断）。

[M14 阶段详档](<_stage.md>) · [ADR-0013](<../../.decisions-files/0013-v3-architecture-and-oss-rebuild.md>)
