# M04 / 03：恢复 MCP 纯净发布预演参数

**状态：** `[x]` 已完成（回归修复与测试通过；独立工作树的工作流校验阻塞见下）。\
**任务标识：** `03-fix-mcp-publish-dry-run`。\
**决策依据：** [ADR-0006](<../../.decisions-files/0006-continuous-sync-gates-and-diff-check.md>)；延续 [M04 阶段验收](<_stage.md>) 的协议描述符门禁。

## 根因与修复

M04 的 `bb48fc84` 精简 MCP 描述符时误删 `rtree_publish.inputSchema.properties.dry_run`。引擎仍支持该布尔参数，但 MCP 按 Schema 拒绝未声明的参数，导致照 Skill 预演的调用返回 `-32602 Unknown argument: dry_run`。

- [MCP 描述符](<../../../src/rtree_workflow/mcp_server.py#L106-L117>)恢复布尔 `dry_run`，保留非空描述与 `additionalProperties: false`。`strategy` 以原有字符串 `enum` 表达相同的取值约束，不重复声明 `type: string`。
- [MCP 参数校验](<../../../src/rtree_workflow/mcp_server.py#L147-L169>)拒绝空白 `path` 及已提供的空白 `expected_fingerprint`、`message`，不扩大 Schema。
- [rtree-init Skill](<../../../skills/rtree-init/SKILL.md#L18-L32>)补齐 `rtree_validate.diff` 与第九个只读工具 `rtree_sync_check`。
- [参数契约测试](<../../../tests/test_cli_mcp_v2.py#L189-L283>)验证 9 个 MCP 工具与 Engine 的公开签名和必填参数一致；显式适配 `root` → `path`，豁免 `rtree_validate.check_diff` 和 `rtree_upgrade.migrate_to_v2`。覆盖 `dry_run` 省略、`true`、`false` 及非布尔值，也覆盖空白参数的 `-32602` 响应。[协议测试](<../../../tests/test_protocol.py#L89-L113>)继续逐一核验完整描述符预算、非空描述和严格参数表。

## 验收

| 检查 | 实测结果 |
| --- | --- |
| `git diff --check` | 退出 0，零输出。 |
| `PYTEST_ADDOPTS='-p no:cacheprovider --capture=sys --tb=short' python -m pytest -q </dev/null` | 使用 `PYTHONPATH=src` 载入独立工作树源码；退出 0，`90 passed, 602 warnings in 105.51s`，警告为第三方 `pytest_asyncio` 弃用提示。 |
| `python -m rtree_workflow validate . --json` | 独立工作树退出 1、`ok: false`、`warnings: []`：缺少未跟踪且被忽略的受管资产 `.rtree/.scratch/.gitignore`。指定 `PYTHONPATH=src` 时，独立工作树的 CRLF 模板另导致 `pre-merge-commit`、`pre-push` 和模板清单 SHA256 漂移。母库主工作区的未变更基线退出 0，`ok: true`、`errors: []`、`warnings: []`；合回后由主代理复验实际变更。 |
| `python -m rtree_workflow sync-check . --json` | 使用 `PYTHONPATH=src`，退出 0、`ok: true`；5 项变更、1 条低优先级建议：特性分支暂缓改总索引，合回后再同步。 |
| MCP 实际 `tools/list` 响应 | `rtree_publish` 紧凑 JSON 349 UTF-8 字节，保守正则 147、`len(utf8)//3` 为 116；9 个工具两项均严格小于 150。 |

本分支未修改[总状态索引](<../../STATE.md>)，未提交或推送。写后审计基线：`29ed1f5f-fae0-4a88-b9c8-951d060f0f8d`。
