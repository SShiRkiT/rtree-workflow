# M08：CI Tag 事件原始对象绑定

- **状态：** `[x]` 子项已交付，等待主代理评审合回。
- **审查基线：** `a42ab4ddd7d5f2cf08a3d6f4996e82b2e8c48172..abd1b5625be21c790d3f513dfcf7dce4e736777b`。
- **工作分支：** `dsh-wt/wt-7aa9d421`，独立 worktree；不自行提交或合并。
- **目标：** 复现附注 Tag 事件只有 peeled commit 时错误接受同提交另一 Tag 对象的问题；按已批准方案在可信审计前精确匹配原始事件 OID，并用 YAML 实际 Bash 块回归。

## 叶子任务与依赖

- `[x]` 读取 CI、现有归档测试、M05 CI 测试和工作流入口；启动同步诊断为干净工作区。
- `[x]` 红证据：仓外真实候选仓库、裸远端和固定受信审计器，执行未修复样例的实际 `Audit candidate Git objects` Bash 块；只局部重定向 fetch 传输到 file 仓库。
- `[x]` 最小修复：红证据后实施；取回原始 `tag_oid` 后与事件 `after` 精确相等才可调用审计器，移除 `tag_tip` 及 peeled commit 兼容。CI 说明和旧顺序断言同步更新。
- `[x]` 定向回归：新增 5 项真实脚本测试、既有 34 项归档门禁及 M05 CI 子集 8 项，合计 **47 passed**。插件自动加载及 bytecode/cache 写入关闭，basetemp 位于仓外。

## 写入边界

仅修改 [CI 样例](<../../../examples/ci/github-public-policy.yml>)、[CI 说明](<../../../examples/ci/README.md>)、[现有归档门禁测试](<../../../tests/test_branch_archive_gates.py>) 中 `test_ci_example_audits_raw_tag_and_passes_event_ref` 的旧实现细节断言、全新 [实际脚本回归](<../../../tests/test_cumulative_ci.py>) 及本详档。不修改引擎、策略算法或实际远端配置。

## 验收证据

### 未修复脚本红证据

- 受信审计器固定检出 `abd1b5625be21c790d3f513dfcf7dce4e736777b`；实际执行样例的原始 Bash 块，`bash -e -o pipefail -x` 记录真实审计器调用。仅子进程 `GIT_CONFIG_COUNT` URL 重写把 `https://github.com/rtree-tests/candidate.git` 指向临时 file 裸远端，且 `GIT_ALLOW_PROTOCOL=file`，无网络或全局 Git 设置修改。
- 命令：`PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONDONTWRITEBYTECODE=1 python -m pytest -q -s -p no:cacheprovider --basetemp /tmp/rtree-m08-ci-red.7tYEHR tests/test_cumulative_ci.py -k 'replaced_raw_tag or peeled_event' </dev/null`；退出码 **1**，**2 failed, 3 deselected in 5.88s**。
- 原始 T1 事件 `2401531f7d1624e83ca1620cced48338b383fa21`，当前引用已变为 T2 `f0a3b2fc46d03045cdd41256c03e4b2c4822e775`，二者都指向 C `46bb1f04078673eb50b46b08fa244d57cbdc2e85`。脚本最终退出 1，但 trace 证实先执行审计器审查 T2，未在审计前拒绝。
- 事件只给 C `272fb33a692f8c90e7521d030c57504e08b01e09`，当前附注 T2 `91d81d27852b77ba5838e8027780bc5b7f971f19`；脚本实际退出 **0**，审计器审查 T2，随后 peeled commit 兼容错误接受。
- 前两次环境探测分别为 **2 errors, 3 deselected**，报 `OSError: [WinError 50] The request is not supported` / `OSError: [WinError 6] The handle is invalid`，尚未进入真实 Git 步骤，不计入缺陷红证据。关闭 pytest 外层捕获并将标准输入接到 `/dev/null` 后真实脚本可执行；没有变更测试或产品算法绕过失败。

### 修复后回归

- 命令：`PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONDONTWRITEBYTECODE=1 python -m pytest -q -s -p no:cacheprovider --basetemp /tmp/rtree-m08-ci-green.UY8JFq tests/test_cumulative_ci.py tests/test_branch_archive_gates.py </dev/null`；退出码 **0**，**39 passed in 50.87s**（5 项新真实 Bash 回归 + 34 项既有归档门禁）。
- 命令：`PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONDONTWRITEBYTECODE=1 python -m pytest -q -s -p no:cacheprovider --basetemp /tmp/rtree-m08-ci-m05.rvsVw5 tests/test_m05_gate.py -k ci </dev/null`；退出码 **0**，**8 passed in 8.99s**。
- `git diff --check` 退出码 **0**；既有归档测试仅更新指定函数的过时顺序约束，固定 auditor pin、外部策略和 `--ref-name` 断言均保留。未运行全量测试。

| 实际 Bash 场景 | 脚本退出码 | 可信审计器实际启动 | 结果 |
| --- | --- | --- | --- |
| 普通附注 Tag，原始事件 OID 匹配 | 0 | 是 | 通过 |
| 轻量 Tag，原始事件 commit OID 匹配 | 0 | 是 | 通过 |
| 原始 T1 事件，当前引用已为同提交 T2 | 1 | 否 | 审计前明确拒绝 |
| 事件只有 C，当前引用为附注 T2 | 1 | 否 | 原始身份有歧义，审计前明确拒绝 |
| 带 `rtree.branch-archive` 标记的原始附注对象匹配 | 1 | 是 | 原始对象交给审计器，由归档对象门禁拒绝 |

本轮为**本地脚本真实 Git 验证**，没有 GitHub 托管实测。候选和策略未作为代码执行；没有网络请求、外部工作流、推送、发版、宿主全局 Git 配置或实际远端变更。推送后 CI 仍是事后审计，接收保护仍须由托管规则集和引用权限提供。

## 持续同步与交付

- 本详档记录状态、红绿证据与边界；特性分支不改总索引，合回后的总索引同步由主代理负责。
- 所有改动留在独立 worktree，未自行提交、合并或归档。
- 收尾 `rtree_sync_check`：`ok=true`，5 项变更，0 errors / warnings / violations；仅提醒特性分支暂缓更新总索引，主代理合回后负责同步。
- 收尾 `rtree_validate(diff=true)`：`ok=false`，两项既有环境资产问题：`.rtree/.state-files/M07-abandoned-branch/05-verification.md:18 Markdown 断链：../../.scratch/.gitignore`、`缺少受管资产：.rtree/.scratch/.gitignore`。`git ls-tree HEAD -- .rtree/.scratch/.gitignore` 无输出，Git 状态无该路径删除；不在本任务写入范围内，交主代理处理。另有一条符合特性分支流程的总索引暂缓同步提醒。
- 五个已核实路径的仓外临时目录已清理并验证不存在；红证据的命令、退出码、计数和对象身份保留在本详档。
