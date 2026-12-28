# M14 09 · 双语 README 与可选扩展集成文档

**状态：** `[x]` 已完成（自测通过，2026-12-28）\
**波次 / 依赖：** Wave 4（依赖 [叶子 07](<07-engine-setup-validate-fold.md>)；与 [叶子 08](<08-cli-and-mcp.md>) 并行）\
**决策依据：** [ADR-0013](<../../.decisions-files/0013-v3-architecture-and-oss-rebuild.md>)\
**回退基线：** `b22d1e71a2ef9d2bfcba963643fee10388b1d956`

## 唯一写入范围（Write Scope）

- `README.md`（英文主门面）
- 新增：`README.zh-CN.md`（中文完整版）
- 新增：`docs/integrations/codegraph.md`（独立可选 CodeGraph 集成说明）
- 本详档 `.rtree/.state-files/M14-v3-open-source-rebuild/09-docs-readme-and-integrations.md`

## 交付规格与接口契约

1. **英文主门面 `README.md`（零内部黑话、零 404 死链、3 分钟跑通）**
   - 顶部语言切换链接 `[中文文档](README.zh-CN.md)` 与 MIT License 徽章/说明（链接 `LICENSE`）。
   - **核心卖点首屏图（ASCII/Mermaid 流程图）**：直观讲清“在 `rtree-workflow` 分支放开用 AI 写 `.rtree/` 状态树与 ADR，对外 `main` 经 `rtree publish` + `rtree push` 交付绝对干净代码树，本地钩子防手滑”。
   - **「Install with your AI Agent」一键复制提示词框**：给出一段可直接粘贴进 Claude Code / Cursor / Codex / Gemini CLI / 任意终端 Agent 的安装与适配提示词（让 Agent 自动安装 `rtree-workflow`、执行 `rtree install-skills` 与 `rtree setup` 并读项目补齐 `.rtree/` 与 `AGENTS.md`）。
   - **3 分钟手动快速入门**：
     - 安装：`pip install rtree-workflow` / `uv tool install rtree-workflow`（源码本地用 `pip install -e .`）；
     - 初始化/接管：`rtree setup .`（中文项目用 `rtree setup . --lang zh`）；
     - 日常循环：`rtree validate` → `git commit` → `rtree publish --dry-run` → `rtree publish -m "feat: ..."` → `rtree push origin`。
   - **全量 CLI 命令速查与可选 4 工具 MCP 对照表**（明确标出 MCP 为可选附加，指向 `mcp-config.example.json`）。
   - **配置指南（解决用户此前不知道的隐藏实用功能）**：
     - `publish_policy.deny_paths` 示例（如排除内部草稿或单语内部文档 `docs/internal/**`）；
     - `AGENTS.md` `<!-- rtree-begin/end -->` 片段级剥离说明；
     - 私有备份远端配置一行命令 `git config --local --add rtree.privateBackupRemote <remote>`；
     - 跨宿主 `rtree install-skills` 用法（Claude Code / Cursor / Codex / Gemini CLI / `--dir`）；
     - 现有 v2 仓库平滑迁移至 v3 指南。
   - **可选扩展链接**：仅以一条链接指向 `docs/integrations/codegraph.md`，不绑进默认安装。
   - **死链硬红线**：严禁出现任何指向 `.rtree/` 或 `AGENTS.md` 的相对 Markdown 链接（提到目录结构时用纯反引号路径文本，避免公开树 404）。

2. **中文版 `README.zh-CN.md`**
   - 与 `README.md` 结构、命令、示例完全同步，顶部反向链接 `[English](README.md)`，自然流畅无内部术语黑话，同样严格零公开树死链。

3. **独立可选集成文档 `docs/integrations/codegraph.md`**
   - 承接原绑定在核心模板里的 CodeGraph MCP 配置、可选环境变量 `CODEGRAPH_MCP_TOOLS` 与在 `publish_policy.deny_paths` 中手动加入 `.codegraph/**` 的示例（供需要 CodeGraph 的用户按需启用）。

## 验收条件与命令

1. 核对 `README.md`、`README.zh-CN.md`、`docs/integrations/codegraph.md` 中所有相对 Markdown 链接均指向公开树存在的真实文件（0 条指向 `.rtree/`、`AGENTS.md` 或 `examples/ci/`）。
2. 全文检索 `dsh-orchestrator|PTC模式|run_code|dsh-mcp-client|file-repo\.|rtree_snapshot|rtree_sync_check|release-base` 在上述 3 文件中命中数为 0。
3. 回报文档结构摘要与链接核对结果，更新本详档状态。

