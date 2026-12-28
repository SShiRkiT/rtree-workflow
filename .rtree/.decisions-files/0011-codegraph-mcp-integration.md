# ADR-0011：CodeGraph MCP 标准接入

**状态：** Superseded by [ADR-0013](<0013-v3-architecture-and-oss-rebuild.md>)\
**日期：** 2026-12-24
**决策者：** rtree-workflow 维护者
**回退基线：** 409ab86b02d063623706d67538e0b7ee0d9a64dc

## 背景

CodeGraph 提供项目代码图谱查询 MCP，可减少跨模块结构问题的重复源码探索。rtree 项目需要把它作为标准工作能力直接提供给 Agent，但不把 CodeGraph 实现嵌入 rtree_workflow Python MCP 服务；项目环境负责安装 CLI、建立索引并启动 stdio MCP。

## 决策

1. 将 CodeGraph 纳入 rtree 规范和模板配置示例，作为项目的标准 MCP 能力；不把 CodeGraph 实现复制进 rtree_workflow。
2. DSH 配置使用一个 `@deepseek-ai/dsh-mcp-client` 行：`serverName: codegraph`、`transport: stdio`、`command: codegraph`、`args: ["serve", "--mcp"]`。已有同名 server 时复用该配置，避免重复注册。
3. 按 rtree 初始化项目后执行 codegraph init --local-only 创建本地索引；.codegraph/ 是本地生成物，保持忽略，不纳入发布树。每个 worktree 独立初始化索引。
4. MCP 默认暴露 `codegraph_explore`；额外工具通过 `CODEGRAPH_MCP_TOOLS` allowlist 按需启用，并遵循宿主授权规则。CodeGraph 配置范围应排除 `.rtree/`、`.dsh-orchestrator/`、`.deja/`、虚拟环境及构建目录。
5. 接入指引与 MCP 配置示例纳入 rtree 模板和日常 Skill；`.codegraph/` 在项目根忽略，并由 `publish_policy` 硬拒绝规则阻止进入 `repo-publish`。不修改 Python MCP 接口实现。

## 影响与回退

CodeGraph CLI、索引和 MCP 进程仍由项目环境提供；没有索引时 Agent 按 rtree 基础工具工作。移除 DSH MCP 配置即可停止连接，项目索引按项目自身操作清理。若未来自动化安装或升级 CodeGraph，需补充版本兼容和门禁设计。

## 验收依据

- CodeGraph 上游 DSH 集成以 @deepseek-ai/dsh-mcp-client 的 stdio 配置启动 codegraph serve --mcp。
- codegraph init --local-only 用于在本地创建索引；索引数据库位于 .codegraph/。
- 工作流规范、模板配置和忽略规则说明了标准接入、最小工具权限、索引不跟踪和每个 worktree 独立初始化。

[决策索引](<../DECISION.md>) · [日常 Skill](<../../skills/rtree-workflow/SKILL.md>)
