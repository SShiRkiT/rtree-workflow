# M14 08 · CLI 短命令、可读输出与 4 工具自解释 MCP

**状态：** `[x]` 已交付\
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

## 交付证据与最终 CLI/MCP 契约清单

**交付状态：** `[x]` 已交付（Wave 4，与叶子 09 并行完成）。

### 1. 实改文件与自测证据

- 修改文件（严格在写域内）：`src/rtree_workflow/cli.py`（全量重构 v3 CLI）、`src/rtree_workflow/mcp_server.py`（4 工具自解释 MCP）、`src/rtree_workflow/__main__.py`（统一委托 `cli.main`）、`mcp-config.example.json`（去除 codegraph 与硬编码 PYTHONPATH）、本详档。未修改 `pyproject.toml` / `engine.py` / `README*` 等写域外文件。
- 入口点兼容：`cli.main(argv: Sequence[str] | None = None) -> int` 与 `mcp_server.main(argv: Sequence[str] | None = None) -> int` 均为可直接无参调用的入口函数（默认读取 `sys.argv[1:]`），匹配 `pyproject.toml` 注册的 `rtree` / `rtree-workflow` / `rtree-mcp`。
- 自测脚本位于 `.rtree/.scratch/.tmp/leaf08/`（测完已删除整个目录）；所有测试 Git 仓均建在 `tempfile.TemporaryDirectory()` 系统临时目录并在退出时自动清理，母库未做任何 `git init` / `commit` / `checkout`。
- 实测通过项：
  - `python -B -m py_compile src/rtree_workflow/cli.py src/rtree_workflow/mcp_server.py src/rtree_workflow/__main__.py` 退出码 0。
  - `rtree --help` 及 `setup` / `validate` / `publish` / `push` / `branch close` / `state fold` / `install-skills` / `mcp` 的 `--help` 全部退出码 0 且全英文；`validate --diff` 报 unrecognized argument 退出码 2，`--help` 中无 `--diff`。
  - 系统临时空仓 `rtree setup <tmp> --json` 返回 `ok: true`（退出码 0），`rtree validate <tmp> --json` 返回 `ok: true`（退出码 0）；`--json` 输出（含全局前置 `--json` 与后置两种位置）均可被 `json.loads` 完整解析且 stdout 零杂文本；不带 `--json` 输出 `OK setup` 分组摘要、`Changes` / `Tips` / `Next` 建议。
  - 根目录含 `.tmp/` 的旧仓首次 `rtree setup <tmp> --json`（管道/重定向非 TTY）立即返回退出码 `2`，JSON 含 `needs_decision: true` 与 `root_conflicts`（不阻塞读 stdin）；传 `--exempt-root .tmp` 与 `--migrate-root .tmp` 均退出码 0 并通过 `validate`；同传 `--migrate-root` 与 `--exempt-root` 同名项时返回清晰英文冲突报错（`--json` 为 `ok:false` 退出码 1，非 TTY 下无 Traceback）；模拟 TTY 输入 `m` 可交互迁移成功。
  - 未合入分支 `branch close --mode abandoned` 未加 `--confirmed` 退出码 `2`，返回 `needs_confirmation: true` 与 `confirm_token`（`--dry-run` 预览同样返回 `needs_confirmation: true` 与同一 token，退出码 `2`）；随后加 `--confirmed --confirm-token <token>` 退出码 `0` 成功创建归档 Tag 并删除分支；`mode=merged` 无需确认直接退出码 `0`。
  - `publish`：`--dry-run` 退出码 `0`；不带 `-m` 正式发布退出码 `1`；带 `-m` 与 `--version` 正式发布退出码 `0`；`push <remote> --dry-run` 正常返回结构化结果。
  - `install-skills --target all --project <tmp> --dir <tmp> --dry-run --json` 与 `install-skills --dir <tmp> --dry-run --json` 返回 `ok: true` 且 dry-run 不创建目录。
  - stdio JSON-RPC 冒烟（同时验证 `python -B -m rtree_workflow.mcp_server` 与 `python -B -m rtree_workflow mcp` 两种启动方式，兼容换行帧与 `Content-Length` 帧）：`initialize` 含英文 `instructions`（CLI-first 分工）；`tools/list` 精确返回 4 个工具名（集合相等）；4 个工具 `inputSchema.required` 均含 `"path"`；逐一省略 `path` 调用 `tools/call` 均返回 JSON-RPC `-32602`，message 含 `path` 与示例 `{"path": "/abs/path/to/project"}`；对合法仓调用 `rtree_validate` 与 `rtree_inspect` 返回 `ok: true`，对 `rtree_close_branch` 调 `mode="merged"` 成功删除测试分支。
  - `mcp-config.example.json` 可被 `json.loads` 解析，全文不含 `codegraph`，不含 `/absolute/path/to` 陷阱；推荐使用 `rtree-mcp` 命令，并在 `_comment` 字段说明 `python -m rtree_workflow mcp` 替代方式。

