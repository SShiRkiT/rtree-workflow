# M14 10 · 重建 30 秒安全与回归测试金字塔

**状态：** `[x]` 已完成（Wave 5 叶子 10）\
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


## 交付证据与测试清单

**交付状态：** `[x]` 已完成（Wave 5 叶子 10）。仅修改 `tests/**` 与本详档；未触碰 `src/**`、`templates/**`、`skills/**`、`README*`、`docs/**`、`pyproject.toml`、根 `AGENTS.md` 与母库其它 `.rtree/` 文件，未对母库执行任何 Git 写操作。

### 1. 清理与文件结构

- 删除 `tests/` 下全部 11 个旧测试文件及 `tests/__pycache__`（v1/v2 兼容、`rtree_snapshot`/`rtree_sync_check`/`rtree_plan`/`rtree_apply`/`rtree_upgrade`、`templates_sha256`、`examples/ci`、`policy_gate ci` 等过时断言不再保留）。
- 新建 `tests/helpers.py`（Git/CLI 子进程助手，显式 `stdin=subprocess.DEVNULL` 或 `input=`，统一 `timeout=20`）、`tests/conftest.py`（session 级 `clean_template_info` / `published_template` 模板仓 + 函数级 `copytree` 副本，避免重复初始化）与 9 个分层测试文件，共 **87** 个用例：

- `tests/test_branch_close.py`：2 用例
- `tests/test_cli_and_mcp.py`：6 用例
- `tests/test_git_publish_and_push.py`：3 用例
- `tests/test_markdown_and_fold.py`：33 用例
- `tests/test_models_and_policy.py`：23 用例
- `tests/test_policy_gate_hooks.py`：5 用例
- `tests/test_setup_validate_and_migration.py`：5 用例
- `tests/test_skill_installer.py`：6 用例
- `tests/test_templates_and_docs.py`：4 用例

### 2. 实测门禁

- 命令：`python -B -m pytest -q -p no:cacheprovider --durations=6`
- 结果末行：`87 passed in 29.85s`（全绿，无失败/跳过/xfail；无 `WinError 6`）。
- 运行后已确认无 `.pytest_cache` 与 `tests/__pycache__` 残留（`-p no:cacheprovider` + `-B`，并在收尾再次清理）。

### 3. 覆盖矩阵（对应交付规格第 1–5 节）

1. **清理过时历史测试**：旧 11 文件全部移除；有价值的纯逻辑边界保留在 `test_models_and_policy.py`、`test_markdown_and_fold.py`。
2. **第一层：毫秒级纯逻辑单测（零 Git 子进程）**
   - `test_models_and_policy.py`：v3 清单默认/往返/独立拷贝、非法 schema（版本、未知字段、deny/allow 路径、history_baseline、根卫生条目）报错、反转根目录卫生仅拦 5 个核心混淆目录并放行 `.agents`/`node_modules`/`.venv`/`.vscode`/`.dsh-isolated`、`exempt_root_entries` 精确豁免（含大小写折叠与扫描）、`deny_paths`/`allow_paths` 匹配与 `historical_exemption`、`checked_history_baseline` 边界、`detector` 状态判定且导出仅为 `detect_state`/`project_root`。
   - `test_markdown_and_fold.py`：块注入/幂等/剥离（纯块返回 `None`、外围文本与 CRLF 保留、嵌套/不匹配/裸标记报错）、相对链接与公开树 404 断链（`.rtree/`、被剥离 `AGENTS.md`、代码围栏/行内代码/注释/外链忽略）、大小写文件名冲突、严格显式状态解析、ADR 状态终端优先（`Accepted; superseded by` → `superseded`）、`fold_state_md` 连续阶段按 5 期分块/取消阶段分隔/焦点区不折叠/幂等/非法 `keep_recent`。
   - `test_skill_installer.py`：`canonical_skill_path()` 定位、`custom_dir` 的 `would_create → created → unchanged → would_update → updated`、`all`/`Claude, CURSOR`/`project_root` 组合、非法 target 零写入、symlink/junction 防护（替换 `is_redirect` 注入）、目标冲突拒绝、CLI `install-skills --dry-run --json`。
   - `test_templates_and_docs.py`：MIT `LICENSE` 与项目元数据、`examples/ci/` 已删、`templates/en|zh` 必备文件齐全且含 `Do NOT load`、模板零 DSH/CodeGraph/旧术语残留、唯一 `skills/rtree-workflow/SKILL.md` 英文无 CJK 且列四工具、README/README.zh-CN/docs 公开树零死链与零内部黑话。
