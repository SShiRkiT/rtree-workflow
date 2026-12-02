# M07 归档引用公开隔离门禁

## 状态与范围

- 状态：实现及本叶定向验收完成；仓库原有受管资产缺项待主代理集成处理。
- 基线：`f00c8e6f4ae69a396278ddc6a4383d7799c361c7`，已包含 M06。
- 本叶只修改推送审计、发布输入审计、CI 示例及对应测试；不依赖待集成的归档核心模块。

## 门禁行为

- 本地 pre-push 在提交解引用和路径/历史审计前检查来源 `local_ref` 与目标 `remote_ref`，阻止 `refs/tags/archive/*`、`refs/tags/release-base/*` 和兼容旧引用 `refs/archive/*`。
- 新引用对象及所有嵌套附注 Tag 逐层读取原始对象；保留的 JSON `kind=rtree.branch-archive` marker 会产生明确的废弃归档对象错误。约定的 `schema_version=1`、`status=abandoned` 不被改写。
- 删除引用的新 OID 全零时沿用原处理。私有备份仍须远端名称或 URL 精确命中 `rtree.privateBackupRemote`，并且目标在既有 `_backup_ref` 范围；`refs/archive/*` 未加入私有备份目标。
- legacy merged 归档的改名检查以来源引用身份为准；普通 Tag/commit 即使与旧归档共享提交仍执行原公开路径与历史审计。没有永久 commit 黑名单。
- `history_baseline` 仅继续作用于 M06 已定义的历史路径边界，不豁免引用名或附注对象身份；历史边界算法未改动。
- publish 在 `source`、`upstream_commit` 解引用成 commit 前拒绝 `archive/abandoned/*`、完整内部引用、附注对象别名、原始 Tag OID 和嵌套 Tag，也检查显式 `^{commit}` 入参的原始 Tag。原 merged API 的两段祖先门禁、候选树与父历史审计保留。

## CI 部署边界

- 可信审计入口新增可选 `--ref-name`，旧的纯 OID 调用兼容；新调用须传实际完整事件 ref。
- CI 只能检查事件 ref 与候选原始对象，无法恢复推送者的本地来源 ref；来源身份检查属于本地 pre-push。
- 示例仍从固定 `RTREE_AUDITOR_COMMIT` 公共可信镜像取得审计器，并只接受外置 `RTREE_PUBLISH_POLICY_JSON`；不执行候选代码，也不要求私有 archive ref 存在。
- 示例 Tag 事件保留原始 Tag OID，先交给固定审计器检查 marker，再 peel commit 并核对事件 OID。部署时需要将可信镜像固定版本升级到包含本门禁的提交，并同步本地受管钩子；本叶没有对真实远端部署、发布或推送。

## 验收证据

- `rtree_sync_check(path=<隔离 worktree>)`：启动时通过，工作区初始干净。
- `rtree_validate(path=<隔离 worktree>)`：启动时失败，原始错误 `缺少受管资产：.rtree/.scratch/.gitignore`。该缺项先于本叶修改存在，且不在授权写入范围，留给主代理集成处理。
- 初次使用宿主附带 Python 执行 pytest：退出 1，`No module named pytest`；未安装或修改依赖。
- 系统 `python --version && python -m pytest --version`：Python `3.14.0`，pytest `8.4.2`。
- 初轮系统 Python 命令 `python -m pytest -q tests/test_branch_archive_gates.py tests/test_m05_gate.py tests/test_hooks_v2.py -k 'branch_archive_gates or test_ci or test_push'`：退出 1，`1 passed, 9 deselected, 57 errors`；失败均发生在子进程创建，原始错误 `OSError: [WinError 50] The request is not supported`。
- `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest -q tests/test_branch_archive_gates.py -x --tb=short < /dev/null`：`31 passed, 1 error`；剩余失败发生在 fixture 创建 Git 子进程前，原始错误 `OSError: [WinError 6] The handle is invalid`。
- 最终验收命令：`PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest -q -s tests/test_branch_archive_gates.py tests/test_m05_gate.py tests/test_hooks_v2.py -k 'branch_archive_gates or test_ci or test_push' --tb=short < /dev/null`：退出 0，`58 passed, 9 deselected in 84.86s (0:01:24)`。关闭 pytest 的句柄捕获后消除上述宿主运行错误，业务断言未弱化。覆盖干净提交内部名、source 改名、附注别名/raw OID/嵌套链、私有备份精确白名单与错误目标、内部 ref 删除、普通公开 Tag、CI 旧调用/事件 ref/固定历史边界、publish source/upstream 与 merged 两段祖先门禁。
- `git diff --check`：通过；只运行本叶新增文件与直接受影响的推送/CI 用例，没有运行全量或其他叶子回归。
- 收尾 `rtree_sync_check`：通过，`violations=[]`、`errors=[]`；曾检出本叶 pytest 生成的根目录缓存，核实绝对路径并清理后通过。仅提示特性分支合回后由主代理同步 STATE 总索引。
- 收尾 `rtree_validate(diff=true)`：仍只因启动前既有错误 `缺少受管资产：.rtree/.scratch/.gitignore` 未通过，`violations=[]`；没有扩大本叶写入范围进行修补。
