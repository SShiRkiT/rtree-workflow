# M10 · validate(diff) 复用 sync 审计结果

**状态：** `[x]` 已完成。
**范围：** 条目 `reuse`，仅改 `src/rtree_workflow/engine.py`、新增 `tests/test_validate_reuse.py` 与本详档；不改总索引、其他源码或目标项目。
**基线：** 分支 `dsh-wt/wt-bc1d7b81`，起点 `ef5c1f2`（工作区初始干净）。

## 实施

- 抽取私有 `_sync_report` 构建 sync 返回 JSON；独立 `rtree_sync_check` 仍自行读取清单、分支与变更并产生相同结果。
- `rtree_validate(diff=True)` 仅在有效 v2 清单且 Git 主路径完整完成时，复用同请求的 changes、branch、violations、history_baseline 与状态检查结果；异常、非 Git、旧清单及未完成路径走原 `rtree_sync_check(path)` 兜底。
- 返回结构独立：构建函数复制可变输入，主校验的 errors/warnings/violations 与 sync 报告不共享可变对象；不使用全局缓存，`_publish_gate_errors` 保持独立调用。

## 验收证据

- 实现：`src/rtree_workflow/engine.py` 新增私有 `_sync_report`，由 `rtree_sync_check` 与 `rtree_validate(diff=True)` 共用格式化；`rtree_sync_check` 独立读取不变。`sync_inputs` 仅在清单存在且为 v2、Git 根事实、策略与提交审计及状态检查均完成后赋值；否则（含异常、非 Git、旧 v1 清单）走原 `rtree_sync_check(path)`。报告格式化抛错也回退独立入口。`deepcopy` 隔离 changes/violations/history_baseline，状态列表复制，主校验错误/警告独立生成，无缓存，未改 `_publish_gate_errors`。
- 测试：新增 `tests/test_validate_reuse.py`（8 项），覆盖成功与违规结果对照独立 `rtree_sync_check`、调用计数（validate(diff) 的 `worktree_changes`、`_committed_policy_audit`、工作区审计与两种状态检查各 1 次，`_publish_gate_errors` 保持独立 1 次，独立同步另计）、异常/非 Git/旧 v1 清单回退、报告可变值隔离、历史基线与跨请求可见性。
- 验收命令（工作目录为本 worktree，关闭缓存与字节码写入）：`PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 python -B -m pytest -q -p no:cacheprovider tests/test_validate_reuse.py tests/test_m04_sync_and_validate.py` → exit 0，`21 passed`（仅有第三方 pytest_asyncio 弃用告警）。
- `PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 python -B -m rtree_workflow sync-check .` → exit 0，`ok: true`、`errors`/`warnings`/`violations` 均为空；仅有 1 条低优先级特性分支建议：合回后再同步 `STATE.md`（本叶不改总索引）。`git diff --check` → exit 0。仅做指定定向自检，未跑全套测试、未提交。
