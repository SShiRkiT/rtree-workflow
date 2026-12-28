# M14 11 · 母库自举升级与 v3.0.0 全量终验

**状态：** `[x]` 已完成（2026-12-28 母库自举、文档与 ADR 同步及 4 项终验门禁全部实测通过）。\
**波次 / 依赖：** Wave 6（串行，依赖 [叶子 10](<10-test-suite-rebuild.md>) 全量测试通过）\
**决策依据：** [ADR-0013](<../../.decisions-files/0013-v3-architecture-and-oss-rebuild.md>)\
**回退基线：** `b22d1e71a2ef9d2bfcba963643fee10388b1d956`

## 唯一写入范围（Write Scope）

- 母库自举与元数据文件：`AGENTS.md`、`.rtree/.manifest.json`、`.rtree/{STATE,DECISION,OVERVIEW,CONTEXT}.md`
- 历史 ADR 状态修订：`.rtree/.decisions-files/{0004,0005,0006,0007,0009,0011,0012,0013}-*.md`
- 清理冗余旧副本：删除 `.rtree/.misc/.skill/`（单源 Skill 已收口至 `skills/rtree-workflow/SKILL.md`）
- 阶段收口文档：`.rtree/.state-files/M14-v3-open-source-rebuild/{_stage.md,11-mother-repo-dogfood-and-verify.md}`

## 交付规格与执行步骤

1. **重新安装本地 editable 包验证 CLI/MCP 入口**
   - 执行 `python -m pip install -e . --no-build-isolation --no-deps`（或按当前环境等价安装），核验 `rtree --help`、`rtree-workflow --help`、`rtree-mcp` 与 `python -m rtree_workflow mcp` 均可直接调用。

2. **用 v3 引擎对母库自身执行无损自举升级**
   - 先运行 `rtree inspect . --json` 与 `rtree setup . --lang zh --dry-run --json` 核对迁移计划：
     - 确认母库清单无损升级为 v3（默认沿用现有 `publish_branch: "repo-publish"`，不擅自破坏既有远端分支映射；除非用户显式要求收敛）；
     - 确认跨平台双钩子已更新且 `.git/config` 写入 `rtree.python`；
     - 确认 `AGENTS.md` 受管段以 `<!-- rtree-begin -->` / `<!-- rtree-end -->` 包裹，加入 `Do NOT load` 反面边界，且剥离了旧 CodeGraph 强制段与旧工具名。
   - 执行 `rtree setup . --lang zh` 完成自举落地。

3. **同步母库内部规范文档与旧 ADR 状态**
   - 更新 `.rtree/OVERVIEW.md` 与 `.rtree/CONTEXT.md`：反映 v3.0.0 模块结构（含 `skill_installer.py`、删除 `examples/ci/` 与 v1/snapshot）、CLI-first + 4 工具 MCP 定位、威胁模型与常用工程命令（`rtree` 短命令）。
   - 按 [ADR-0013](<../../.decisions-files/0013-v3-architecture-and-oss-rebuild.md>) 演进关系更新旧 ADR 头部状态与 `.rtree/DECISION.md` 索引：
     - `ADR-0006`、`ADR-0011` 标注已被 ADR-0013 取代（`Superseded by ADR-0013`）；
     - `ADR-0004`、`ADR-0005`、`ADR-0007`、`ADR-0009`、`ADR-0012` 标注已由 ADR-0013 修订；
     - `ADR-0013` 标注已采纳并落地（`Accepted & Implemented`）。
   - 删除母库 `.rtree/.misc/.skill/` 历史旧副本（若目录为空一并清理空子目录）。
   - 更新 `.rtree/STATE.md` 与 M14 `_stage.md` 反映 01–11 实施验收证据，并明确标记 [叶子 12](<12-sibling-v2-repos-upgrade.md>) 保持待用户指令暂停态。

4. **全量终验门禁（全部实测并保留证据）**
   - **全量测试：** `python -m pytest -q -p no:cacheprovider` 全量通过且耗时 `< 30s`。
   - **母库校验：** `rtree validate . --json` 返回 `ok: true`、`errors: []`。
   - **纯净发布预演：** `rtree publish . --dry-run --json` 返回 `ok: true`、0 公开树断链、公开文件树包含 `LICENSE`、`README.md`、`README.zh-CN.md`、`docs/integrations/codegraph.md`、`skills/rtree-workflow/SKILL.md`，不含 `.rtree/`、`examples/ci/`、`dsh-orchestrator`、内部黑话或残留 `<!-- rtree-begin -->` 块。
   - **多宿主 Skill 安装演练：** 使用临时目录执行 `rtree install-skills --target all --dir <tmp> --dry-run --json` 验证输出正常，随后清理临时目录。
   - **工作区卫生核验：** 清理 `.pytest_cache` 等运行态残留；运行 `git status` 检查变更范围，**严禁未经用户审批自行执行 `git commit`、正式 `rtree publish` 或 `rtree push`**。

