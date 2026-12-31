# ADR-0013：v3.0.0 架构精简、CLI 优先与开源通用化重构

**状态：** 已采纳并落地（Accepted & Implemented）。\
**日期：** 2026-12-28\
**决策者：** rtree-workflow 维护者\
**回退基线：** `b22d1e71a2ef9d2bfcba963643fee10388b1d956`（`rtree-workflow` HEAD，v2.4.0 之后）\
**演进关系：** 在 M14 中取代 ADR-0006（`<150 tokens` 硬预算与独立 `rtree_sync_check`）、ADR-0011（核心捆绑 CodeGraph）；修订 ADR-0004、ADR-0005、ADR-0007、ADR-0009、ADR-0012。\

> **v4.0 现行边界（见 [ADR-0015](<0015-v4-minimal-core-pr-merge-and-reverse-audit.md>)）**：4 工具 MCP、`rtree mcp`、`rtree-workflow` 别名、`rtree state fold`、根目录 5 目录迁移/豁免协商、`history_baseline` 全历史审计、重量级 `confirm_token` 归档与 `--upstream-commit`/`--strategy` 已退役；v4 收敛为纯 CLI、轻量钩子与 `rtree audit` 反向修剪。

## 背景与问题

全量合理性审计与 2026 年 12 月 1,779 次真实调用记录暴露出 v2 架构的六类结构性问题：

1. **工具膨胀与入口割裂：** 10 个 MCP 工具中 96.7% 调用集中在高频状态、校验与发版，其余 6 个低频或遗留工具（如仅 1 次调用的 `rtree_snapshot`）占用每轮上下文，倒逼工具描述压缩到 5 字残句；同时现代 Coding Agent 均具备终端能力，强依赖 MCP 配置抬高了外部零配置门槛。
2. **过度防御与威胁模型错配：** 本工具核心定位是“防止开发者与 AI 手滑将 `.rtree/` 推往公开仓库”，而非对抗企业内部恶意人员篡改 CI。现行军工级 CI 审计、`release-base/*` 内部标签、模板 SHA256 强锁与全目录运行时扫描带来大量误报（12 月模板过期报错 66 次、根目录误拦 35 次）。
3. **开源阻断与宿主耦合：** 公开交付面缺少 `LICENSE`，母库 `README.md` 与 Skill 存在 13+ 处公开树 404 死链；代码与模板耦合 DSH 私有约定（静默写入 `/dsh-orchestrator-model.md`、硬禁 `.agents`、Skill 含 DSH 暗语）及未声明可选的 `codegraph`；双钩子写死 `python -I` 导致 macOS/Linux 与 `venv`/`pipx`/`uv` 推送崩溃。
4. **双分支体验摩擦：** 接管已有仓库后本地并存 `main`、`rtree-workflow`、`repo-publish` 三条常驻分支；`pre-push` 连私有远端也拦截 `feat/*`；`rtree_publish` 不检查脏工作区，易导致漏提交空发。
5. **用笨重代码抢 AI 的活：** `detector.py` 靠正则猜语言命令、模板强绑 SHA256 指纹与硬编码 `src/` 猜文档提醒在多语言生态下既脆弱又噪音大。
6. **测试失衡：** `policy_gate.py` 与 `branch_archive.py` 缺乏直接回归测试，全量测试耗时 192 秒且存在 Windows 管道句柄错误。

## 核心决策

### 1. 产品定位、版本与开源协议

- 升级至 **v3.0.0**（破坏性接口清理），根目录新增 **MIT** `LICENSE`，补全 `pyproject.toml` 开源元数据与发包数据。
- 彻底删除 v1 兼容路径（`GIT_MODEL_V1`、`rtree_snapshot`、`migrate_to_v2`、v1 钩子与入口旧哈希）及企业级远端 CI 审计子系统（删除 `policy_gate ci` 与 `examples/ci/`）。
- 保留并简化 Git 双分支与 `.rtree/` 一体化架构，不拆分无 Git 档位；提供 `rtree setup` 对既有 v2 仓库的无损自动升级路径。
- **威胁模型明确收口：** 以本地防误推双钩子 + 确定性发布/推送工具防自己与 AI 手滑泄密，不再维护服务端密文 CI 审计体系。

### 2. CLI 优先 + 极薄 4 工具 MCP（方案 B）

