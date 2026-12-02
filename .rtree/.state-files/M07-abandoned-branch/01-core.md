# 01-core · 废弃归档核心

**状态** `[x]` 本叶子已交付；36 项定向测试通过，待主代理整合终验。\
**基线** `f00c8e6f4ae69a396278ddc6a4383d7799c361c7`。\
**依据** [契约](<00-contract.md>) 与 [ADR-0009](<../../.decisions-files/0009-abandoned-branch-archive.md>)。

## 实现与范围

- 新增[核心模块](<../../../src/rtree_workflow/branch_archive.py>)与[本叶子测试](<../../../tests/test_branch_abandon.py>)，保留主代理指定公共签名。
- 预览零写，绑定 Git 公共根、分支与研发尖端、唯一共同祖先、归档不存在、原因、规范化替代项和工作树登记快照；拒绝受保护分支、符号引用、不完整历史、部分克隆和工作树占用。
- 正式执行持有公共 Git 目录排他工具锁，锁内重建计划；附注 Tag 写入后复验，沿用既有单次 no-deref 引用事务验证研发尖端、创建归档并按预期尖端删除分支。只释放自有锁，支持已完成请求幂等重试。
- 检查器只读枚举并排序内部归档，严格验证新版 Tag 元数据和归档时历史；独立报告损坏项，保留其他记录；legacy 仅在祖先关系可证明时标记 merged。
- 事务提交后回读失败仍返回 executed=true，保留归档对象 OID 与删除结果，允许使用原确认令牌重试。

## 验收证据

- 最终定向测试退出码 0：`36 passed, 1 warning in 99.08s (0:01:39)`，无跳过。覆盖预览零写、附注 Tag/可达性、输入与引用拒绝、真实 worktree 占用/残留登记、CAS/prepare/对象失败、legacy/损坏记录、幂等重试、SHA-256，以及部分克隆零写、深层 JSON 隔离、锁被替换、提交后回读失败与重试。
- 定向命令：`PYTHONDONTWRITEBYTECODE=1 python -m pytest tests/test_branch_abandon.py -q -rs -p no:cacheprovider --capture=sys`。临时仓库使用 Python 可识别的 Windows 原生绝对路径；未运行完整回归或其他叶子测试。
- 核心与测试代码均无超过 79 字符的代码行。
- 收尾同步诊断通过，仅检测到本叶子三个授权文件；无 violations/errors/warnings。总索引按特性分支并行规则暂缓，由主代理合回后同步。

## 既有阻塞与限制

- 启动与收尾工作流校验均仅报告：`缺少受管资产：.rtree/.scratch/.gitignore`。该隔离工作树既有资产缺失超出本叶子范围，交主代理终验时处理。
- 外部 Git 工作树登记与引用事务没有共同原子边界；本实现以确认快照与事务前再次占用检查缩小竞争窗口，沿用已批准契约。
- pytest 环境有既有 `pytest_asyncio` 关于 Python 3.16 弃用 `asyncio.get_event_loop_policy` 的警告。
- 未修改全局索引、现有 Git 辅助、引擎、钩子和 manifest；未合并、推送、发布或删除真实项目分支。工作树保留供主代理评审合回。
