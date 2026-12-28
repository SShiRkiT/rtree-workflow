# M14 02 · 双语模板、单一通用 Skill、跨平台钩子与发包资产

**状态：** `[x]` 已交付（2026-12-28）\
**波次 / 依赖：** Wave 1（无前置依赖，与 [叶子 01](<01-core-models-policy-markdown.md>) 并行）\
**决策依据：** [ADR-0013](<../../.decisions-files/0013-v3-architecture-and-oss-rebuild.md>)\
**回退基线：** `b22d1e71a2ef9d2bfcba963643fee10388b1d956`

## 唯一写入范围（Write Scope）

- 新增：`LICENSE`（MIT）
- 修改：`pyproject.toml`
- 新增：`templates/en/**`、`templates/zh/**`、`templates/shared/.scratch/.gitignore`
- 删除旧单语模板目录：`templates/root/**`、`templates/.rtree/**`
- 修改：`templates/git/hooks/pre-push`、`templates/git/hooks/pre-merge-commit`
- 重写单一通用 Skill：`skills/rtree-workflow/SKILL.md`
- 删除拆分 Skill：`skills/rtree-init/SKILL.md`
- 删除企业级 CI 样例：`examples/ci/README.md`、`examples/ci/github-public-policy.yml`
- 本详档 `.rtree/.state-files/M14-v3-open-source-rebuild/02-templates-skills-packaging.md`

## 交付规格与接口契约

1. **MIT `LICENSE` 与 `pyproject.toml`**
   - 根目录创建标准 MIT `LICENSE` 文件。
   - `pyproject.toml` 升级至 `version = "3.0.0"`，补齐 `license = {text = "MIT"}`（或 SPDX `"MIT"`）、`readme = "README.md"`、`authors`、`keywords`、`classifiers`、`[project.urls]`（Repository / Issues）。
   - `[project.scripts]` 注册：
     - `rtree = "rtree_workflow.cli:main"`
     - `rtree-workflow = "rtree_workflow.cli:main"`
     - `rtree-mcp = "rtree_workflow.mcp_server:main"`
   - `[tool.setuptools.data-files]`（或等效 wheel package-data）完整纳入：
     - `templates/en/**`、`templates/zh/**`、`templates/shared/.scratch/.gitignore`
     - `templates/git/hooks/{pre-push,pre-merge-commit}`
     - `templates/policy/manifest-policy.schema.json`
     - `skills/rtree-workflow/SKILL.md`

2. **中英双语极简模板（`templates/en/` 与 `templates/zh/`）**
   - 两套模板结构对称，内容简洁、去冗余、零 DSH 暗语、零 CodeGraph 绑定：
     - `AGENTS.md.tpl`：整段包裹在 `<!-- rtree-begin -->` 与 `<!-- rtree-end -->` 之间；包含渐进式路由表、**显式 `Do NOT load` 反面边界**（明确指出默认不要加载 `.state-files/` 全部历史、`.decisions-files/` 无关 ADR、`.scratch/` 草稿与已折叠旧阶段）、精简两分支与发版规则、占位命令表（由 AI Agent 读项目后自行填实，无需 `detector.py` 猜测）。
     - `README.md.tpl`：纯产品说明骨架（仅在新建空仓无 `README.md` 时生成，绝不含任何 `.rtree/` 链接）。
     - `.rtree/OVERVIEW.md.tpl`、`.rtree/CONTEXT.md.tpl`、`.rtree/STATE.md.tpl`（含统一标准标题 `Current Focus` / `当前研发焦点`、120 行上限说明、显式 `[x]`/`[>]`/`[-]`/`[ ]` 状态约定、`rtree state fold` 折叠说明）、`.rtree/DECISION.md.tpl`（Active / Archived 双表）、`.rtree/.state-files/M01-foundation/_stage.md.tpl`、`.rtree/.state-files/M01-foundation/01-feature-template.md.tpl`（含显式 `Do NOT load` 与写域表）、`.rtree/.decisions-files/0000-adr-template.md.tpl`。
   - `templates/shared/.scratch/.gitignore`：保留忽略 `.tmp/`、`*.log`、`*.dump`、`*.zip`、`*.env`。
   - **不再在模板目录复制第三份 `SKILL.md`**：单一真源只在 `skills/rtree-workflow/SKILL.md`，由 `rtree install-skills` 分发到各宿主目录，彻底消除多副本漂移。

