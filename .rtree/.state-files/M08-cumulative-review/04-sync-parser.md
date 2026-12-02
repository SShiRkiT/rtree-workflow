# 04 · 取消状态与模板字段解析修复

**状态：** [x] 已完成

## 目标与边界

- 基线：`a42ab4ddd7d5f2cf08a3d6f4996e82b2e8c48172..abd1b5625be21c790d3f513dfcf7dce4e736777b`。
- 根目标：按既定算法修复状态说明误判与功能模板取消元数据漏读。
- 写入范围：[engine.py](<../../../src/rtree_workflow/engine.py>)、[test_cumulative_sync.py](<../../../tests/test_cumulative_sync.py>) 与本文。
- 总索引由合回验收节点负责同步；本叶不调整模板、旧测试、ADR 或指纹清单。

## 任务树与验收条件

| 叶子 | 依赖 | 操作 | 完成条件 |
| --- | --- | --- | --- |
| 04.1 | 无 | 读取既有状态、模板和接口测试夹具 | 确认入口与兼容边界，登记进行中 |
| 04.2 | 04.1 | 显式开头标记决定状态；无标记时仅取消前缀判取消；允许单个 Markdown 项目符号元数据 | 真实 Markdown 经公开接口覆盖标记、文本与模板字段 |
| 04.3 | 04.2 | 定向测试、差异与同步核验 | 新增回归及原接口/同步测试通过，`git diff --check` 通过 |

## 实施与证据

- 启动同步诊断通过：工作区干净，无需同步提醒。
- 新增测试及本文在基线中尚不存在，按授权创建。
- 原请求的 `tests/test_sync_checks.py` 不存在；通过文件检索确认既有同步测试为 [test_m04_sync_and_validate.py](<../../../tests/test_m04_sync_and_validate.py>)，以其执行定向验收。
- 已实施：开头状态标记决定状态，取消文本仅匹配前缀；显式状态与取消字段兼容单个 `-`、`*`、`+` 项目符号，保留原无项目符号和状态表格。
- 新增 48 项真实 Markdown / 公开接口回归，覆盖标记说明、取消前缀、英文词边界、正文和示例、真实功能模板、缺字段及分支冲突级别。
- 首轮定向测试：32 通过、48 失败，退出码 1；43 项新增断言漏计非 Git 夹具固定提示 `非 Git 仓库，跳过双钩子校验。`，已补显式预期；5 项既有接口测试在 Git 子进程启动时出现 `OSError: [WinError 6] The handle is invalid`，重跑改用有效 stdin 并关闭全局捕获。
- 首轮命令：`PYTHONUTF8=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONDONTWRITEBYTECODE=1 python -m pytest -q tests/test_cumulative_sync.py tests/test_branch_archive_interfaces.py tests/test_m04_sync_and_validate.py -p no:cacheprovider --basetemp /tmp/rtree-m08-agent23-d04dff38`。
- 最终定向验收：80 项通过（新增 48 项、既有 32 项），43.35 秒，退出码 0；通过后不再扩大或重复测试。
- 通过命令：`PYTHONUTF8=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONDONTWRITEBYTECODE=1 python -m pytest -q -s tests/test_cumulative_sync.py tests/test_branch_archive_interfaces.py tests/test_m04_sync_and_validate.py -p no:cacheprovider --basetemp /tmp/rtree-m08-agent23-d04dff38-retry </dev/null`。
- `git diff --check` 通过；实际变更仅为授权三文件，未提交。
- `.rtree/` 同步核验通过：无违规、错误或警告，仅提醒特性分支合回后同步总索引；责任节点为主代理合回验收。
- 额外仓库校验未通过：`.rtree/.state-files/M07-abandoned-branch/05-verification.md:18 Markdown 断链：../../.scratch/.gitignore`；`缺少受管资产：.rtree/.scratch/.gitignore`。文件检索与 `git ls-tree HEAD -- .rtree/.scratch/.gitignore` 均为空，确认属于基线已缺失资产；超出本叶写入范围，交由主代理处理。