### 2. 完整 CLI 子命令与参数契约

全局及所有子命令（含二级子命令）均支持 `--json`；`rtree` 与 `rtree-workflow` 共用 `cli.main`；`python -m rtree_workflow <子命令...>` 等价于 `rtree <子命令...>`；`python -m rtree_workflow mcp` 直接启动 stdio MCP server。

- `rtree inspect [path]`
- `rtree setup [path] [--lang en|zh] [--dry-run] [--no-hooks] [--no-git] [--publish-branch NAME] [--converge-publish-branch] [--migrate-root NAME ...] [--exempt-root NAME ...]`
  - `--migrate-root` 与 `--exempt-root` 组装为 `root_resolutions: {name: "migrate" | "exempt"}`（内部 key 大小写不敏感；同名同时出现在两组或重复冲突时由 CLI 报英文 `WorkflowError` 并返回 `ok:false` / 退出码 1）。
  - 仅当返回 `needs_decision: true` 且未传 `--json` 且 `sys.stdin.isatty()` 与 `sys.stdout.isatty()` 同时为真时，逐项交互提示 `[m]igrate into .rtree/ / [e]xempt in place / [a]bort` 并合并已有 `root_resolutions` 重调 `rtree_setup`；选 `abort` 或 EOF 则输出未执行摘要并返回退出码 `2`。
- `rtree validate [path]`（无 `--diff`）
- `rtree publish [path] [-m/--message MSG] [--version VER] [--source REF] [--upstream-commit REF] [--strategy ff_only|allow_clean_merge] [--allow-dirty] [--dry-run]`（`--strategy` 默认 `ff_only`）
- `rtree push [path] <remote> [--version VER] [--remote-branch NAME] [--dry-run]`
- `rtree branch close [path] --branch NAME --mode merged|abandoned [--reason TEXT] [--superseded-by REF] [--keep-tag] [--dry-run] [--confirmed] [--confirm-token TOKEN]`
- `rtree state fold [path] [--keep-recent N] [--dry-run]`（`--keep-recent` 默认 `2`）
- `rtree install-skills [--target claude|cursor|codex|gemini|all ...] [--project PATH] [--dir PATH] [--dry-run]`
- `rtree mcp`（启动 stdio MCP server）

### 3. 输出与退出码语义

- 默认（无 `--json`）：精炼英文可读摘要，首行 `OK`（退出码 0）/ `WARN`（退出码 2，需决策或确认）/ `FAIL`（退出码 1），附分组键值、变更列表、错误、`Warnings` / `Tips` 与 `Next` 建议命令，不刷 JSON。
- `--json`：stdout 严格只输出单份 UTF-8 JSON（`ensure_ascii=False`）并以换行结尾，无任何前缀或提示文本。
- 退出码：
  - `0`：`ok: true` 且无 `needs_confirmation` / `needs_decision`；
  - `1`：`ok: false` 且非需确认/需决策（如校验失败、正式发布缺 `message`、保护分支拒绝关闭、CLI 组装的参数冲突）；
  - `2`：返回 `needs_confirmation: true` 或 `needs_decision: true`（优先于 `ok` 判断，故 `dry_run` 的 `close_branch --mode abandoned` 与未确认的正式关闭均为 2）；argparse 用法错误（如传 `--diff`、缺 `--branch`）同样由 argparse 默认返回 `2`，已在 `--help` 说明。

### 4. 4 工具 MCP 名称、Schema 与描述 Token 实测