3. **跨平台静态双钩子（`templates/git/hooks/pre-push` 与 `pre-merge-commit`）**
   - 使用标准 POSIX `#!/bin/sh`（LF 行尾），不再写死 `python -I`。
   - 解析顺序：
     1. 读取本地配置 `git config --local --get rtree.python`（若存在且可执行）；
     2. 否则查找 `command -v rtree`（若有则直接执行对应子入口或回落解析）；
     3. 否则依次查找 `python3` → `python`。
   - 设置 `PYTHONSAFEPATH=1` 并以 `-X utf8 -m rtree_workflow.policy_gate <hook> ...` 调用（兼容 `venv`/`pipx`/`uv`/`PYTHONPATH` 且防当前目录模块劫持）。
   - 若找不到 Python 或无法导入 `rtree_workflow`，向 stderr 输出清晰的英文排障提示（提示重跑 `rtree setup` 刷新 `rtree.python` 配置），以非零码安全阻断推送/合并。

4. **单一英文通用 Skill（`skills/rtree-workflow/SKILL.md`）**
   - 合并原 `rtree-workflow` 与 `rtree-init` 精华，控制精炼易扫读（建议 <= 110 行）。
   - 完整覆盖：
     - 渐进式读时机 + 显式 **`Do NOT load`** 边界；
     - 跨会话/压缩后最小续接矩阵（保留 M11 精华，去除 DSH 专属词）；
     - 事件驱动写时机、`STATE.md` 120 行与 `rtree state fold`、显式 `[x]/[>]/[-]/[ ]` 符号；
     - CLI-First 工作流（`rtree inspect` / `rtree setup` / `rtree validate` / `rtree publish` / `rtree push` / `rtree branch close`）与可选 4 工具 MCP 对照表；
     - 接管冲突协商（遇到 `needs_decision: true` 时询问用户迁移或豁免根目录）、两分支纯净发布与 `Rtree-Source` 热修 SOP、外部 PR 吸收 SOP。
   - **绝对禁止出现**：`PTC`、`run_code`、`dsh-mcp-client`、`dsh-orchestrator`、`.dsh-isolated`、`codegraph`、指向 `.rtree/` 的相对 Markdown 死链。

## 验收条件与命令

1. `LICENSE` 存在且为标准 MIT 协议；`examples/ci/` 与 `skills/rtree-init/` 已彻底清理。
2. `templates/en/` 与 `templates/zh/` 文件集合完全对称；所有 `.tpl` 与 `SKILL.md` 使用 LF 行尾，且全仓检索 `dsh-orchestrator|PTC模式|run_code|dsh-mcp-client|codegraph` 在 `templates/` 与 `skills/` 中命中数为 0。
3. `sh -n templates/git/hooks/pre-push && sh -n templates/git/hooks/pre-merge-commit` 语法校验通过。
4. `skills/rtree-workflow/SKILL.md` 无任何指向 `.rtree/` 的相对 Markdown 链接。
5. 回报变更文件清单与校验结果，并更新本详档状态。

## 交付证据与模板/入口契约清单（2026-12-28 叶子 02 自检）

### 最终文件清单

- 新增：`LICENSE`（标准 MIT License，Copyright (c) 2026 The rtree-workflow authors）。
- 修改：`pyproject.toml`（version `3.0.0`、MIT 开源元数据、3 个 CLI 入口、data-files 23 项资产）。
- 双语模板：`templates/en/**` 与 `templates/zh/**` 各 9 个 `.md.tpl`，文件集合完全对称：
  - `AGENTS.md.tpl`（52 行，整段包裹在 `<!-- rtree-begin -->` / `<!-- rtree-end -->` 之间）；
  - `README.md.tpl`（纯产品说明骨架，无 `.rtree/` 链接）；
  - `.rtree/{OVERVIEW,CONTEXT,STATE,DECISION}.md.tpl`（STATE 55 行、DECISION 19 行）；
  - `.rtree/.state-files/M01-foundation/{_stage,01-feature-template}.md.tpl`；
  - `.rtree/.decisions-files/0000-adr-template.md.tpl`。
