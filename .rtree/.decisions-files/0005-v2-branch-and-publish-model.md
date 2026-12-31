# ADR-0005：v2 Git 分支与纯净发布架构

**状态：** 已采纳 / 已落地（Accepted & Implemented）；由 [ADR-0013](<0013-v3-architecture-and-oss-rebuild.md>) 修订。\
**回退基线：** `2cd6f6bd`（母库 `full-main` HEAD，完整哈希 `2cd6f6bd63d4657c97f5ae237c7bf59047cb7248`）。\
**演进说明：** v2 落地前，[ADR-0001](<0001-git-client-zero-pollution-strategy.md>)（分支名由 [ADR-0004](<0004-m02-mcp-hybrid-architecture.md>) 修订）仍是现行基线。v2 落地验收后，将 ADR-0001 标记为 `Superseded`，在 ADR-0004 中注明被取代的分支拓扑与快照规则；Python 核心、stdio MCP 与薄 Skill 的架构不变。

> **v4.0 现行边界（见 [ADR-0015](<0015-v4-minimal-core-pr-merge-and-reverse-audit.md>)）**：stdio MCP、重型分支归档仪式、`history_baseline` 全历史审计与 `--upstream-commit`/`--strategy` 已退役；外部 PR 合入改用 `rtree publish --merge-pr` 或 GitHub 网页合并后反向同步，归档 Tag 路径精简为 `refs/tags/archive/abandoned/<branch>`。

## 背景与问题

v1 以纯净的产品 `main` 为主线，用 `.git/info/exclude` 隐藏工作流元数据，并将元数据单独快照到 `rtree-workflow`。交付保持纯净，但日常切换特性分支、回滚历史版本或跨机器拉库协作时，代码与工作流元数据可能对不上。新建项目和接管既有项目的分支用法也不统一。v2 将代码与工作流元数据放入同一研发历史，仍要求对外发布的文件树和提交历史不携带元数据。

## 核心决策

| 常驻分支 | 定位与内容 | 新建项目 | 接管已有项目 |
| --- | --- | --- | --- |
| `rtree-workflow` | 本地唯一全量研发主线，跟踪项目本体、根 `AGENTS.md` 和 `.rtree/`（含允许跟踪的 `.rtree/.scratch/` 纯文本草稿），取代产品主线与元数据快照双写。 | 从空根提交起步；本地不创建 `main`。 | 从接管时刻的原 `main` 提交切出；原 `main` 不动。 |
| `repo-publish` | 仅存放面向 B/C 端的项目本体，禁止根 `AGENTS.md` 和 `.rtree/`；对外推送映射为远端 `main`（`git push <public> repo-publish:main`）。 | 从纯净根提交起步。 | 直接指向接管时刻的原 `main` 提交，严禁建成孤儿分支；保留与上游的共同祖先，支持上游推送与提 PR。 |

### 纯净同步与上游更新

- **只追加纯净提交，禁止合并研发历史。** `repo-publish` 严禁执行 `git merge rtree-workflow`，也不得以研发提交作发布提交的父提交。规划中的 `rtree_publish` 免切分支：以来源提交填充临时索引，剔除根 `AGENTS.md` 与整棵 `.rtree/`，再用 `git write-tree` 生成纯净树并向 `repo-publish` 追加提交；不改当前工作区和实际索引。发布提交信息记录来源 `rtree-workflow` 的完整提交哈希，可从发布反查研发，也可按来源哈希查对应发布。
- **由研发主线吸收上游。** 接管场景中，`origin/main` 更新后，在 `rtree-workflow` 执行 `git merge origin/main`，再按需发布。若接管基线已含工作流元数据，停下核实，不擅自重写历史。发布线与上游分叉后的快进处理规则待细化，不以强推绕过。

### 短期工作分支与版本时间线

- `feat/*`、`fix/*`、`refactor/*` 一律从 `rtree-workflow` 切出。为避免并行开发争改同一索引，各工作分支只更新各自的功能详档 `.rtree/.state-files/<stage>/<feat>.md`，不改总索引；合并到 `rtree-workflow` 后再统一更新 [STATE.md](<../STATE.md>)。
- 经开发者或用户明确验收并合并回 `rtree-workflow` 后，在合并提交打归档 Tag `archive/<branch>`，再自动删除该工作分支；归档未成功不得删分支。
- 每次发布，在 `repo-publish` 的发布提交上打正式版本 Tag `vX.Y.Z`，在 `rtree-workflow` 对应研发基线上打时间线 Tag `release-base/vX.Y.Z`。线上紧急修复从对应 `release-base/vX.Y.Z` 切出 `hotfix/*`，不从发布分支切出；验收后将该修复通过纯净流程同步至 `repo-publish` 并打 `vX.Y.(Z+1)`，再合回 `rtree-workflow`，打归档 Tag 后删除分支。补丁版本的 `release-base/*` 指向当次实际发布的研发源提交，合并后该提交须可从研发主线追溯。