## 交付证据与链接核对结果

**交付状态：** `[x]` 已完成（2026-12-28）。仅写入 `README.md`、`README.zh-CN.md`、`docs/integrations/codegraph.md` 与本详档；未触碰 `src/**`、`tests/**`、`templates/**`、`skills/**` 或其他清单配置，未执行任何 Git 写操作。

### 交付文件与结构摘要

- `README.md`（312 行，英文主门面）：顶部 `[中文文档](README.zh-CN.md)` + MIT License 链接 → 首屏核心卖点 ASCII 流程图（`rtree-workflow` 研发线 → `rtree validate`/`commit`/`publish`/`push` → 干净 `main` + 本地双钩子兜底）→ `Install with your AI Agent` 一键复制英文提示词框（覆盖 Claude Code / Cursor / Codex / Gemini CLI 等，含安装、install-skills、setup 根目录协商、补齐 `.rtree/` 与 `AGENTS.md` 并校验提交）→ 3 分钟手动快速入门（三种安装方式 + `setup .` / `--lang zh` + 日常发布推送循环）→ 全量 CLI 速查表与可选 4 工具 MCP 对照表（指向 `mcp-config.example.json`）→ 配置指南 6 节（`publish_policy.deny_paths` 示例与默认空提示、`AGENTS.md` 片段级剥离、私有备份远端一行命令、`install-skills` 跨宿主用法与目标路径表、v2→v3 无损迁移与 `--converge-publish-branch` / `migrate` / `exempt` 协商、`branch close --mode abandoned` 预览令牌三步确认流）→ 单条可选扩展链接 → MIT License。
- `README.zh-CN.md`（312 行，中文完整版）：与英文版结构、命令、示例逐节同步，顶部反向链接 `[English](README.md)`，自然中文表述，无内部术语黑话。
- `docs/integrations/codegraph.md`（111 行，英文可选集成文档）：承接 CodeGraph CLI 初始化、`codegraph serve --mcp` 客户端 MCP 配置、可选环境变量 `CODEGRAPH_MCP_TOOLS` 配置示例、`publish_policy.deny_paths` 手动加入 `".codegraph/**"` 的合并示例、移除集成步骤与回链 `README.md` / `mcp-config.example.json`。

### 自动化脚本校验结果（临时脚本已清理）

- 校验脚本位置：`.rtree/.scratch/.tmp/leaf09/verify_docs.py` 与 `verify_cli.py`；运行完毕后已删除整个 `leaf09/` 目录并确认不存在。
- `verify_docs.py` 输出摘要：
  - `README.md: 312 lines, 5 relative links, blacklist=0, codegraph-rule=OK`
  - `README.zh-CN.md: 312 lines, 5 relative links, blacklist=0, codegraph-rule=OK`
  - `docs/integrations/codegraph.md: 111 lines, 3 relative links, blacklist=0, codegraph-rule=OK`
  - `ALL LEAF09 DOC CHECKS PASSED`（退出码 0）
  - 覆盖规则：提取全部相对 Markdown 链接并按各文档所在目录解析（`docs/integrations/codegraph.md` 内的 `../../README.md`、`../../mcp-config.example.json` 均真实存在），断言指向目标在仓库中 100% 存在；断言 0 条链接指向 `.rtree/`、`AGENTS.md` 或 `examples/ci/`（正文目录提及全部为纯反引号路径）。
- 黑名单自检（`dsh-orchestrator`、`PTC模式`、`PTC`、`run_code`、`dsh-mcp-client`、`file-repo.`（含正则转义形态）、`rtree_snapshot`、`rtree_sync_check`、`rtree_plan`、`rtree_apply`、`rtree_upgrade`、`release-base`、`writeScope`、`.dsh-isolated`）：3 份文档全部 0 命中；`codegraph` 仅出现在 `docs/integrations/codegraph.md` 与两份 README 各自唯一一条指向 `docs/integrations/codegraph.md` 的链接文字中。
- `verify_cli.py` 输出摘要：`Checked 133 CLI mentions across 3 docs` / `CLI SUBCOMMAND AND FLAG CHECK PASSED`（退出码 0）——所有 `rtree` 子命令与命令行参数逐一比对 [叶子 08 CLI 详档](<08-cli-and-mcp.md>) 子命令树，无臆造参数；`validate` 未使用任何 `diff` 参数，退出码 `0/1/2` 语义与详档一致。

[M14 阶段详档](<_stage.md>) · [ADR-0013](<../../.decisions-files/0013-v3-architecture-and-oss-rebuild.md>)