- **主入口（CLI + 单一通用 Skill）：**
  - 注册短命令 `rtree`（保留 `rtree-workflow` 兼容别名及 `rtree-mcp` / `python -m rtree_workflow mcp`）。
  - 终端默认输出精炼英文可读摘要，`--json` 输出机器可读 JSON。
  - 统一命令集：`rtree inspect`、`rtree setup`、`rtree validate`、`rtree publish`、`rtree push`、`rtree branch close`、`rtree state fold`、`rtree install-skills`、`rtree mcp`。
- **可选附加入口（4 工具 stdio MCP Server）：**
  - 仅保留 4 个高频/闭环工具：`rtree_inspect`、`rtree_validate`、`rtree_publish`、`rtree_close_branch`。
  - 删除 `rtree_plan`、`rtree_apply`、`rtree_upgrade`、`rtree_snapshot`、`rtree_sync_check` 及拆分的 `rtree_archive_branch` / `rtree_abandon_branch`；`setup`、`push`、`state fold`、`install-skills` 归位 CLI（MCP 不自动执行远端 `push` 以守住安全边界）。
  - **MCP `path` 保持必填**（严禁默认取常驻服务 `cwd`），参数缺失时返回清晰参数模板。
  - 放宽描述符预算至 **~300–400 tokens**，使用自解释英文描述与字段说明，脱离 Skill 也能一次调用正确。
- **统一防误操作确认流：**
  - 所有写操作统一支持 `dry_run` 预览；`setup` 与 `publish` 确认后直接以 `dry_run=false` 执行，取消提案指纹参数。
  - 仅不可逆操作（`rtree_close_branch` 的 `mode="abandoned"` 删除未合入分支）保留 `confirmed=true` + 轻量 `confirm_token` 预览核对。

### 3. 极简两分支拓扑、安全发布与一键推送

- **消除三常驻分支打架：**
  - 本地永远只有 2 条常驻分支：全量研发线 `rtree-workflow` + 纯净发布线（新仓默认 `main`，接管老仓直接复用原 `main`/`master` 并写入清单 `publish_branch`）。
  - 接管既有 Git 仓库且工作区干净时，`rtree setup` 自动切换 `HEAD` 至 `rtree-workflow`，防止新手误提交 `.rtree/` 到 `main`。
  - 存量 v2 仓库迁移至 v3 时，默认无损保留 `publish_branch: "repo-publish"`，同时支持 `--converge-publish-branch` 可选收敛至 `main`。
- **取消 `release-base/*` 内部标签：**
  - `rtree_publish` 不再创建 `release-base/vX.Y.Z`；统一依靠纯净提交正文末尾的 `Rtree-Source: <source_oid>` Trailer 实现双向追溯与 `hotfix/*` 切出。
- **`AGENTS.md` 片段级剥离：**
  - `rtree setup` 将受管引导段落包裹在 `<!-- rtree-begin -->` 与 `<!-- rtree-end -->` 之间；接管已有 `AGENTS.md` 时非破坏性追加该块，不覆写用户原内容，也不搬移/归档 `CLAUDE.md`、`.cursorrules`、`GEMINI.md` 等外部规则文件。
  - `rtree_publish` 始终完整剥离 `.rtree/`，并对 `AGENTS.md` 剔除 `<!-- rtree-begin -->...<!-- rtree-end -->`：若剔除后仅剩空白（典型新仓），公开树整文件省略 `AGENTS.md`；若块外仍有用户公开内容（典型老仓），公开树保留净化后的 `AGENTS.md`。老仓历史已含普通 `AGENTS.md` 不再阻塞接管。
- **`rtree_publish` 两项新增硬门禁：**
  1. **脏工作区防漏发门禁：** 默认检查未提交改动（忽略 `.gitignore` 文件），工作区脏时硬拒绝发布并列出未提交文件；确需跳过时显式传 `allow_dirty=true` / `--allow-dirty`。
  2. **公开树 Markdown 404 死链审计：** 生成投影公开树后扫描公开 `.md` 文件内相对链接，若指向已剥离路径（如 `.rtree/`、`deny_paths` 或被省略的 `AGENTS.md`）或缺失目标，直接报 `error` 阻断发布。
- **一键安全推送（`rtree push`）：**
  - 提供独立 CLI `rtree push [path] <remote> [--version vX.Y.Z] [--remote-branch <name>] [--dry-run]`，仅显式推送 `<publish_branch>:<remote_branch>` 及指定版本 Tag，永不执行 `--tags`。
