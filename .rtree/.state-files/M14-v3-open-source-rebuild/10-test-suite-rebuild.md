# M14 10 · 重建 30 秒安全与回归测试金字塔

**状态：** `[ ]` 待办\
**波次 / 依赖：** Wave 5（串行，依赖 Wave 4 全部完成：[叶子 08](<08-cli-and-mcp.md>)、[叶子 09](<09-docs-readme-and-integrations.md>)）\
**决策依据：** [ADR-0013](<../../.decisions-files/0013-v3-architecture-and-oss-rebuild.md>)\
**回退基线：** `b22d1e71a2ef9d2bfcba963643fee10388b1d956`

## 唯一写入范围（Write Scope）

- `tests/**`（清理旧 v1/v2 过时用例并重建分层测试套件）
- 本详档 `.rtree/.state-files/M14-v3-open-source-rebuild/10-test-suite-rebuild.md`

## 交付规格与测试分层

1. **清理过时历史测试**
   - 清理或替换不再适用的旧断言：v1 兼容、`rtree_snapshot`、`rtree_sync_check`、`rtree_plan`/`rtree_apply`/`rtree_upgrade`、`templates_sha256`、`examples/ci/`、`policy_gate ci`、`/dsh-orchestrator-model.md`、`release-base/*` 标签、`detector.py` 命令猜测与旧 `<150 tokens` 硬预算。
   - 审查现有 `tests/` 下全部 11 个测试文件，保留有价值的边界断言并重整为清晰分层结构，杜绝在测试内反复初始化臃肿临时仓库拖慢速度。

2. **第一层：毫秒级纯逻辑单测（零 Git 子进程）**
   - `tests/test_models_and_policy.py`：
     - v3 清单读写与非法 schema 报错；
     - 反转根目录卫生策略：仅拦 5 个核心混淆目录（`.scratch`、`.state-files`、`.decisions-files`、`.misc`、`.tmp`），放行 `.agents`、`node_modules`、`.venv`、`.vscode`、`.dsh-isolated`；验证 `exempt_root_entries` 精确豁免；
     - 路径策略匹配（默认 `deny_paths=[]`、自定义 `deny_paths`/`allow_paths`、`history_policy`）。
   - `tests/test_markdown_and_fold.py`：
     - `AGENTS.md` `<!-- rtree-begin -->` / `<!-- rtree-end -->` 块注入、幂等更新与剥离（纯块返回 `None` 省略文件，含用户外围文本时完整保留外围）；
     - 相对 Markdown 链接提取、公开树 404 断链检测（覆盖 `.rtree/`、被剥离 `AGENTS.md`、`deny_paths`、忽略代码围栏与外链）；
     - 跨平台大小写文件名冲突检测；
     - 严格显式状态解析（仅认 `[x]`/`[>]`/`[-]`/`[ ]`，拒绝自然语言猜测）与修复后的 ADR 状态解析顺序（`Accepted; superseded by` 判为 `superseded`）；
     - `fold_state_md` 折叠连续 `[x]` 阶段、保留最近 `keep_recent` 期与幂等性验证。
   - `tests/test_skill_installer.py`：
     - `canonical_skill_path()` 定位校验；
     - `claude`/`cursor`/`codex`/`gemini`/`all`、`project_root`、`custom_dir`、`dry_run`、`created`/`updated`/`unchanged` 幂等状态、恶意符号链接防护与非法目标报错。
   - `tests/test_templates_and_docs.py`：
     - 根目录 MIT `LICENSE` 存在且含标准正文；`examples/ci/` 已删除；
     - `templates/en/` 与 `templates/zh/` 必备文件齐全，含 `Do NOT load` 反面边界，无 DSH/CodeGraph 残留；
     - 唯一 `skills/rtree-workflow/SKILL.md` 为清晰英文且零旧工具/DSH 术语；
     - `README.md`、`README.zh-CN.md`、`docs/integrations/codegraph.md` 零公开树 404 死链、零内部黑话。

