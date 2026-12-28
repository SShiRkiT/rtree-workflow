# M14 08 · CLI 短命令、可读输出与 4 工具自解释 MCP

**状态：** `[ ]` 待办\
**波次 / 依赖：** Wave 4（依赖 [叶子 06](<06-skill-installer.md>)、[叶子 07](<07-engine-setup-validate-fold.md>)；与 [叶子 09](<09-docs-readme-and-integrations.md>) 并行）\
**决策依据：** [ADR-0013](<../../.decisions-files/0013-v3-architecture-and-oss-rebuild.md>)\
**回退基线：** `b22d1e71a2ef9d2bfcba963643fee10388b1d956`

## 唯一写入范围（Write Scope）

- `src/rtree_workflow/cli.py`
- `src/rtree_workflow/mcp_server.py`
- `src/rtree_workflow/__main__.py`
- `mcp-config.example.json`
- 本详档 `.rtree/.state-files/M14-v3-open-source-rebuild/08-cli-and-mcp.md`

## 交付规格与接口契约

1. **CLI 全面重构（`cli.py` 与 `__main__.py`）**
   - 入口名称支持 `rtree`（主短命令）与 `rtree-workflow`（兼容入口），全局与子命令均支持 `--json`。
   - **完整子命令树：**
     - `rtree inspect [path]`
     - `rtree setup [path] [--lang en|zh] [--dry-run] [--no-hooks] [--no-git] [--publish-branch NAME] [--converge-publish-branch] [--migrate-root NAME ...] [--exempt-root NAME ...]`
       - 当 `rtree_setup` 返回 `needs_decision: True` 且非 `--json`、且 stdin/stdout 为 TTY 时，交互式询问用户对每个冲突混淆目录选择 `[m]igrate into .rtree/ / [e]xempt in place / [a]bort` 后继续执行；非 TTY 或 `--json` 时返回退出码 `2` 并附决策字段供 Agent 询问用户。
     - `rtree validate [path]`（无 `--diff` 参数）
     - `rtree publish [path] [-m/--message MSG] [--version VER] [--source REF] [--upstream-commit REF] [--strategy ff_only|allow_clean_merge] [--allow-dirty] [--dry-run]`
     - `rtree push [path] <remote> [--version VER] [--remote-branch NAME] [--dry-run]`
     - `rtree branch close [path] --branch NAME --mode merged|abandoned [--reason TEXT] [--superseded-by REF] [--keep-tag] [--dry-run] [--confirmed] [--confirm-token TOKEN]`
     - `rtree state fold [path] [--keep-recent N] [--dry-run]`
     - `rtree install-skills [--target claude|cursor|codex|gemini|all ...] [--project PATH] [--dir PATH] [--dry-run]`
     - `rtree mcp`
   - **默认人类可读输出（英文）：**
     - 不传 `--json` 时输出清晰分组摘要（状态图标/标签如 `OK`/`FAIL`/`WARN`、变动文件、错误、温和提醒、下一步建议命令），不再默认刷满屏 JSON；
     - 传 `--json` 时严格输出单份合法 UTF-8 JSON（零额外前缀文本），退出码规范：`0` 成功、`1` 失败、`2` 需确认/需决策（`needs_confirmation` 或 `needs_decision`）。

2. **可选极薄 4 工具 MCP Server（`mcp_server.py`）**
   - **精确保留 4 个工具：**
     1. `rtree_inspect(path)`
     2. `rtree_validate(path)`
     3. `rtree_publish(path, message?, source?, version?, upstream_commit?, strategy?, allow_dirty?, dry_run?)`
     4. `rtree_close_branch(path, branch, mode, reason?, superseded_by?, keep_tag?, dry_run?, confirmed?, confirm_token?)`
   - 彻底移除 6 个旧工具（`rtree_plan`、`rtree_apply`、`rtree_upgrade`、`rtree_snapshot`、`rtree_sync_check`、`rtree_archive_branch`、`rtree_abandon_branch`）。
   - **`path` 始终保持必填：** 绝不默认取常驻服务 `cwd`；缺失时返回清晰 `-32602` 报错及参数格式示例（如 `Missing required argument 'path' (absolute path to target project root).`）。
   - **自解释英文描述符（预算 ~300–400 tokens）：**
     - `initialize.instructions` 简洁说明 CLI-first + 4 工具分工（英文）；
     - 每个工具与关键参数都写清用途、约束与安全流（如 `publish` 的 `dry_run` 与必填 `message`、`close_branch` 的 `merged` 免 `merge_commit` 与 `abandoned` 需预览令牌），脱离 Skill 也能一次调对。

3. **清理 `mcp-config.example.json`**
   - 删除捆绑的 `codegraph` MCP 配置段，仅保留纯 `rtree-workflow` 配置（推荐直接用安装后的 `rtree-mcp` 命令，并在文档中说明 `python -m rtree_workflow mcp` 替代写法），不再含硬编码 `/absolute/path/to/...` 踩坑陷阱。

## 验收条件与命令

1. `rtree --help`、`rtree setup --help`、`rtree branch close --help`、`rtree state fold --help`、`rtree install-skills --help` 全部正常退出 0 且为清晰英文。
2. 通过 stdio JSON-RPC 脚本调用 `tools/list` 确认：
   - 精确返回 4 个工具：`rtree_inspect`、`rtree_validate`、`rtree_publish`、`rtree_close_branch`；
   - 4 个工具 `required` 均含 `"path"`，省略 `path` 返回 `-32602` 清晰指引；
   - 描述总预算符合 ~300–400 tokens 范围且全英文自解释。
3. `mcp-config.example.json` 为合法 JSON 且不含 `codegraph`。
4. 回报改动摘要与验证输出，更新本详档状态。

[M14 阶段详档](<_stage.md>) · [ADR-0013](<../../.decisions-files/0013-v3-architecture-and-oss-rebuild.md>)
