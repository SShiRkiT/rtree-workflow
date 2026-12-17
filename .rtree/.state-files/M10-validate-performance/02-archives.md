# M10-02：只读归档清单的轻量 legacy 批量化

- 状态：`[x]` 子项已实施并通过定向自检，等待主代理审查合回（不代表阶段或用户验收）。
- 分支：`dsh-wt/wt-5a2e27e8`；独立 worktree，不提交、不合并、不发版。
- 根仓基线：`ef5c1f277efb51e859edf7a5c0229803e8d425ce`（`release: prepare v2.3.1 ...`）。
- 范围：仅修改 [branch_archive.py](<../../../src/rtree_workflow/branch_archive.py>) 的只读 `inspect_archives` 及其私有辅助；新增 [test_archive_inventory_perf.py](<../../../tests/test_archive_inventory_perf.py>)；本详档。
- 不改：任何写操作、其他条目源码/文档、总索引、目标项目或安装配置；不运行全套。
- 背景：母库一次 `rtree_validate(diff=True)` 实测 29.796 秒、1212 个子进程，`ls-tree` 887 次，归档 6.185 秒；本条只处理归档清单中常见轻量 legacy 路径的逐条进程开销。
- 方案：单次 `for-each-ref` 枚举 refname/objectname/symref；整份清单复用一次 `_complete_history` 与一次 `_commit_ref(WORKFLOW_REF)`；完整历史通过后批量取 objecttype，再以 `--merged=<已验证 workflow OID>` 查合并集合，仅接受 ref+oid 一致且为直接 commit、非符号的轻量 legacy；未合并保留 `unclassified` 与 `tip_oid`；附注 Tag、保留的新版路径、符号引用及其他不可确定项逐个回退原判断；任何批量异常/不支持/输出不一致整体回退逐条原路径。

## 验收证据

- 基线：分支 `dsh-wt/wt-5a2e27e8`（根仓节点 `ef5c1f277efb51e859edf7a5c0229803e8d425ce`）；开工时工作区干净，仅创建本详档。
- 红：先新增 [test_archive_inventory_perf.py](<../../../tests/test_archive_inventory_perf.py>) 并执行 `PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -B -m pytest -q -p no:cacheprovider tests/test_archive_inventory_perf.py`，退出码 1，`7 failed, 3 passed in 57.21s`。其中计数例首次因新测试把未合并预期误写为 `unmerged`（实际契约是 `unclassified`）断言失败，已修正测试预期；其余失败是旧实现无批量路径导致，如注入 batch 失败后未出现 `cat-file --batch-check` 调用、OID 不一致时仍逐条判断，以及缺少 workflow 时未正确保留未分类。
- 绿（指定定向命令）：`PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -B -m pytest -q -p no:cacheprovider tests/test_archive_inventory_perf.py tests/test_cumulative_archive.py </dev/null`，退出码 0，`34 passed in 104.19s`（新增 10 例 + 既有累计归档 24 例；插件自动加载、bytecode 与缓存写入关闭）。
- 计数回归：真实 Git 仓库创建 120 个轻量 legacy Tag（40 个指向研发祖先、80 个指向未合并尖端），在 `subprocess.run` 边界计数整个 `inspect_archives` 调用（含顶层 Git 自检），断言全部 merged/unclassified 与 tip_oid/archive_oid 正确且总进程数 ≤ 12。
- 混合回归（真实 Git 引用，同一清单）：轻量已合并/未合并、附注 Tag 已合并/未合并（均保持 legacy，不被批量当成轻量）、符号引用逐条报错、canonical 保留路径轻量 Tag 严格报错、带 archive kind 标记但非 canonical 的附注 Tag 按新版严格报错、树对象保持 unclassified 且 tip_oid 为 None；检查 records/errors/info 完整一致。
- 回退回归：注入批量枚举非零退出、objecttype 批查询非零退出/畸形输出/抛异常、`--merged` 非零退出/畸形输出，结果与正常基线和原始逐条判断一致；失败时 4 个 legacy（2 轻量 + 2 附注）逐条走祖先检查并产生原诊断；另测 `--merged` 返回的 ref 与快照 OID 不一致时仅该 ref 走逐条判断，其它轻量 ref 仍复用批量结果；缺失 workflow 时所有 legacy 保留 tip 且 unclassified/info。
- 性能实现摘要：单次 `for-each-ref` 同时枚举 refname/objectname/symref；同一清单一个 `_ArchiveProof` 缓存完整历史证明与 workflow 解析（只读 `_commit_ref`），批量 `cat-file --batch-check` 取 objecttype，批量 `for-each-ref --merged=<已验证 workflow OID>` 只给快照中 ref+oid 相同、无 symref、直接指向 commit 的 legacy ref 标记 merged；其它条目继续 `_legacy_record`/`_tag_record` 原严格路径。部分克隆在任何批量对象读取前失败保留原行为；任何批量不支持/异常/输出不一致回退 `_inspect_archives_serial`。未改任何写操作。
- 同步核验：`PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 python -B -m rtree_workflow sync-check . </dev/null`，退出码 0，输出 `sync-check: 通过`，`errors: []`、`warnings: []`、`violations: []`；3 项变更正好为本条三文件，1 条 low 建议为特性分支暂缓改 STATE.md，由主代理合回后同步总索引。
- 变更与白名单：仅 `src/rtree_workflow/branch_archive.py`、新增 `tests/test_archive_inventory_perf.py` 和本详档；未改总索引或他条文件，未提交、未合回、未发版、未改目标项目或安装配置，未跑全套。`git diff --check` 通过。
