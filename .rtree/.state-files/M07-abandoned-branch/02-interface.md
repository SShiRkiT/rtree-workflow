# 02-interface · 废弃归档接口与校验

**状态：** `[x]` 接口叶实现与定向验收已完成；核心集成待统一合回。\
**基线：** `f00c8e6f`。\
**契约：** [00-contract](<00-contract.md>) 与 [ADR-0009](<../../.decisions-files/0009-abandoned-branch-archive.md>)。

## 实际改动

- [Engine](<../../../src/rtree_workflow/engine.py>) 与[包入口](<../../../src/rtree_workflow/__init__.py>) 新增 `abandon_branch`。Engine 先执行既有 Git 根目录检查，再延迟导入核心 API；沿用既有异常回执。原 `archive_branch` 签名、透传与结果未改。
- [CLI](<../../../src/rtree_workflow/cli.py>) 新增 `abandon-branch [path] --branch --reason [--superseded-by] [--confirmed --confirm-token]`，默认预览；正式执行缺令牌时仍交由核心拒绝。
- [MCP](<../../../src/rtree_workflow/mcp_server.py>) 新增 `rtree_abandon_branch`，保留六参数与前三必填约束；拒绝额外参数、空字符串及错误类型。Schema 保留所有类型、必填列表和 `additionalProperties=false`，非空规则留在运行时验证，不增加 `dry_run`。
- inspect 新增 `branch_archives` 与 `branch_archive_diagnostics`；validate 合入 inventory 的 errors/warnings/info。保留 `check_diff=True` 下的既有 info 结构及 M06 公开历史审计路径，不向公开历史审计追加 archive 引用，也不在接口层拒绝合法 legacy/unclassified、同名重建分支或研发接纳的新尖端。
- 显式 `[-]` 优先识别为取消。只对 STATE 标记取消或详档明确取消的节点检查状态、非空取消原因与完整 abandoned 引用（允许拟归档引用），生成同步提醒；状态冲突沿用特性分支 warning、主线 error。合法取消无需验收成功证据；历史未明确取消的无分支详档不增加字段要求。可选 ADR 关联继续使用既有断链/决策状态核验。

## 定向验证证据

运行 [test_protocol](<../../../tests/test_protocol.py>)、[test_cli_mcp_v2](<../../../tests/test_cli_mcp_v2.py>) 和新增 [test_branch_archive_interfaces](<../../../tests/test_branch_archive_interfaces.py>)：

```text
PYTHONPATH='src;tests' <runtime-python> -m unittest test_protocol test_cli_mcp_v2 test_branch_archive_interfaces -v
Ran 37 tests in 5.741s
OK (skipped=3)
```

- 34 项通过，3 项因独立核心模块未在本工作树出现而显式跳过。覆盖 CLI/MCP 参数透传、10 工具 Schema/签名一致性、缺失/空白/错误类型/额外参数、旧归档完整回执与两个真实 Git 祖先门禁、归档诊断透传、公开历史审计边界、取消节点合法/缺因/缺引用/缺状态/状态冲突、历史详档兼容与 ADR-0008 状态一致性。
- 真实 stdio 输出的全部 10 个完整工具描述符及 instructions 均通过两种严格 `<150` 门禁；新工具 descriptor 的正则计数为 **149**，UTF-8 字节数整除 3 为 **118**。未放宽预算或删除安全参数。
- `git diff --check` 通过（Git 仅提示既有 CRLF 后续会归一为 LF）。新增测试按 PEP 8 行宽整理。临时仓库均由 Python `tempfile.TemporaryDirectory` 取得 Windows 原生绝对路径。
- 当前 runtime Python 不含 pytest，首次尝试报告 `No module named pytest`，因此使用标准库 unittest 执行现有测试类；未安装依赖或扩大测试范围。

## 待统一集成与基线限制

- 三项待合回测试：延迟导入核心后的参数/异常适配、真实预览令牌门禁与正式废弃事务、依赖 Git inspect 的原 apply/upgrade 接口集成。已保留真实集成测试及明确 skip 原因；没有创建假核心模块，也没有 mock 核心事务成功。
- 核心叶已确认预览回执顶层令牌名为 `confirm_token`（附注 JSON 才使用 `plan_fingerprint`）；待合回真实测试按此前者取值。inventory 契约为 records/errors/warnings/info，当前无未解决的公共契约分歧。
- 启动与收尾工作流校验均仅报告 `缺少受管资产：.rtree/.scratch/.gitignore`。该基线缺失不在本叶写入范围，由合回验收节点处理。收尾 `rtree_sync_check` 为 `ok=true`、无 errors/warnings，仅给出特性分支合回后同步总索引的一条 low 提醒。
- 未修改核心新模块、Git 操作、门禁、模板或全局索引；未 push、合回、发布或升级。
