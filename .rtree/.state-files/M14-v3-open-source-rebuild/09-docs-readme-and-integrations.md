# M14 09 · 双语 README 与可选扩展集成文档

**状态：** `[ ]` 待办\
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

[M14 阶段详档](<_stage.md>) · [ADR-0013](<../../.decisions-files/0013-v3-architecture-and-oss-rebuild.md>)
