# M14 04 · 本地防手滑钩子门禁（删 CI 审计子系统）

**状态：** `[x]` 已完成\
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

## 交付证据与实现摘要

**交付状态：** `[x]` 已交付

### 实改文件与自测证据

- 修改：`src/rtree_workflow/policy_gate.py`（557 → 865 行重构，英文 docstring/报错，PEP 8）、本详档。
- 自测脚本：`.rtree/.scratch/.tmp/pg_driver.py`（命名空间包桩绕过未迁移的 `__init__.py`）与 `.rtree/.scratch/.tmp/test_policy_gate_leaf04.py`；运行 `python -X utf8 .rtree/.scratch/.tmp/test_policy_gate_leaf04.py` → 输出 `ALL 46 SELF-TEST ASSERTIONS PASSED`（退出码 0，临时脚本测完已删除）。
- 实测覆盖（真实临时 Git 仓库 + 真实 `git push` / `git merge` 钩子脚本）：
  - CLI：`--help` 仅列 `pre-merge-commit` / `pre-push` 且不含 `ci`；`ci` 返回非零（argparse `invalid choice`）。
  - `pre-push` 私有放行：`rtree.privateBackupRemote` 按 remote 名或 URL 命中后，推送 `feat/demo`、`refs/heads/rtree-workflow`、`refs/tags/archive/abandoned/...` 全部退出 0；真实 `git push` 私有远端成功。
  - `pre-push` 公开拦截：未登记远端推送含 `.rtree/` 提交、`refs/heads/rtree-workflow`、`refs/tags/archive/abandoned/...`、伪装 tag 名指向 `rtree.branch-archive` 附注 Tag、含 `<!-- rtree-begin -->` 的 `AGENTS.md` 均退出 1，stderr 含具体提交/路径/引用与 `git config --local --add rtree.privateBackupRemote origin`、`rtree publish && rtree push origin` 指引；畸形 stdin 行被拒。
  - `pre-push` 公开放行：普通用户公开 `AGENTS.md` + README 的干净 `main` 新分支推送退出 0；已有 main 更新、远端分支删除（含 rtree-workflow 远端引用删除）不误报；真实 `git push` 干净 main 成功、脏 feat 被拦。
  - `deny_paths` 与历史基线：manifest `deny_paths: ["docs/zh/**"]` 下，被推尖端含违规路径退出 1；`remote_sha` 全零的新分支以本地 `main` 公开历史为基线时，仅旧提交含历史违规退出 0；已有远端分支以祖先为基线更新干净提交退出 0。
  - `pre-merge-commit`：真实 `git merge` 在 `main` 合并含 `.rtree/` 的 `feat/demo` 或 `rtree-workflow` 均被拒且 main 不变；`main` 合并干净 `hotfix` 分支通过；`rtree-workflow` 上合并特性分支通过；v2 清单 `publish_branch: "repo-publish"` 上合并 `rtree-workflow` 被拒。
  - v2/v3 清单兼容：库存 v2 字段（`git_model: "v2"`、`registered_root_entries`、`deny_paths`）归一化为 v3 后通过 `validate_manifest`，干净公开推送与受保护分支判定均生效。

### CLI 行为摘要（验收对应）

- `python -X utf8 -m rtree_workflow.policy_gate --help`：仅 `pre-merge-commit` 与 `pre-push`；`ci` 已彻底删除（`_ci`、`_CI_POLICY_ENV`、`_parse_policy(redact)`、`release-base` 判断均无残留）。
- `pre-push -- <remote_name> <remote_url>`：先执行 `git config --local --null --get-all rtree.privateBackupRemote`，命中 remote 名或 URL 立即退出 0（不读 stdin、不要求完整历史）；否则用 `sys.stdin.read()` 解析 `local_ref local_sha remote_ref remote_sha`，跳过 `local_sha` 全零的删除行。入口自动剥离子命令后的 `--` 分隔符。
- 公开审计流程：拦截来源/目标引用名命中 `refs/heads/rtree-workflow`（及清单 `branch`）、`refs/tags/archive/`、`refs/archive/` → 检查原始对象及嵌套附注 Tag 链的 `kind == "rtree.branch-archive"` 标记（含损坏 JSON 正则兜底）→ 解析提交 → 审计提交树与历史。每棵提交树检查：`.rtree` 根（大小写折叠）任意路径、根 `AGENTS.md` 的 `_markdown.has_rtree_block` 残留、`policy.audit_paths` 的 `deny_paths`/`allow_paths` 与 `workspace_hygiene.forbidden_root_entries`（历史豁免只跳过 deny/allow）。
- 基线：已有远端分支取 `remote_sha` 对应提交（须为推送尖端祖先，否则按全量）；`remote_sha` 全零的新引用取 `refs/remotes/<remote>/<publish_branch>`，若无则 `refs/heads/<publish_branch>` 作为公开历史基线；`publish_policy.history_baseline` 经 `history_policy.checked_history_baseline` 校验；被推尖端始终全量审计。
- 策略来源：本地 `refs/heads/rtree-workflow` 已提交的 `.rtree/.manifest.json`（普通 blob），v2 清单自动归一化（补齐 5 个核心混淆根目录、忽略 `registered_root_entries`）后校验。
- 失败输出（stderr，退出码 1）：
  - `Push blocked: ...` + `If '<remote>' is a private backup remote, run: git config --local --add rtree.privateBackupRemote <remote>` + `To publish cleanly to a public remote, run: rtree publish && rtree push <remote>`。
  - `Merge blocked: ...` + `To update the public branch with clean commits, run: rtree publish`。
- `pre-merge-commit`：当前分支为清单 `publish_branch` 或 `main`/`master`/`release*` 时启用；从 `MERGE_HEAD`（缺失时回退 `GIT_REFLOG_ACTION` 的 `merge`/`pull` 解析）确认来源，拒绝 `rtree-workflow`（含清单 `branch`）尖端及来源树含 `.rtree/`，再审计暂存区（`ls-files --cached` + 阶段 0 `AGENTS.md` blob）；其他分支合并直接放行。
- Git 调用解耦：模块内 `_run_git(root, args, *, input_text=None, missing_ok=False)` 使用可信 PATH 中的 Git、`-c core.fsmonitor=false`、`GIT_NO_REPLACE_OBJECTS=1`/`GIT_NO_LAZY_FETCH=1`/`GIT_OPTIONAL_LOCKS=0`/`LC_ALL=C`；无输入时 `stdin=subprocess.DEVNULL`，有输入时用 `input=`；不导入 `git_ops`。
- 验证环境说明：当前写域外 `src/rtree_workflow/__init__.py` 仍导入已删除的旧 API，标准 `python -m rtree_workflow.policy_gate` 需待 Wave 3 迁移 `__init__.py` 后恢复；本叶子通过命名空间包桩调用 `main(argv)` 以及真实 `git push`/`git merge` 钩子脚本完成实测（两道钩子调用形态分别为 `pre-push -- "$@"` 与 `pre-merge-commit`，与 `templates/git/hooks/` 一致）。

[M14 阶段详档](<_stage.md>) · [ADR-0013](<../../.decisions-files/0013-v3-architecture-and-oss-rebuild.md>)