- **统一分支收尾（`rtree_close_branch` / `rtree branch close`）：**
  - 放开分支前缀限制，仅禁止关闭受保护分支（`rtree-workflow`、`publish_branch`、`main`、`master`）。
  - `mode="merged"`：自动验证分支尖端为 `rtree-workflow` 祖先（不再强制手填 `merge_commit`），默认直接删除分支，仅在 `keep_tag=true` 时打 `archive/<branch>`。
  - `mode="abandoned"`：必填非空 `reason`，经 `dry_run` 预览与 `confirmed=true` + `confirm_token` 确认后，原子创建 `refs/tags/archive/abandoned/<branch>/<tip_oid>` 附注 Tag 并删除分支。

### 4. 跨平台钩子、远端策略与反转根目录卫生

- **跨平台双钩子（方案 2）：**
  - 静态 POSIX `sh` 脚本（`pre-push`、`pre-merge-commit`），解析顺序：`git config --local rtree.python`（`rtree setup` 自动写入当前解释器）→ `rtree` CLI → `python3` → `python`。
  - 以 `PYTHONSAFEPATH=1` 与 `-X utf8` 替代 `-I`，兼容 macOS/Linux 与 `venv`/`pipx`/`uv`/`PYTHONPATH`；找不到包时输出明确英文修复指引。
  - 支持 `rtree setup --no-hooks`（清单记录 `hooks_enabled: false`，`validate` 予以认可）。
- **私有与公开远端判定（`pre-push`）：**
  - 命中本地 `git config --local --get-all rtree.privateBackupRemote` 的远端**全放行跳过内容审查**，支持团队自由推送 `rtree-workflow`、`feat/*`、`fix/*` 与归档 Tag。
  - 未标记远端一律按公开仓严格审计（拦截 `.rtree/`、`<!-- rtree-begin -->` 残留、`deny_paths` 与 `archive/*` / `archive/abandoned/*` 内部引用及附注对象）；被拦时直接打印一行 `git config --local --add rtree.privateBackupRemote <remote>` 配置指引。
- **反转根目录卫生模型（智能冲突决策）：**
  - 移出 `.agents`、`.dsh-isolated`；不再拦截任何正常构建/IDE/开发目录（`node_modules`、`.venv`、`dist`、`build`、`target`、`.vscode`、`.idea`、`.claude`、`.cursor`、`.pytest_cache` 等）。
  - 仅防护 5 个 rtree 混淆根目录：`.scratch`、`.state-files`、`.decisions-files`、`.misc`、`.tmp`。
  - `rtree setup` 接管时若根目录原本不存在这些目录则照常启用防护；**若用户原仓已自带其中任意目录**，交互式 CLI 询问用户（JSON 模式返回 `needs_decision: true` 与冲突列表供 Agent 询问用户）：选 **迁移（migrate）** 则移入 `.rtree/<name>` 后照常防护，选 **保留（exempt）** 则写入 `workspace_hygiene.exempt_root_entries` 豁免后照常运行。
- **默认排除路径与去噪校验：**
  - `publish_policy.deny_paths` 默认置空 `[]`（不再默认拦截 `docs/zh/**` 与 `.codegraph/**`）；在 `rtree setup` 与 `rtree_publish(dry_run=true)` 摘要中温和提示用户可按需配置。
  - 彻底移除 `templates_sha256` 模板指纹锁、`detector.py` 语言命令正则猜测与 `src/` 硬编码目录猜测；把理解项目并填充文档的工作交还给 AI Agent。
  - `rtree_validate(path)` 取消 `diff` 参数，单次调用完成：硬错误检查（必备文件、行数门禁、Markdown 断链、未替换占位符、显式状态/ADR 一致性、`.rtree/` 大小写文件名冲突、双分支隔离与钩子完整性、非豁免混淆根目录）+ 温和非阻塞提醒（未提交改动、任意非 `.rtree/` 代码改动未同步 `.rtree/` 的通用提醒、`STATE.md` 焦点去冗余与可折叠提醒）。

### 5. `.rtree/` 规范进化、通用 Agent 适配与双语策略

