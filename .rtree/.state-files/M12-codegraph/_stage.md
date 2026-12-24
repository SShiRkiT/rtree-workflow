# M12：CodeGraph MCP 标准接入

## 目标

让 rtree 项目按规范为 Agent 提供 CodeGraph 代码图谱 MCP 能力，保留项目本地索引，并避免改动 rtree Python MCP 实现。

## 交付

- ADR-0011 记录标准接入决定。
- 日常 Skill 三份副本一致，说明 DSH stdio 配置、本地索引初始化、worktree 隔离与工具权限。
- `mcp-config.example.json` 包含 CodeGraph server 示例；母库忽略本地 `.codegraph/`。

## 验收

当前正在完成母库受管指纹同步与最终校验。

- `rtree_sync_check` 与 `rtree_validate` 无错误。
- 三份 Skill 内容一致，配置示例为有效 JSON。
- `rtree-ptc-preset` 仅跳过身份敏感工具的 shadow 注册，保留已有描述构建器；Node 语法检查通过。
- 不改 rtree Python MCP 接口实现。

[ADR-0011](<../../.decisions-files/0011-codegraph-mcp-integration.md>) · [STATE.md](<../../STATE.md>)
