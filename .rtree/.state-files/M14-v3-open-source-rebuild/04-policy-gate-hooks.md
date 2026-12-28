# M14 04 · 本地防手滑钩子门禁（删 CI 审计子系统）

**状态：** `[ ]` 待办\
**波次 / 依赖：** Wave 2（依赖 [叶子 01](<01-core-models-policy-markdown.md>)、[叶子 02](<02-templates-skills-packaging.md>)；与 [叶子 03](<03-git-ops-publish-push.md>)、[叶子 05](<05-branch-close.md>)、[叶子 06](<06-skill-installer.md>) 并行）\
**决策依据：** [ADR-0013](<../../.decisions-files/0013-v3-architecture-and-oss-rebuild.md>)\
**回退基线：** `b22d1e71a2ef9d2bfcba963643fee10388b1d956`

## 唯一写入范围（Write Scope）

- `src/rtree_workflow/policy_gate.py`
- 本详档 `.rtree/.state-files/M14-v3-open-source-rebuild/04-policy-gate-hooks.md`

## 交付规格与接口契约

1. **彻底移除企业级 CI 审计子系统**
   - 删除 CLI 子命令 `ci`、`_ci()`、`_CI_POLICY_ENV`、`_parse_policy` 脱敏参数 `redact`、以及全部仅服务于 CI 裸仓审计的死代码。
   - 仅保留两个本地钩子入口：`pre-merge-commit` 与 `pre-push`。

2. **简化并修正 `pre-push` 门禁**
   - **私有备份远端全放行：**
     - 读取 `git config --local --null --get-all rtree.privateBackupRemote`；
     - 只要推送目标 `remote_name` 或 `remote_url` 命中任意已登记值，**直接跳过内容审计并放行所有分支与 Tag**（包括 `rtree-workflow`、`feat/*`、`fix/*`、`archive/*` 等），彻底解决私有仓协作死锁。
   - **公开远端严格防手滑审计：**
     - 拦截目标引用名或来源引用名命中内部归档前缀（`refs/tags/archive/`、`refs/archive/`）及携带 `kind == "rtree.branch-archive"` 的附注 Tag 对象（删除 `release-base/` 遗留判断）。
     - 从本地 `refs/heads/rtree-workflow` 的已提交 `.rtree/.manifest.json` 读取策略（兼容 v2 与 v3 字段）。
     - 审计待推送提交尖端与引入历史：
       - 拦截 `.rtree/` 任意路径；
       - 拦截根目录 `AGENTS.md` 中残留 `<!-- rtree-begin -->` 块标记（普通用户公开 `AGENTS.md` 放行！）；
       - 拦截命中 `publish_policy.deny_paths`（且未被 `allow_paths` / `history_baseline` 豁免）的路径；
       - 拦截命中非豁免的 `workspace_hygiene.forbidden_root_entries` 根路径。
   - **友好英文报错与一键配置提示：**
     - 公开推送被拦时，输出清晰英文阻断原因（具体提交、违规路径/引用），并附加明确指引：
       - `If '<remote_name>' is a private backup remote, run: git config --local --add rtree.privateBackupRemote <remote_name>`
       - `To publish cleanly to a public remote, run: rtree publish && rtree push <remote_name>`

3. **更新 `pre-merge-commit` 门禁**
   - 动态识别当前受保护的公开目标分支：`manifest.publish_branch` 及 `main`、`master`、`release*`。
   - 当合并目标为上述公开分支时，拦截来源为 `rtree-workflow` 的合并，并拦截暂存树中含 `.rtree/` 或含 `<!-- rtree-begin -->` 的 `AGENTS.md`。
   - 合并发生在 `rtree-workflow` 或特性分支时正常放行。

4. **跨平台健壮性**
   - 所有 `subprocess.run` 均显式 `stdin=subprocess.DEVNULL`（读 `pre-push` 标准输入仅用 `sys.stdin.buffer`）。
   - 全量错误文案为简洁英文，无硬编码中文。

## 验收条件与命令

1. `python -m rtree_workflow.policy_gate --help` 仅暴露 `pre-merge-commit` 与 `pre-push`，不含 `ci`。
2. 自检验证：
   - 私有远端推送 `rtree-workflow`、`feat/demo` 与 `archive/abandoned/...` 全部放行（退出码 0）；
   - 未标记远端推送含 `.rtree/` 或含 `<!-- rtree-begin -->` 的 `AGENTS.md` 或 `archive/*` Tag 时硬拦截（退出码 1），且 stderr 含 `git config --local --add rtree.privateBackupRemote` 提示；
   - 未标记远端推送净化后仅含用户普通 `AGENTS.md` 的提交正常放行（退出码 0）；
   - `pre-merge-commit` 拦截 `rtree-workflow` 向 `main` 合并。
3. 回报改动摘要与自检结果，更新本详档状态。

[M14 阶段详档](<_stage.md>) · [ADR-0013](<../../.decisions-files/0013-v3-architecture-and-oss-rebuild.md>)