- 共享：`templates/shared/.scratch/.gitignore`（忽略 `.tmp/`、`*.log`、`*.dump`、`*.zip`、`*.env`）。
- 钩子：`templates/git/hooks/pre-push`、`templates/git/hooks/pre-merge-commit`（POSIX `#!/bin/sh`、LF、磁盘模式 `-rwxr-xr-x`、git 索引模式 `100755`）。
- 单一 Skill：`skills/rtree-workflow/SKILL.md`（98 行英文通用版，YAML frontmatter `name: rtree-workflow` + 英文 `description`）。
- 已删除：`templates/root/**`、`templates/.rtree/**`（含旧 `.misc/.skill` 副本）、`skills/rtree-init/**`、`examples/ci/**` 以及清空后的 `examples/`。
- 未触碰：`templates/policy/manifest-policy.schema.json`、`src/**`、根 `AGENTS.md`、根 `README.md`、`tests/**`。

### pyproject / wheel 契约

- `[project.scripts]`：`rtree = "rtree_workflow.cli:main"`、`rtree-workflow = "rtree_workflow.cli:main"`、`rtree-mcp = "rtree_workflow.mcp_server:main"`。
- `[project]`：`version = "3.0.0"`、`license = { text = "MIT" }`、`readme = "README.md"`、`requires-python = ">=3.10"`、`authors = [{ name = "SShiRkiT" }]`、`keywords`、`classifiers`；`[project.urls]` 的 `Repository` 与 `Issues` 指向 `https://github.com/SShiRkiT/rtree-workflow`；`[tool.setuptools] license-files = ["LICENSE"]`。
- `[tool.setuptools.data-files]` 统一落盘到 `share/rtree-workflow/`：`templates/en/**`、`templates/zh/**`、`templates/shared/.scratch/.gitignore`、`templates/git/hooks/{pre-merge-commit,pre-push}`、`templates/policy/manifest-policy.schema.json`、`skills/rtree-workflow/SKILL.md`。
- wheel 内 Skill 路径为 `share/rtree-workflow/skills/rtree-workflow/SKILL.md`，供叶子 06 `canonical_skill_path()` 轮子安装分支直接复用；模板根为 `share/rtree-workflow/templates/<lang>/`，供叶子 01/07 的 `_files.py` 模板解析更新。

### 模板契约（供叶子 01/07 对齐）

- 模板根布局：`<templates>/<lang>/AGENTS.md.tpl`、`<templates>/<lang>/README.md.tpl`、`<templates>/<lang>/.rtree/**/*.md.tpl`；共享 `.scratch/.gitignore` 位于 `templates/shared/.scratch/.gitignore` 并渲染到 `.rtree/.scratch/.gitignore`；钩子位于 `templates/git/hooks/`。
- 占位符：模板仅使用单行结构占位符 `PROJECT_NAME`（双花括号包裹）；命令表刻意使用明码 `TBD` 行（由 AI Agent 读项目后自行填实），不含任何命令类双花括号占位符，确保 `rtree setup` 渲染后立即 `rtree validate` 不报“未替换占位符”。
- `STATE.md.tpl` 阶段条目形态（en/zh 同构）：三级标题 ``### `[ ]` M01 · Foundation``（zh：``### `[ ]` M01 · 基础架构搭建``），下一行 `Goal: [...] See [M01 stage tree](.state-files/M01-foundation/_stage.md).`（zh：`目标：[...] 详见 [M01 阶段任务树](...)`），其下为带显式 `[ ]` 的模块与功能子列表；`_stage.md.tpl` 与 `01-feature-template.md.tpl` 顶部状态均为显式 `` `[ ]` todo ``（zh：`` `[ ]` 待办 ``），与 STATE 中链接项 `[ ]` 一致。`rtree state fold` 识别该形态的 `[x]` 阶段条目归并并保留各 `_stage.md` 链接（叶子 01 已确认 `fold_state_md` 兼容该三级标题形态，折叠输出单行 `- `[x]` **M01–M05** (folded): ...` 摘要并保持幂等，模板无需调整）。
- 内链清单（渲染后均验证存在）：`AGENTS.md` → `.rtree/{STATE,OVERVIEW,CONTEXT,DECISION}.md`、`.rtree/.state-files/`、`.rtree/.decisions-files/`、`.rtree/.scratch/`；`.rtree/STATE.md` → `.state-files/M01-foundation/_stage.md` 与 `01-feature-template.md`；`_stage.md` / `01-feature-template.md` → `../../DECISION.md`、`../../STATE.md`；`0000-adr-template.md` → `../DECISION.md`。模板不链接 `.rtree/.misc/`，也不把根 `README.md` 写成 Markdown 链接（改为行内代码提及，避免接管无 README 仓库时断链）。
- `STATE.md` 标准焦点标题：en `## 1. Current Focus`、zh `## 1. 当前研发焦点（Current Focus）`；状态仅用显式 `[x]` / `[>]` / `[ ]` / `[-]`，上限说明为 120 行。