### 草稿跟踪与防误推

- `.rtree/.scratch/` 允许跟踪调研笔记、分析草稿等纯文本（如 `.md`）；拟用 `.rtree/.scratch/.gitignore` 忽略 `.tmp/`、`*.log`、`*.dump`、`*.zip` 等临时目录、大日志和二进制产物，以及 `*.env` 敏感文件。忽略规则不能代替提交前的敏感内容检查。
- 对外部或客户远端禁止 `git push --tags`，以免把研发时间线 Tag 连同研发历史推出；对外发版须显式指定打在 `repo-publish` 上的 `vX.Y.Z`。
- `pre-push` 同时校验分支引用和所有待推送的 `refs/tags/*`，附注 Tag 解引用后检查其指向的提交。目标为远端 `main`、`master`、`release*`，**或**远端属于对外或客户远端时，只要待推送提交树含根 `AGENTS.md` 或 `.rtree/`，一律硬拦截。其他目的地仅对明确配置为私有备份远端的 `rtree-workflow` 分支及其时间线 Tag（`archive/*`、`release-base/*`）放行含元数据的推送；私有备份配置不得覆盖前述拦截条件。保留客户远端保护，检查推送引入的历史，不把本地钩子当作权限边界。

## 备选方案与取舍

| 方向 | 核心思路 | 优势及证据 | 代价 / 风险 | 成立条件 |
| --- | --- | --- | --- | --- |
| A：沿用 v1 | `main` 纯净，`exclude` 隐藏元数据，`rtree-workflow` 独立快照。 | 延续现行门禁与发布方式，迁移成本低。 | 双写，代码与元数据在切分支、回滚和跨机协作时可能错位。 | 能接受两套历史并经常人工核对。 |
| B：三条常驻分支 | `main` 全量、`repo-publish` 纯净、`rtree-workflow` 快照。 | 全量研发有单一工作面，仍保留独立快照。 | 维护第三条长期分支及重复元数据历史；既有 `main` 的客户主线语义易混淆。 | 快照分支必须有无法由全量历史替代的独立用途。 |
| C：采用 v2 双常驻 | `rtree-workflow` 全量研发，`repo-publish` 纯净发布。 | 同一提交可回溯代码和工作流；无需双写，新建与接管共享分支用法。 | 发布不再是普通合并，依赖确定性过滤、可追溯提交和 Tag 防误推。 | 纯净发布工具与双钩子通过验收，客户远端保护继续生效。 |

## 后果与回退

以下为审阅微调后的 v2 改造清单，本次只记录决策，不实施：

- [engine.py](<../../src/rtree_workflow/engine.py>)、[git_ops.py](<../../src/rtree_workflow/git_ops.py>)：改造初始化与接管拓扑，实现 `rtree_publish`、验收合并后的分支归档转 Tag，纳入 `.scratch/.gitignore`；v2 不再把独立快照当作日常研发留痕路径。
- [pre-push 模板](<../../templates/git/hooks/pre-push>)、[pre-merge-commit 模板](<../../templates/git/hooks/pre-merge-commit>)：前者校验远端、分支和 Tag；后者保留客户主线隔离，阻止研发历史直接合入 `repo-publish`。适配 `rtree_validate`，校验分支拓扑、发布树与历史隔离、Tag 和钩子规则。
- `mcp_server.py`（已删除）：暴露 `rtree_publish`；同步更新 AGENTS.md 模板（`../../templates/root/AGENTS.md.tpl`） 与 rtree-init Skill（`../../skills/rtree-init/SKILL.md`，均已退役删除） 中的初始化、接管、归档及发版用法。

若验证发现发布夹带元数据或研发祖先、接管丢失共同祖先，或热修与 Tag 无法追溯，停止扩大使用，以 `2cd6f6bd` 在隔离分支复验 v1；保留客户历史和原始证据，不重置或改写共享分支。规范母库公开跟踪示范文件的现行例外不外推到客户项目。

返回 [决策索引](<../DECISION.md>)。
