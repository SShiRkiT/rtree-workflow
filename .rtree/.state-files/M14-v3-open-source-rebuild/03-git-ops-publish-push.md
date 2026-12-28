# M14 03 · Git 两分支原语、安全纯净发布与一键推送

**状态：** `[ ]` 待办\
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

[M14 阶段详档](<_stage.md>) · [ADR-0013](<../../.decisions-files/0013-v3-architecture-and-oss-rebuild.md>)