- **`.rtree/` 规范升级：**
  - `STATE.md` 行数上限由 90 放宽至 **120 行**（`AGENTS.md` 保持 85 行、`DECISION.md` 保持 100 行），统一母库与模板章节格式，新增 `rtree state fold` 自动将距最新至少 N 期的连续 `[x]` 阶段每 5 个归并为一行。
  - 吸收 `icm-architect` 精华：在 `AGENTS.md` 与模板加入显式 **`Do NOT load`** 反面上下文边界；校验器新增跨平台大小写文件名冲突检查；状态解析**仅认显式 `[x]`/`[>]`/`[-]`/`[ ]` 符号**，废弃自然语言猜测，并修复 ADR 状态 `Accepted; superseded by` 解析顺序缺陷。
- **彻底去 DSH 化与单一 Skill 分发：**
  - 删除 `ensure_local_model_exclude`（停止写入 `/dsh-orchestrator-model.md`），清理所有 DSH 专属术语（`PTC模式`、`run_code`、`@deepseek-ai/dsh-mcp-client`、`writeScope` 私有绑定等）。
  - 将原 `rtree-workflow` 与 `rtree-init` 合并为唯一英文通用 Skill `skills/rtree-workflow/SKILL.md` 并打入 wheel 包。
  - 新增 `rtree install-skills`（支持 `--target claude|cursor|codex|gemini|all`、`--project`、`--dir <path>`），覆盖主流 Coding Agent 及自定义宿主目录；`README.md` 首屏提供「复制一段提示词交给 AI Agent 自动安装」入口。
  - 将 CodeGraph 从 `mcp-config.example.json`、`AGENTS.md` 模板、`SKILL.md` 与 `deny_paths` 中彻底剥离，移至独立可选文档 `docs/integrations/codegraph.md`。
- **语言策略：**
  - 引擎报错、CLI 输出、MCP 描述、单一 Skill 与主 `README.md` 统一使用 **英文**；配套提供中文 `README.zh-CN.md`。
  - `rtree setup --lang en|zh`（默认 `en`）内置英文与中文两套完整 `.rtree/` 与 `AGENTS.md` 模板。

### 6. 测试金字塔重建

- 修复 Windows Python 3.14 管道句柄错误（所有子进程调用显式 `stdin=subprocess.DEVNULL`）。
- 将纯逻辑（策略、断链、块剥离、状态/ADR 解析、大小写冲突、发布消息检查、`state fold`、CLI 格式化）抽为毫秒级纯单测；补齐 `policy_gate`、`branch_archive`、`publish`、`push`、`setup`（含 v2→v3 迁移与混淆目录迁移/豁免）及 4 工具 MCP 集成测试，全量测试目标压进 **30 秒内**。

## 备选方案与取舍

| 备选方向 | 放弃原因 |
| --- | --- |
| 拆出无 Git 依赖的 Lite 文档档位 | 维护者核心诉求就是简化并保留双分支纯净发布，不需要两套模式分裂心智。 |
| 彻底删除 MCP Server（纯 CLI） | 保留极薄 4 工具 MCP 可兼顾无 Shell 权限或偏好 MCP 的客户端，维护成本极低。 |
| 默认 MCP `path` 取常驻进程 `cwd` | stdio MCP 服务 `cwd` 常为家目录或宿主目录，存在跨项目误改风险，故坚持 `path` 必填。 |
| 保留轻量/高安双轨远端 CI 审计 | 威胁模型已明确收口为防手滑而非防内部恶意绕过，删掉 CI 子系统可大幅减负。 |
| 在 `detector.py` 扩充 Java/.NET/Bun/CMake 探测 | 现代 AI Agent 通过 Skill 读取项目填写命令比正则猜测更准，删掉猜测代码更简洁。 |
| M14 直接顺手升级本机其余 9 个 v2 仓库 | 须先在母库完成 v3.0.0 全量验证后再由维护者显式触发存量仓升级，严控变更爆炸半径。 |

## 后果与回退

- v3.0.0 为破坏性主版本升级：旧 MCP 工具名与 v1 仓库不再兼容；既有 v2 仓库（含母库与本机其余 9 个项目）均可通过 `rtree setup` 无损平滑迁移。
- 实施拆解见 [M14 阶段任务树](<../.state-files/M14-v3-open-source-rebuild/_stage.md>)。若实施或自举验证暴露阻塞性回归，可基于已核验回退基线 `b22d1e71a2ef9d2bfcba963643fee10388b1d956` 完整回退至 v2.4.0。

[决策索引](<../DECISION.md>) · [ADR-0005](<0005-v2-branch-and-publish-model.md>) · [ADR-0007](<0007-publication-policy-and-hygiene.md>) · [ADR-0012](<0012-custom-publish-message.md>)
