# M08-02：归档核心累计复核

- 状态：`[x]` 主代理审查后的 partial/promisor 检查顺序补强已完成；原 114 pass 证据保留，不重跑五文件，待主代理审查合回。
- 根仓基线：`a42ab4ddd7d5f2cf08a3d6f4996e82b2e8c48172`；功能冻结：`abd1b5625be21c790d3f513dfcf7dce4e736777b`。
- 范围：仅执行主代理确定的修复 B，修改 [git_ops.py](<../../../src/rtree_workflow/git_ops.py>)、[branch_archive.py](<../../../src/rtree_workflow/branch_archive.py>) 和新增 [test_cumulative_archive.py](<../../../tests/test_cumulative_archive.py>)；不变更旧 API 参数/回执或公开推送策略。
- 已定决策：完整 canonical 路径或附注对象 kind 标记识别新格式；普通旧 archive 路径继续按 legacy 分类。旧归档 API 将命中新格式保留路径时，在任何 ref 更新前拒绝并提示重命名。已有冲突不覆写、不迁移。
- 验收条件：真实 Git 验证旧 abandoned/legacy 和嵌套路径兼容、canonical 轻量 Tag 损坏诊断、改名/损坏 kind Tag 仍严格诊断、保留路径拒绝不改引用，以及现有公开 identity gates 不回退。
- 验收：首轮新增 22 个参数化真实 Git 场景；唯一一次实际收集的五文件定向测试 `114 passed in 357.26s (0:05:57)`，exit 0，含既有公开 identity gates，无失败断言；命令、仓外临时目录与环境探测记录见 [发布验收详档](<01-history-and-publish.md>)。
- 实现约束：仅私有 helper 识别 canonical 保留路径和遍历附注 Tag 链；损坏 JSON 仍保留显式 kind 身份，公开发布继续使用既有身份错误。旧 API 保留两次祖先校验与原事务/回执。
- diffcheck：首轮六文件空白检查通过，本轮补强三文件空白检查通过；新增文件 no-index 的正常内容差异退出码已区分处理。仓外红/绿临时仓库已清理。
- 同步责任：特性 worktree 不改 STATE、ADR、manifest；主代理合回后负责总索引同步与里程碑终验。
- 主代理审查补强：非 canonical 归档的 marker 遍历曾发生在完整性检查前，partial/promisor 环境可能隐式取对象。现先创建 legacy 基础记录并检查完整性，失败保留 unclassified/info 且不读对象链；通过后才识别 marker。marker 与新版记录诊断仍由逐 ref 外层捕获，避免降为 legacy info；canonical 继续直接走原严格入口。
- 新增回归：普通 legacy 附注 Tag 与 noncanonical kind Tag 两例，真实配置 `remote.origin.promisor=true`，只在 Git I/O 边界拒绝任何 `cat-file`，其它调用均执行真实 Git；完整快照同时核对 refs、objects、index、config 与工作树字节不变。
- 红测试：`PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONDONTWRITEBYTECODE=1 /c/Users/srtsh/AppData/Local/Python/pythoncore-3.14-64/python.exe -m pytest -q -s -p no:cacheprovider --basetemp=/tmp/rtree-m08-agent22-red-GdzqHo tests/test_cumulative_archive.py::test_partial_archive_skips_object_reads </dev/null`；`2 failed in 2.92s`，exit 1，均在下列原命令路径触发同一断言：

```text
src/rtree_workflow/branch_archive.py:495: or git_ops._tag_chain_has_archive_marker(root, oid)
src/rtree_workflow/git_ops.py:648: while _text(root, "cat-file", "-t", oid) == "tag":
tests/test_cumulative_archive.py:214: AssertionError: cat-file reached before partial history rejection
```

- 绿测试：`11 passed in 39.03s`，exit 0，新增 partial 两例加必要 renamed/bad-schema/legacy 分类九例均通过；不重跑原 114 例或全量。两例 partial 的 refs/objects/index/config/工作树完整字节快照不变，未调用任何 `cat-file`。
- 绿命令：`PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONDONTWRITEBYTECODE=1 /c/Users/srtsh/AppData/Local/Python/pythoncore-3.14-64/python.exe -m pytest -q -s -p no:cacheprovider --basetemp=/tmp/rtree-m08-agent22-green-gM4pn7 tests/test_cumulative_archive.py::test_partial_archive_skips_object_reads tests/test_cumulative_archive.py::test_renamed_new_archive_marker_is_not_downgraded_to_legacy tests/test_cumulative_archive.py::test_marker_with_bad_schema_or_json_keeps_new_format_diagnostics 'tests/test_cumulative_archive.py::test_old_api_legacy_paths_coexist_with_new_archive_and_validate[abandoned/legacy]' 'tests/test_cumulative_archive.py::test_old_api_legacy_paths_coexist_with_new_archive_and_validate[abandoned/nested/ordinary/legacy]' </dev/null`。
- 本轮写入仅限归档核心、归档累计测试和本详档三文件；原六文件脏改动保留，未提交/合回，未修改共享 Git 封装或 lazy-fetch 策略。
