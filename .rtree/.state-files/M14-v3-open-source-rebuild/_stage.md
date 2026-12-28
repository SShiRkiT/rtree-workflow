# M14 · v3.0.0 架构精简与开源通用化重构

**状态：** `[x]` 已完成（Wave 1–6 叶子 01–11 已实施验收；母库 v2→v3 自举、规范文档与 ADR 状态同步、4 项终验门禁全部通过；叶子 12 保持用户门禁待指令）。\
**阶段目标：** 按 [ADR-0013](<../../.decisions-files/0013-v3-architecture-and-oss-rebuild.md>) 完成 v3.0.0 全面重构：CLI 优先 + 4 工具 MCP、两分支极简发布与一键推送、跨平台本地防手滑钩子、反转根目录卫生、去 DSH 化与多宿主 Skill 分发、双语模板、30 秒内测试金字塔重建，并在母库完成自举终验。\
**决策依据：** [ADR-0013](<../../.decisions-files/0013-v3-architecture-and-oss-rebuild.md>)。\
**回退基线：** `b22d1e71a2ef9d2bfcba963643fee10388b1d956`（`rtree-workflow` HEAD，v2.4.0）。

## 波次并行拓扑（严控零写域重叠，峰值并发 4）

```text
Wave 1 (2 并行):  01-核心契约与策略  ||  02-双语模板/Skill/钩子/发包
                        \                    /
Wave 2 (4 并行):  03-Git发布与推送 || 04-钩子门禁 || 05-统一分支收尾 || 06-多宿主Skill安装器
                        \                |              /                 /
Wave 3 (1 串行):                 07-引擎编排(setup/validate/fold)        /
                                        /            \                  /
Wave 4 (2 并行):               08-CLI与4工具MCP   ||  09-双语README与扩展文档
                                        \            /
Wave 5 (1 串行):                 10-重建30秒安全与回归测试套件
                                              |
Wave 6 (1 串行):                 11-母库自举升级与v3.0.0终验
                                              | (需用户验收确认后再触发)
Deferred (用户门禁):             12-本机其余9个存量v2仓库升级
```

## 派工树总表

| 波次 | 叶子 | 核心职责 | 依赖 | 状态 |
| --- | --- | --- | --- | --- |
| Wave 1 | [01 核心契约、策略与 Markdown](<01-core-models-policy-markdown.md>) | v3 清单 Schema、反转卫生策略、块剥离/死链/大小写/折叠算法、精简 `detector.py` | 无 | `[x]` |
| Wave 1 | [02 双语模板、单一 Skill、钩子与发包](<02-templates-skills-packaging.md>) | MIT `LICENSE`、`pyproject.toml`、`en`/`zh` 模板、单一英文 Skill、跨平台钩子、删 `examples/ci/` | 无 | `[x]` |
| Wave 2 | [03 Git 两分支、纯净发布与安全推送](<03-git-ops-publish-push.md>) | 两分支 `init_v3_repo`、脏工作区门禁、`AGENTS.md` 块剥离、公开树 404 拦截、`safe_push`、删 `release-base/*` | 01, 02 | `[x]` |
| Wave 2 | [04 本地钩子门禁（删 CI 子系统）](<04-policy-gate-hooks.md>) | 私有远端全放行、公开远端防手滑审计与一键配置提示、删 `policy_gate ci` | 01, 02 | `[x]` |
| Wave 2 | [05 统一分支收尾 close_branch](<05-branch-close.md>) | 合并 `archive`/`abandon`、放开分支前缀、`merged` 自动校验祖先、`abandoned` 原子留底 | 01 | `[x]` |
| Wave 2 | [06 多宿主 Skill 安装器](<06-skill-installer.md>) | `skill_installer.py` 支持 Claude/Cursor/Codex/Gemini/`--dir` 全局与项目级安装 | 02 | `[x]` |
| Wave 3 | [07 引擎编排 setup / validate / fold](<07-engine-setup-validate-fold.md>) | 合并 `setup`（含 v2→v3 迁移与混淆目录协商）、去噪 `validate`、`state_fold`、删 v1/snapshot | 03, 04, 05 | `[x]` |
| Wave 4 | [08 CLI 与 4 工具 MCP 入口](<08-cli-and-mcp.md>) | `rtree` 短命令与人话输出、交互式冲突处理、4 工具自解释英文 MCP、去 CodeGraph 示例配置 | 06, 07 | `[x]` |
| Wave 4 | [09 双语 README 与可选集成文档](<09-docs-readme-and-integrations.md>) | 英文 `README.md`（含 AI 一键安装提示词）+ `README.zh-CN.md` + `docs/integrations/codegraph.md`，零死链 | 07 | `[x]` |
| Wave 5 | [10 重建 30 秒测试金字塔](<10-test-suite-rebuild.md>) | 补齐 `policy_gate`/`branch_archive`/`publish`/`push`/`setup`/迁移单测与集成测，修 WinError 6，耗时 <30s | 08, 09 | `[x]` |
| Wave 6 | [11 母库自举升级与 v3.0.0 终验](<11-mother-repo-dogfood-and-verify.md>) | 用 v3 `rtree setup` 升级母库、更新旧 ADR 状态与 `STATE.md`/`OVERVIEW.md`/`CONTEXT.md`、全量终验与预演 | 10 | `[x]` |
| Deferred | [12 存量 9 个 v2 仓库迁移（待指令）](<12-sibling-v2-repos-upgrade.md>) | **门禁暂停**：仅在叶子 11 通过且用户显式确认后，按需升级同级目录其余 9 个 v2 仓库 | 11 + 用户指令 | `[ ]` |

## 唯一写入范围防冲突矩阵

每个波次内所有并行叶子的写域严格互斥，严禁子代理越界写入：