3. **第二层：Git、钩子与分支收尾定向集成测试（精简临时仓）**
   - `tests/test_git_publish_and_push.py`：
     - 两分支 `init_v3_repo`（空仓建 `main` + `rtree-workflow`；接管旧仓建 `rtree-workflow` 并自动切入，无三分支冲突）；
     - `publish` 脏工作区默认硬拦（`allow_dirty=True` 放行并附 `warnings`）、`AGENTS.md` 块级剥离、公开树 404 断链硬拒绝、语义化 `message` 必填与 `pending_commits`/`message_warnings`/`Rtree-Source` Trailer、绝不生成 `release-base/*` 标签、`history_baseline` 边界；
     - `safe_push` 的 `dry_run`、正常推送至裸远端、拒绝推送含工作流元数据的分支或未对齐引用。
   - `tests/test_policy_gate_hooks.py`：
     - 跨平台 POSIX 钩子脚本解析（不含 `python -I`，使用 `PYTHONSAFEPATH=1 -X utf8` 与 `git config rtree.python` 解析链）；
     - `pre-push` 对 `rtree.privateBackupRemote` 登记远端全放行（含 `feat/*` 与 `.rtree/`），对未登记公开远端严审并拒绝泄露且给出单行配置命令提示；
     - `pre-merge-commit` 拦截将 `rtree-workflow` 或含 `.rtree/` 提交并入 `publish_branch`；
     - 确认 `policy_gate ci` 入口已移除。
   - `tests/test_branch_close.py`：
     - 保护 `main`/`master`/`rtree-workflow`/`publish_branch` 不可关闭；
     - 放开前缀限制（验证 `chore/*`、`hotfix/*`、`docs/*`）；
     - `mode="merged"` 自动检验 `rtree-workflow` 祖先（免手填 `merge_commit`），默认不产 Tag，`keep_tag=True` 原子建 `refs/tags/archive/<branch>` 并删分支；未合入分支传 `merged` 被拒；
     - `mode="abandoned"` 必填 `reason`、先 `dry_run` 取 `confirm_token` 再 `confirmed=True` 原子创建 `refs/tags/archive/abandoned/<branch>/<tip_oid>` 并删分支。
   - `tests/test_setup_validate_and_migration.py`：
     - `rtree_setup` 新建 `en`/`zh` 仓与 `--no-hooks` 开关均通过 `rtree_validate`；
     - 接管含根目录 `.tmp/` 的项目首次返回 `needs_decision: True`，验证 `migrate` 与 `exempt` 两条路径均闭环；
     - 非破坏式 `AGENTS.md` 注入，绝不触碰已有 `CLAUDE.md`/`.cursorrules`/`GEMINI.md`；
     - 模拟 v2 清单仓执行 `rtree_setup` 无损迁移至 v3（默认保留 `repo-publish`、清空旧默认 `deny_paths`、移除 `templates_sha256`、刷新跨平台钩子，且支持 `--converge-publish-branch`）；
     - `rtree_validate` 硬错误与非阻塞提醒（通用代码未同步提醒、焦点去冗余、可折叠提醒）及 `rtree_state_fold` 端到端。

4. **第三层：CLI 与 4 工具 MCP 协议测试**
   - `tests/test_cli_and_mcp.py`：
     - `rtree` 与 `rtree-workflow` 主入口帮助文本、默认人类可读英文输出 vs `--json` 纯 JSON 输出、退出码 `0`/`1`/`2`；
     - 非 TTY 下冲突返回退出码 `2`、模拟交互输入处理冲突；
     - stdio JSON-RPC `initialize` + `tools/list` 精确验证 4 个工具（`rtree_inspect`、`rtree_validate`、`rtree_publish`、`rtree_close_branch`），均要求 `path`（缺省返回 `-32602` 指引），描述符总预算约 300–400 tokens，端到端 `tools/call` 冒烟；
     - `mcp-config.example.json` 合法且无 `codegraph`。

5. **Windows 稳定性与耗时门禁**
   - 所有子进程调用（含测试辅助）显式传 `stdin=subprocess.DEVNULL`，零 `WinError 6` 句柄异常；
   - 全量 `python -m pytest -q -p no:cacheprovider` 总耗时严格 `< 30s`。

## 验收条件与命令

1. 运行 `python -m pytest -q -p no:cacheprovider`，全部用例 100% 通过，总耗时 `< 30s`，无 `WinError 6`。
2. 确认无残留 `.pytest_cache` 或临时测试目录。
3. 回报测试文件清单、用例数、实测总耗时，更新本详档状态。

[M14 阶段详档](<_stage.md>) · [ADR-0013](<../../.decisions-files/0013-v3-architecture-and-oss-rebuild.md>)
