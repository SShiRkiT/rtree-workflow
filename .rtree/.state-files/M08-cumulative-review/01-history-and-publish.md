# M08-01：公开历史与纯净发布累计复核

- 状态：`[x]` 已完成实现与本叶子的定向验收；待主代理审查合回。
- 根仓基线：`a42ab4ddd7d5f2cf08a3d6f4996e82b2e8c48172`；功能冻结：`abd1b5625be21c790d3f513dfcf7dce4e736777b`。
- 范围：仅执行主代理确定的修复 A，修改 [git_ops.py](<../../../src/rtree_workflow/git_ops.py>) 和新增 [test_cumulative_publish.py](<../../../tests/test_cumulative_publish.py>)；不变更公共 API、history_policy、pre-push 或清单。
- 已定决策：`previous` 继续严格验证固定基线祖先关系；额外公开父亲复用私有范围审计，分别扫描完整父史的元数据/硬禁，以及排除固定基线可达集合后的严格项目策略。每个范围独立去重树。
- 验收条件：真实 Git 覆盖干净分叉双父发布、共同旧违规历史豁免、新违规删除后仍拦截、旧树重用与旁支严格审计、元数据/硬禁不豁免，以及真实 ref 锁导致事务 prepare 失败无引用半更新。
- 验收：新增 12 个参数化真实 Git 场景；唯一一次实际收集的五文件定向测试 `114 passed in 357.26s (0:05:57)`，exit 0，含新增 A/B 共 34 场景与既有回归 80 场景；无失败断言。
- 测试环境：使用既有 Python 3.14 / pytest 8.4.2，`PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`、`PYTHONDONTWRITEBYTECODE=1`、`-p no:cacheprovider`；仓外 basetemp 为 `C:/Users/srtsh/AppData/Local/Temp/rtree-m08-agent22-I0MVuE`。
- 命令：`python -m pytest -q -p no:cacheprovider --basetemp=C:/Users/srtsh/AppData/Local/Temp/rtree-m08-agent22-I0MVuE tests/test_cumulative_publish.py tests/test_cumulative_archive.py tests/test_branch_abandon.py tests/test_branch_archive_gates.py tests/test_history_baseline_engine.py`。
- 环境探测失败已保留：bundled Python 首次命令 exit 1，未收集测试，原文 `D:\AI workspace\DeepseekHarness\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe: No module named pytest`；随后只读定位既有测试解释器，无安装或配置变更。
- 失败命令：`PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONDONTWRITEBYTECODE=1 '/d/AI workspace/DeepseekHarness/.dsh/dsh-runtimes/dsh-primary-runtime/dependencies/python/python.exe' -m pytest -q -p no:cacheprovider --basetemp=/tmp/rtree-m08-agent22-LHy0Wz tests/test_cumulative_publish.py tests/test_cumulative_archive.py tests/test_branch_abandon.py tests/test_branch_archive_gates.py tests/test_history_baseline_engine.py`；无收集、无断言。
- diffcheck：六文件空白检查通过；新增文件的 no-index exit 1 表示存在新增内容且无诊断输出，已按 Git 语义处理。
- 工作流核验：启动/收尾 sync-check 均 ok true；收尾仅提醒特性分支合回后由主代理同步总索引，无 violations。启动/收尾 validate 均只报同样两项既存问题，不属于本轮写入范围，交由主代理终验节点处理：

```text
.rtree/.state-files/M07-abandoned-branch/05-verification.md:18 Markdown 断链：../../.scratch/.gitignore
缺少受管资产：.rtree/.scratch/.gitignore
```
