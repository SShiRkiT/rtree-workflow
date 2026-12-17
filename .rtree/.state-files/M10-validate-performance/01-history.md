# M10-validate-performance / 01-history

- 状态：`[x]` 定向验收通过，已合回主线 `d16c77f`。
- 基线：`ef5c1f277efb51e859edf7a5c0229803e8d425ce`（`dsh-wt/wt-61a39496`），开工时仅已有 `src/rtree_workflow/git_ops.py`；`tests/test_batch_history.py` 尚未创建。
- 范围：只修改 `src/rtree_workflow/git_ops.py`，新增 `tests/test_batch_history.py`，并维护本详档；不改总索引、不改其他条目、不提交、不发布。
- 实现：`history_contains_workflow_metadata` 和历史范围审计通过请求局部的 `_TreeBatch` 批量调用 `git cat-file --batch`，每批最多 128 棵；元数据检查只看根树，完整审计只按层批量读取去重后的实际树对象，不读 blob，不展开 gitlink/symlink；每批响应逐项核验 OID、type、size、LF 分隔及无尾随数据，二进制树按 40/64 位 OID 推导宽度并校验模式、名称及排序；缺失或损坏对象及 Git 失败均报 `WorkflowError`。`audit_tree` 保留原单树 `ls-tree` 路径，两者共用 `_audit_tree_entries`，保留历史豁免分段内去重、跨段重审、元数据固定顺序和违规去重顺序。
- 验证：`PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -B -m pytest -q -p no:cacheprovider --capture=sys tests/test_batch_history.py tests/test_history_baseline_dag.py` → `32 passed in 62.31s`，退出码 0。回归含真实 Git 的 SHA-1/SHA-256、空根、嵌套、特殊名称、权限/符号链接/gitlink、缺失引用 blob、历史豁免与项目策略对照、损坏/缺失回包、260 棵树按 128 分块及 Git 调用数不随树线性增长；不改弱原有 DAG 测试。
- 环境与限制：目标测试最初开启第三方 pytest 自动加载时，Windows `subprocess.run` 在 `DuplicateHandle` 抛出 `OSError: [WinError 6] The handle is invalid`（退出码 1）；设置 `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1` 与 `--capture=sys` 后通过。本次未运行全套测试、未生成独立全库耗时数据。
- 同步：`PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 python -B -m rtree_workflow sync-check .` 通过（退出码 0），零违规零警告；仅 1 条「特性分支暂缓改总索引」低优先级提醒，合回后由主代理同步 `STATE.md`。`git diff --check` 退出码 0（仅有既有 CRLF→LF 规范化提示）。最终工作区恰为上述三个授权路径。