- 精确暴露 4 个工具（`additionalProperties: false`），`initialize.instructions` 说明 CLI-first（setup/push/state fold/install-skills 走 CLI，MCP 永不执行远端 push）及 4 工具分工。
- `rtree_inspect`：`required = ["path"]`；`properties` 仅 `path: {type: string}`。
- `rtree_validate`：`required = ["path"]`；`properties` 仅 `path: {type: string}`（无 `diff`）。
- `rtree_publish`：`required = ["path"]`；`properties`：`path`(string)、`message`(string，正式运行必填，描述中明示)、`source`(string)、`version`(string)、`upstream_commit`(string)、`strategy`(enum `["ff_only", "allow_clean_merge"]`, default `ff_only`)、`allow_dirty`(boolean, default `false`)、`dry_run`(boolean, default `false`)。
- `rtree_close_branch`：`required = ["path", "branch", "mode"]`（注：规范特别要求 `path` 必填，同时 `branch` 与 `mode` 在底层 `rtree_close_branch` 亦为必填关键字参数，故一并列入 `required`）；`properties`：`path`(string)、`branch`(string)、`mode`(enum `["merged", "abandoned"]`)、`reason`(string)、`superseded_by`(string)、`keep_tag`(boolean, default `false`)、`dry_run`(boolean, default `false`)、`confirmed`(boolean, default `false`)、`confirm_token`(string)。
- 参数校验：非 dict 参数、缺失/为 `null`/纯空白的 `path`、缺失其他 `required` 项、未知参数、类型不符、枚举越界均抛 JSON-RPC `-32602` 错误；缺 `path` 消息示例：`Missing required argument 'path' (absolute path to target project root). Example: {"path": "/abs/path/to/project"}`。
- 描述长度实测（`chars / 4` 粗估 tokens）：4 个工具顶层 `description` 合计 **1440 字符 ≈ 360 tokens**（`rtree_inspect` 292、`rtree_validate` 360、`rtree_publish` 406、`rtree_close_branch` 382 字符），落在 ~300–400 tokens 预算内；若把 `properties.*.description` 字段说明一并计入约 721 tokens，再含 `instructions` 约 775 tokens。全英文自解释。

### 5. 上游接口观察与给 Wave 5 测试的注意事项

1. **入口点未重装风险**：本机未针对 v3 `pyproject.toml` 重新 `pip install -e .` 时，shell 中 `rtree` / `rtree-mcp` 命令可能不存在或指向旧安装。Wave 5 测试统一用 `python -B -m rtree_workflow <子命令...>` 与 `python -B -m rtree_workflow.mcp_server`（或 `python -B -m rtree_workflow mcp`），并通过 `PYTHONPATH` 指向 `src/` 确保导入当前源码。
2. **测试仓位置**：所有 Git 集成测试仓必须建在 `tempfile.TemporaryDirectory()` 等系统临时目录；切勿在母库内未 `git init` 的子目录里跑 setup/publish，否则 `git_ops` 会向上发现母库 `.git`。
3. **`install_skills` 上游行为（非 CLI bug，未改上游）**：`install_skills(targets=[...], project_root=None, custom_dir=...)` 中，`targets` 非空而 `project_root=None` 时，宿主目标目录仍会落到 `Path.home()`（见 `skill_installer.py:139` 与 `:232`——`custom_dir` 非 None 不会抑制 `selected` 宿主目标安装）；本机 `C:\Users\srtsh\.claude` 是指向别处的 junction，导致 `--target all --dir <tmp>` 不带 `--project` 时被上游安全检查拒绝并返回 `ok: false`（退出码 1）。Wave 5 测试 `--target all` 时应传 `--project <系统临时目录>`，或单独测 `install-skills --dir <系统临时目录>`（不传 `--target`，此时 `selected` 为空，只写 `custom_dir`）。
4. **`close_branch` 返回语义**：`mode="abandoned"` 的 `dry_run=True` 返回 `ok=True, needs_confirmation=True`；未确认正式执行返回 `ok=False, needs_confirmation=True` 并附 `confirm_token`；`reason` 必填非空（由 `branch_archive` 校验，空时返回 `ok=False` + `error`）。
5. **`rtree_validate` / `rtree_push` 参数**：`rtree_validate` 无 `diff` 参数；`rtree_push(path, remote, *, remote_branch=None, version=None, dry_run=False)` 中 `remote` 在 Python 层位置或关键字均可（默认 `"origin"`），CLI 将 `<remote>` 设为必填位置参数。