### 钩子契约（供叶子 04/07 对齐）

- 调用约定（沿用既有 `policy_gate` 子命令与参数）：
  - `pre-push`：`python -X utf8 -m rtree_workflow.policy_gate pre-push -- "$@"`（Git 传入 `remote_name remote_url`，ref 行经 stdin 透传）；
  - `pre-merge-commit`：`python -X utf8 -m rtree_workflow.policy_gate pre-merge-commit`。
- 解释器解析顺序：`git config --local --get rtree.python`（绝对路径或命令名，须可执行）→ `command -v rtree`（读取启动器 shebang，兼容 `#!/path/to/python` 与 `#!/usr/bin/env [-S] python`）→ `python3` → `python`；每个候选必须通过 `PYTHONSAFEPATH=1 <py> -X utf8 -c "import rtree_workflow.policy_gate"` 探测，失败则继续回退。
- 环境处理：导出 `PYTHONSAFEPATH=1` 并以 `-X utf8` 调用；不写死 Python 绝对路径，不使用 `python -I`。
- 找不到可用解释器时：向 stderr 输出英文修复指引（提示激活环境后重跑 `rtree setup`，或 `git config --local rtree.python /path/to/python`），退出码 1 安全阻断。

### 验收自检结果

- `python -c "import tomllib; tomllib.load(open('pyproject.toml','rb'))"` 通过；data-files 覆盖核对 23/23，无漏配、无空 glob。
- 临时副本实测 `python -m pip wheel --no-deps --no-build-isolation`：产出 `rtree_workflow-3.0.0-py3-none-any.whl`，内含 23 个 `share/rtree-workflow/` data 文件、`dist-info/licenses/LICENSE` 与 `entry_points.txt`。
- `templates/en` 与 `templates/zh` 各 9 个文件完全对称；全部 `.tpl`、`SKILL.md` 与钩子为 LF，无 CR。
- 行数门禁：AGENTS 52/85（en、zh）、STATE 55/120、DECISION 19/100、SKILL 98 行。
- `sh -n templates/git/hooks/pre-push && sh -n templates/git/hooks/pre-merge-commit` 通过；两钩子 `chmod +x` 后磁盘模式 `-rwxr-xr-x`，并已 `git update-index --chmod=+x` 将索引模式置为 `100755`。
- grep 自检：`dsh-orchestrator|PTC模式|run_code|dsh-mcp-client|codegraph|dsh-|\.dsh-isolated` 在 `templates/`（policy schema 未触碰）与 `skills/` 命中 0；旧工具名 `rtree_plan|rtree_snapshot|rtree_sync_check|rtree_upgrade|rtree_archive_branch|rtree_abandon_branch|rtree_apply|release-base` 命中 0；`skills/rtree-workflow/SKILL.md` 无任何指向 `.rtree/` 的相对 Markdown 链接。
- 链接与占位符：以当前 `_markdown.broken_links` / `_markdown.placeholders` 检查渲染后的 en、zh 临时骨架（已将 `PROJECT_NAME` 占位渲染为 `Demo Project`）：断链 0、未替换占位符 0。
- 钩子运行实测：（1）临时 Git 仓写入 `rtree.python` 指向当前解释器，`pre-push` 空 stdin 退出 0；（2）移除 `rtree.python` 且受限 PATH 仅提供 `rtree` 启动器（shebang 指向当前解释器），退出 0；（3）PATH 仅有无法导入 `rtree_workflow` 的假 `python3`/`python` 且无 `rtree` 时，退出码 1 并输出预期英文修复指引。

[M14 阶段详档](<_stage.md>) · [ADR-0013](<../../.decisions-files/0013-v3-architecture-and-oss-rebuild.md>)