## 验收条件与命令

1. 上述 4 项终验门禁全部实测通过，无跳检、无伪绿。
2. 汇总母库变更清单、测试耗时、预演文件树摘要与遗留事项（含等待用户审批：提交研发主线、正式发布 `v3.0.0`、以及是否启动 [叶子 12](<12-sibling-v2-repos-upgrade.md>)）。
3. 更新本详档与 M14 `_stage.md` 状态。

## 终验证据（2026-12-28）

- **包安装与入口：** editable 安装 `rtree-workflow 3.0.0`（`--no-build-isolation --no-deps`）；`rtree --help`、`rtree-workflow --help`、`rtree-mcp --help`、`python -B -m rtree_workflow mcp --help` 全部退出码 0。
- **自举前后清单对比：** `git_model: v2 → v3`；`template_version: 2.1.0 → 3.0.0`；`publish_branch: "repo-publish"` 保持不变（未使用 `--converge-publish-branch`）；移除 `templates_sha256`、`migrated_rules`、`managed_agents`、`registered_root_entries`，新增 `lang: "zh"`、`hooks_enabled: true`；`hooks_sha256` 由 `27e06ae8… / 094e401b…` 更新为 `d5d86976… / 4a416575…`；`workspace_hygiene.forbidden_root_entries` 收敛为 5 个混淆根目录，`.deja`、`.dsh-orchestrator` 列入 `exempt_root_entries`；`.git/config` 写入 `rtree.python`。
- **AGENTS.md：** 旧 v2 外壳（旧工具名 `rtree_sync_check` / `rtree_archive_branch`、`skills/rtree-init/SKILL.md` 死链、`<!-- codegraph-begin -->` 强制段、`.rtree/.misc` 引用）已清除；现为 3 行母库外壳 + 单一 `<!-- rtree-begin -->`…`<!-- rtree-end -->` 受管块（含 `Do NOT load` 边界与真实工程命令），共 57 行。
- **全量测试：** `python -B -m pytest -q -p no:cacheprovider` → `87 passed in 25.80s`（终验复跑 `26.81s`，退出码 0，`< 30s`）。
- **母库校验：** `rtree validate . --json` → `ok: true, errors: [], warnings: ["Working tree has … uncommitted change(s)…"]`（仅未提交改动提醒，因禁止 commit 无法消除）。
- **纯净发布预演：**
  - 母库直接执行 `rtree publish . --dry-run --json` 退出码 1：`Invalid publish policy on the development branch: Legacy v2 manifest detected; run 'rtree setup' to migrate it to manifest template_version 3.0.0.`——根因：`publish_manifest(root, workflow_oid)` 只读取已提交 HEAD（`409bdae3…`）中的 v2 清单，须先由用户提交本次自举改动。
  - 隔离临时克隆（系统临时目录 `tempfile.TemporaryDirectory`，`git clone` 母库 + 拷贝当前工作树 + 临时提交，不动母库任何 Git 引用，测完删除）实测 `rtree publish <tmp> --dry-run --json` → `ok: true, file_count: 57, violations: 0, changed: true, pending_commits: 1`；公开树含 `LICENSE`、`README.md`、`README.zh-CN.md`、`docs/integrations/codegraph.md`、`skills/rtree-workflow/SKILL.md`，不含 `.rtree/`、`examples/ci/`、`.dsh-orchestrator/`、`.codegraph/` 路径；公开 `AGENTS.md` 只余 3 行母库外壳且无 `<!-- rtree-begin -->` 残留。非阻断观察：`.gitattributes` 仍有一行指向已删 `.rtree/.misc/.skill/...` 的 LF 声明（不在本叶子写域，未改动）；README 与测试中对 `<!-- rtree-begin -->`、`dsh-orchestrator-model`、`rtree_sync_check` 的引用属公开协议文档或测试断言字面量，非工作流残留。
- **多宿主 Skill 安装演练：** 系统临时目录 `<tmp>` 下 `rtree install-skills --target all --project <tmp>/proj --dir <tmp>/custom --dry-run --json` → `ok: true`，5 个 `would_create` 目标（claude/cursor/codex/gemini/custom）；`rtree install-skills --dir <tmp>/custom2 --dry-run --json` → `ok: true`，1 个 custom 目标；`<tmp>` 已删除。
- **待用户审批事项：** ① 提交本次母库 v3 自举改动到 `rtree-workflow`（提交后方可复跑母库直接 `rtree publish . --dry-run --json`）；② 正式 `rtree publish . -m <MSG> --version v3.0.0` 与 `rtree push <remote> --version v3.0.0`；③ 是否按 [叶子 12](<12-sibling-v2-repos-upgrade.md>) 启动存量仓库迁移。

[M14 阶段详档](<_stage.md>) · [ADR-0013](<../../.decisions-files/0013-v3-architecture-and-oss-rebuild.md>)
