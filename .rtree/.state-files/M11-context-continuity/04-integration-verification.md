# M11 E · 母库集成与终验

**状态：** `[x]` 母库已收口；定向回归与失败复验通过。全量回归中途由用户终止，未取得完整结果。

## 交付范围

- `rtree-workflow` 工作区，集成基准 `c863cfc1e8538f80d85fd43bb54917aaa0eb3b63`。阶段回退基线见[阶段详档](<_stage.md>)。
- [日常规范](<01-daily-skill.md>)、[契约测试](<02-behavior-contract-tests.md>)与[入口和术语](<03-entrypoints-terms.md>)共同落实 [ADR-0010](<../../.decisions-files/0010-context-lifecycle-and-continuity.md>)。状态模板同步了历史归并规则。总索引保留每个阶段的入口。
- 未改 Python 引擎、MCP 接口或发布策略。未安装到用户目录，未发布。八项走查不是 BC 或真实宿主的端到端测试。

## 指纹与定向回归

入口模板用引用式链接 `daily-skill`，避免升级时误删日常规范路由。定向初跑 35 项通过，3 项因入口指纹过期失败。经确认用 MCP 刷新母库受管指纹，复查升级预览无待改项。三份规范均为 LF，字节核对见 [B 的记录](<01-daily-skill.md>)。

Windows Git Bash 下使用以下命令，避免捕获系统句柄和生成仓库缓存。定向测试在命令的重定向前追加下列四个文件，全量不指定文件。

```bash
PYTHONDONTWRITEBYTECODE=1 PYTHONUTF8=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest -p no:cacheprovider -q --capture=sys --tb=short -rs </dev/null
```

- `tests/test_state_focus_dedup.py`
- `tests/test_templates_v2.py`
- `tests/test_cumulative_line_endings.py`
- `tests/test_m11_context_continuity.py`

刷新后定向复验：`38 passed in 45.07s`，退出 0。

## 全量回归与复验

- 全量收集 457 项。初跑约三分之一处出现 3 项失败：`tests/test_cumulative_line_endings.py::test_delivered_lf_contract_in_real_clone[true|input|false]`。
- 原因：该夹具按 `git ls-files` 复制已跟踪文件；新增的 M11 详档与测试尚未登记，克隆后状态文档指向缺失文件。
- 处理：`git add --intent-to-add` 登记 5 个新文件，仅登记路径，未暂存内容。全量进程随后被用户中途终止，未重启。
- 复验：上述三参数 `3 passed in 31.68s`，退出 0。未取得全量完整结果，历史全量记录见 [M10 验收](<../M10-validate-performance/_stage.md>)。

## 门禁与卫生

- 阶段关闭后先运行 `rtree_sync_check`：`ok=true`，检测到 19 项工作区变更，0 条同步提醒，`errors`、`warnings`、`violations` 均为空。
- 再运行 `rtree_validate`：`ok=true`，`errors`、`warnings`、`violations` 均为空；`STATE.md` 21 行、`AGENTS.md` 37 行、`DECISION.md` 18 行，均在限内；66 个 Markdown 文件；双钩子指纹与受管一致。
- `git diff --check` 通过；仓库根无 `.pytest_cache/`，测试未在仓库根生成运行态目录。