- **Wave 1：** `01` 仅写 `src/rtree_workflow/{models,policy,history_policy,_markdown,_files,detector}.py` 与 `templates/policy/manifest-policy.schema.json`；`02` 仅写 `LICENSE`、`pyproject.toml`、`templates/{en,zh,git/hooks}/**`、`skills/**`、删除旧模板与 `examples/ci/**`。
- **Wave 2：** `03` 独占 `src/rtree_workflow/git_ops.py`；`04` 独占 `src/rtree_workflow/policy_gate.py`；`05` 独占 `src/rtree_workflow/branch_archive.py`；`06` 独占 `src/rtree_workflow/skill_installer.py`。
- **Wave 3：** `07` 独占 `src/rtree_workflow/{engine,__init__}.py`。
- **Wave 4：** `08` 独占 `src/rtree_workflow/{cli,mcp_server,__main__}.py` 与 `mcp-config.example.json`；`09` 独占 `README.md`、`README.zh-CN.md`、`docs/integrations/codegraph.md`。
- **Wave 5：** `10` 独占 `tests/**`。
- **Wave 6：** `11` 独占母库自举升级文件（`AGENTS.md`、`.rtree/.manifest.json`、`.rtree/{STATE,DECISION,OVERVIEW,CONTEXT}.md`、旧 ADR 状态修订、M14 `_stage.md` 收口与 `.rtree/.misc/.skill/` 清理）。经主代理明确授权，另最小化剥离 `.rtree/.state-files/M01–M11` 旧详档与 ADR-0002/0005/0006 正文中指向 v3 已删路径的失效相对 Markdown 链接（仅改为纯文本代码路径，不改历史论证或状态行）。

## 通用编码与验收 SOP

1. **代码风格：** Python 严格遵循 PEP 8，公开接口写明类型标注与 docstring；全量面向外部的报错、CLI 文本、MCP 描述与 Skill 正文使用英文。
2. **Windows 子进程安全：** 所有 `subprocess.run` 无输入调用均显式传 `stdin=subprocess.DEVNULL`，杜绝 Python 3.14 句柄错误。
3. **跨叶子契约冻结：** 各叶子必须严格遵守 [ADR-0013](<../../.decisions-files/0013-v3-architecture-and-oss-rebuild.md>) 与对应叶子详档里的函数签名与 JSON 字段名；发现签名缺口时回报主代理协调，禁止静默改上游文件。
4. **阶段终验门禁（叶子 11 执行）：**
   - `python -m pytest -q -p no:cacheprovider` 全量通过且总耗时 `< 30s`；
   - `rtree validate . --json` 返回 `ok: true`、`errors: []`、`violations: []`；
   - 纯净发布预演返回 `ok: true`、0 公开树死链、含 MIT `LICENSE`、无 `.rtree/` 与 `.dsh-orchestrator/`；母库未提交时 `publish_manifest` 只读 HEAD 已提交清单（仍为 v2），直接跑会报 `Legacy v2 manifest detected`，须在隔离临时克隆提交副本上实测预演（测完删除），待用户提交后再复跑母库直接预演；
   - 清理 `.pytest_cache` 等运行态残留，确认工作树干净。

## 实施验收摘要（2026-12-28）

- **本地包与入口：** `python -m pip install -e . --no-build-isolation --no-deps` 安装 `rtree-workflow 3.0.0`；`rtree --help`、`rtree-workflow --help`、`rtree-mcp --help` 与 `python -B -m rtree_workflow mcp --help` 均退出码 0。
- **母库自举：** `rtree inspect . --json` 与 `rtree setup . --lang zh --dry-run --json` 核对 `needs_decision: false`；`rtree setup . --lang zh --json` 完成 v2→v3 无损清单迁移（`git_model: v3`、`template_version: 3.0.0`，保留 `publish_branch: repo-publish` 与 4 项自定义 `deny_paths`）、刷新并安装双钩子、写入 `rtree.python`、`AGENTS.md` 收敛为单一 `rtree-begin/end` 受管块。
- **文档与 ADR：** [OVERVIEW.md](../../OVERVIEW.md)、[CONTEXT.md](../../CONTEXT.md) 更新为 v3.0.0 模块结构与术语；ADR-0006/0011 标 `Superseded by ADR-0013`，ADR-0004/0005/0007/0009/0012 标由 ADR-0013 修订，ADR-0013 标已采纳并落地，[DECISION.md](../../DECISION.md) 索引同步；删除 `.rtree/.misc/.skill/` 旧副本；经主代理授权将历史详档与 ADR-0002/0005/0006 正文的 65 处失效相对链接剥离为纯文本。
- **终验门禁：** `python -B -m pytest -q -p no:cacheprovider` → `87 passed in 25.80s`（终验复跑 `26.81s`）；`rtree validate . --json` → `ok: true, errors: [], warnings` 仅 1 条未提交改动提醒；隔离临时克隆 `rtree publish --dry-run --json` → `ok: true, file_count: 57, violations: 0`；`rtree install-skills --target all --project <tmp>/proj --dir <tmp>/custom --dry-run --json` 与 `rtree install-skills --dir <tmp>/custom2 --dry-run --json` 均 `ok: true`。
- **待用户审批：** ① 提交本次 v3 自举改动到 `rtree-workflow`（提交后可直接复跑母库 `rtree publish . --dry-run --json`）；② 正式 `rtree publish . -m <MSG> --version v3.0.0` 与 `rtree push <remote> --version v3.0.0`；③ 是否启动 [叶子 12](<12-sibling-v2-repos-upgrade.md>)。

[阶段 ADR-0013](<../../.decisions-files/0013-v3-architecture-and-oss-rebuild.md>) · [决策索引](<../../DECISION.md>) · [STATE.md 总索引](<../../STATE.md>)
