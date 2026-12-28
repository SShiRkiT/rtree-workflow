# M14 02 · 双语模板、单一通用 Skill、跨平台钩子与发包资产

**状态：** `[ ]` 待办\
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

[M14 阶段详档](<_stage.md>) · [ADR-0013](<../../.decisions-files/0013-v3-architecture-and-oss-rebuild.md>)
