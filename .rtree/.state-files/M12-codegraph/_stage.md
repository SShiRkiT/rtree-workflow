# M12：CodeGraph MCP 标准接入

## 目标

让 rtree 项目按规范向 Agent 提供 CodeGraph MCP 能力，确保本地索引不进入纯净发布，不改动 rtree Python MCP 实现。

## 交付

- ADR-0011 记录 MCP 工具使用与发布隔离决策。
- 三份日常 Skill 同步说明默认 `codegraph_explore`、可选 MCP 工具和 `CODEGRAPH_MCP_TOOLS`。
- `mcp-config.example.json` 提供 DSH stdio 配置；母库 `.gitignore` 忽略本地索引。
- 发布默认策略和硬拒绝检查排除 `.codegraph/**`；`rtree-init` Skill 说明该边界。
- `templates/root/AGENTS.md.tpl:46-55` 追加英文 `codegraph-begin/end` 受管段；`_markdown.py` 新增 `_sync_marked_block` 与 `_find_unfenced_line`，在 `upgrade_root_agents=True` 时补齐或更新该段并保留 CRLF、围栏示例、残缺标记及自定义内容。

## 验收

- 三份日常 Skill 字节一致，MCP 示例是有效 JSON。
- 默认策略及清空项目拒绝列表后，均拒绝根目录和嵌套 `.codegraph` 文件。
- 模板渲染与升级路径定向回归 7 项通过（含 CRLF 保留、围栏示例、过期块更新、残缺标记与幂等）。
- 已在真实旧项目 `D:\AI workstation\Workflow\rtree-ptc-preset` 执行 CLI 升级（写入 `git:info/exclude`、`.rtree/.misc/.skill/rtree-workflow/SKILL.md`、`AGENTS.md`、`.rtree/.manifest.json`）及 `codegraph init --local-only -y`（6 files / 104 nodes / 289 edges），`validate` 与 `sync-check` 均 `ok: true`、`0` 提醒，`AGENTS.md` 55/85 行。
- 已批量对 `D:\AI workstation` 下其余 7 个主仓库（`Cosmetic ingredient database ver3`、`Chaos of Magic Age`、`Smooth Scroll`、`dsh-orchestrator`、`rtree-bash`、`rtree-isoinstance-test/dsh-web`、母库 `rtree-workflow`）执行方案 2（CLI 升级 `--upgrade-root-agents` + 门禁校验 + `codegraph init --local-only -y`），并复核已升级的 `rtree-ptc-preset`；8 个主仓库 `validate` 与 `sync-check` 均 `ok: true`、索引均生效且 `.codegraph/` 不出现在 Git 变更中。其中 `Chaos of Magic Age` 从模板 2.0.0 升级后按策略补登记已有未跟踪目录 `.deja`、`.dsh-orchestrator`、`.godot`（`registered_root_entries` 与 `deny_paths`）；15 个临时 worktree 未改动；各仓库均未执行 Git 提交或推送。
- `rtree_sync_check` 与 `rtree_validate` 无错误。
- 不改动 rtree Python MCP 接口实现。

[ADR-0011](<../../.decisions-files/0011-codegraph-mcp-integration.md>) · [STATE.md](<../../STATE.md>)
