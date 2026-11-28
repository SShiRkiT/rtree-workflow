# M05 / 05：CLI 与 MCP 协议集成验收

**状态** `[x]` 已完成协议验收。

在仓外临时 Git 仓库用现有 CLI `plan` 的指纹调用 MCP `rtree_apply`，随后提交项目策略。测试会在结束时清理各自的临时仓库。

- 提交事故路径 `docs/zh/future-node-1-superagent-adaptation.md` 后，CLI `validate --diff`、`publish --dry-run`、正式 `publish` 都返回 1。MCP 响应的 `isError` 为 `true`，JSON 文本和 `structuredContent` 一致。各次操作前后全部引用和 Tag 相同。
- 空的根 `.scratch/` 和使用 `.gitignore: *` 的根 `.agents/`、`.dsh-isolated/` 均未出现在 Git 状态中。CLI `sync-check` 和 `validate --diff` 仍报告三个根条目的硬禁错误并返回 1，MCP 的结构化回执与 CLI 一致。
- 移走事故文件并准备干净树后，CLI 预演与 MCP 正式发布返回相同的完整清单、来源、树、父提交、Tags 和审计对象。Git 核验实际树为 4 个文件，包含 README、`docs/adr/`、`docs/releases/` 和 `lib/` 下的公开文件。增、删、改各 1 个。正式发布仅推进 `repo-publish` 并新增成对的版本 Tag。
- 旧 `template_version=2.0.0`、`git_model=v2` 无策略清单返回升级提示。CLI 和 MCP 的升级预演一致，工作区、清单字节和引用保持原状。正式升级补齐策略并保留 `git_model=v2`，两种协议复验通过。提交新清单后发布预演恢复，回执指向提交中的可信策略。

首轮 18 项通过、3 项失败。无 Git 目录的 `sync-check` 重复调用了 `current_branch`，CLI 返回 1，MCP NDJSON 和 Content-Length 两种传输均返回 `isError=true`。引擎叶删除无条件的重复调用后，复跑 21 项全部通过，包含既有 `local_exclude` 用例。验收命令为 `python -m pytest -p no:cacheprovider --capture=sys tests/test_m05_protocol_e2e.py tests/test_cli_mcp_v2.py tests/test_protocol.py`。

已逐字节比较早期未跟踪草稿与正式 ADR，确认一致后清理草稿。决策索引指向正式版本。[ADR-0007](<../../.decisions-files/0007-publication-policy-and-hygiene.md>)

首轮母库验收时，源码 CLI 曾报告引擎详档中的旧草稿链接、两个钩子哈希漂移，以及清单版本、模板哈希和策略过期。处理结果与复验结论见 [M05 阶段验收记录](<_stage.md>)。

[协议端到端测试](<../../../tests/test_m05_protocol_e2e.py>)