3. **第二层：Git、钩子与分支收尾定向集成测试**
   - `test_git_publish_and_push.py`：`init_v3_repo` 新建（session 模板 setup 断言两分支与 `rtree-workflow` 检出）与接管（v2 迁移用例断言 `git.current_branch=rtree-workflow` 与分支拓扑）；`publish` 脏工作区硬拦、`allow_dirty=True` 放行并附 warnings、`pending_commits`/`message_warnings`/`Rtree-Source` Trailer、`history_baseline` 大写归一后记录入 audit、`release-base/*` 零标签、纯块 `AGENTS.md` 整文件剥离、混合 `AGENTS.md` 仅剥块（audit 保留 `AGENTS.md`）、公开树 404 断链（`.rtree/`）硬拒并列 `public_dead_link` 违规；`safe_push`：`dry_run` 标记与空远端、版本 Tag 显式 refspec 正常推送至裸远端、含工作流元数据分支被拒、未配置远端报错。
   - `test_policy_gate_hooks.py`：钩子模板 POSIX 可移植静态断言（`PYTHONSAFEPATH=1`、`-X utf8`、无 `python -I`、`rtree.python` 优先与 `python3/python` 回退、`-- "$@"` 透传）；安装字节与模板一致且记录 `rtree.python`；`pre-push` 私有备份远端全放行、未登记公开远端泄露拒绝并给出单行配置命令提示与 `rtree publish && rtree push` 建议；`pre-merge-commit` 拦截 `rtree-workflow` 并入发布分支与含 `.rtree/` 提交；`policy_gate ci` 入口移除（`invalid choice` 退出码 2）。
   - `test_branch_close.py`：`main`/`master`/`rtree-workflow`/`publish_branch` 受保护；`chore/*`、`hotfix/*`、`docs/*` 放开；merged 自动祖先检验、默认不产 Tag、`keep_tag=True` 建 `refs/tags/archive/<branch>` 并删分支；abandoned 必填 `reason`、`dry_run` 返回 `needs_confirmation`/`confirm_token`、`confirmed=True` 原子创建 annotated Tag（含 `plan_fingerprint` 等元数据）并删分支。
   - `test_setup_validate_and_migration.py`：`en`/`zh` 新仓与 `--no-hooks` 通过 validate（含中文模板与钩子禁用状态）；根目录 `.tmp/` 冲突首次 `needs_decision=True` 零写入，`migrate`/`exempt` 两路径闭环；`AGENTS.md` 非破坏注入且 `CLAUDE.md`/`.cursorrules`/`GEMINI.md`/`README.md` 原样保留、二次 setup 零变更；v2 清单仓无损迁移（保留 `repo-publish`、清空旧默认 `deny_paths`、移除 `templates_sha256` 等、`registered_root_entries` 转 `exempt_root_entries`、刷新钩子）与 `converge_publish_branch=True` 收敛到 `main`；validate 硬错误（阶段状态错配、ADR 未登记）与非阻塞提醒（通用代码未同步、焦点含已完成项、可折叠阶段）及 `rtree_state_fold` 端到端（dry_run 预览、写入、幂等）。
4. **第三层：CLI 与 4 工具 MCP 协议测试**
   - `test_cli_and_mcp.py`：`rtree` 入口帮助与退出码说明、`validate --diff` 已移除、子命令帮助（含 `--confirm-token`）；人类可读英文输出 vs `--json` 单文档、全局 `--json` 位置；退出码 0/1；非 TTY 冲突退出码 2 与伪 TTY 交互输入 `e` 闭环；stdio JSON-RPC `initialize` + `tools/list` 精确 4 工具与 inputSchema（四工具均 required `path`、`validate` 无 diff、publish strategy 枚举、close_branch 参数集合、描述总长 1200–1600 字符≈300–400 tokens）、缺 `path` 返回 `-32602` 与示例指引、`tools/call` 端到端 `rtree_close_branch` 冒烟、未知工具报错；Content-Length 帧与坏 JSON `-32700`；`mcp-config.example.json` 合法且无 `codegraph`。
5. **Windows 稳定性与耗时门禁**：所有子进程显式 `stdin=DEVNULL`/`input=` + `timeout=20`；实测总耗时 `29.85s`（<30s）。

### 4. 上游契约观察（未发现真实源码 bug，未改 `src/**`）

- `rtree_setup` 返回的 `files.create` 不含 `.rtree/.manifest.json`（清单由独立路径写入），测试按实际字段断言。
- STATE 阶段状态错配的校验文案为 `Stage status mismatch`（列表项与详档状态错配才是 `State mismatch`）；可折叠提醒中的阶段顺序按文档出现顺序输出，断言不依赖固定顺序。
- 非 Git（`LocalCodeNoGit`）场景 `rtree_setup` 不创建/不托管 `README.md`，`files.preserve` 为空列表。
- Windows 下 `git push` 会额外触发本地已安装的 `pre-push` 钩子（一次策略审计 Python 进程）；推送用例副本以空 `core.hooksPath` 隔离该开销，钩子策略与真实逻辑由 `test_policy_gate_hooks.py` 进程内覆盖（未改源码）。
- `publish` 在脏工作区/非法 `history_baseline` 等准入前失败时 `audit` 仅为 `{"violations": []}` 且不生成 tree，测试仅对失败结果已有字段断言。
- 工具函数 `parse_decision_status("Accepted; supersedes ADR-0001")` 仍判为 `superseded`（引擎另有 `_decision_status` 提示规则规避）；测试按详档断言 `Accepted; superseded by` → `superseded`。
