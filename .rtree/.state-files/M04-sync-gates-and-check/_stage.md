# M04：持续同步门禁、校验增强与同步诊断

**状态：** `[x]` 阶段已合回研发主线，05 本地排除已完成工作区验收并同步总索引。\
**前置依赖：** [M03 v2 分支与纯净发布架构](<../M03-v2-branch-and-publish/_stage.md>)已完成并发布 `v2.0.0`；[ADR-0006](<../../.decisions-files/0006-continuous-sync-gates-and-diff-check.md>)已接受。\
**回退基线：** `release-base/v2.0.0`。\

## 阶段目标与边界

落实 ADR-0006，将持续同步责任、即时写入触发和提交门禁固化到入口模板与研发文档中。`rtree_validate` 核验状态与决策的一致性，`rtree_sync_check` 提供只读同步诊断。05 将仓库本地模型文件排除接入初始化、接管和升级，双常驻分支与纯净发布沿用 v2 契约。

## 叶子任务索引

| 状态 | 节点 | 交付范围 | 依赖 |
| --- | --- | --- | --- |
| `[x]` 已交付 | [01 模板与文档同步门禁](<01-templates-and-docs.md>) | 入口与概览收敛为 Skill 路由；验证源码模板下 `apply` 分发 Skill、`upgrade` 补建并迁移旧入口，保留用户自定义章节。 | ADR-0006；M03 模板与文档基线 |
| `[x]` 已交付 | [02 校验与同步诊断](<02-validate-and-sync-check.md>) | 验证状态/ADR 交叉核对、只读差异诊断、`validate --diff` 非阻断提醒，以及 Engine、CLI、MCP 契约与描述符预算。 | ADR-0006；01 模板与文档契约 |
| `[x]` 已交付 | [03 恢复 MCP 纯净发布预演参数](<03-fix-mcp-publish-dry-run.md>) | 恢复 `rtree_publish.dry_run` 与非空参数校验，补齐 Engine vs MCP 参数契约防回归测试并更新 Skill 速查表。 | ADR-0006；02 MCP 描述符门禁 |
| `[x]` 已交付 | [04 补充外部 PR 与远端 main 超前处理 SOP](<04-skill-upstream-pr-sop.md>) | 在 `rtree-init` Skill 明确外部 PR 合并路径、`allow_clean_merge` 五步对齐 SOP 与上游污染拦截边界。 | ADR-0005；ADR-0006 |
| `[x]` 已交付 | [05-local-model-exclude](<05-local-model-exclude.md>) | 按需向仓库本地 `info/exclude` 添加 `/dsh-orchestrator-model.md`，保留已有规则，升级预览只读。 | ADR-0005；M03 Git 基线 |

## 阶段验收门禁

1. `[x]` **文档同步门禁：** 精简入口不再以“新会话”为触发前提。测试了源码模板的 Skill 分发、旧版升级、新入口可解析的链接和定制章节保留。
2. `[x]` **结构化校验：** 覆盖主线状态冲突报错、特性分支落后仅提醒、旧详档及模板不误报；覆盖 ADR 状态归一、缺失文件和未登记的正式 ADR，以及草案和模板例外。
3. `[x]` **只读诊断：** 覆盖干净工作区、源码或 ADR 独立变更、CLI `validate --diff` 与 MCP 调用；断言诊断不改 Git 索引、引用或状态文件。
4. `[x]` **协议描述符：** MCP 9 个完整描述符按保守正则的最大估算为 144，按 UTF-8 字节数整除 3 的最大估算为 115；`initialize.instructions` 两种估算均为 16，全部严格小于 150。
5. `[x]` **仓库本地排除：** 验证规则幂等和用户内容保留。普通暂存忽略未跟踪的根目录模型文件，子目录同名文件仍可跟踪。接管保留既有索引与历史，升级预览只报告待写入项。

## 验收证据

### 05 本地排除

| 命令 | 实测结果 |
| --- | --- |
| `python -m pytest -s -p no:cacheprovider -q` | 全量 `99 passed, 590 warnings`。警告来自 `pytest_asyncio` 的弃用提示。 |
| `rtree_sync_check` | `ok: true`，9 项工作区变更，零同步提醒。 |

### 阶段初次验收

| 命令 | 实测结果 |
| --- | --- |
| `PYTEST_ADDOPTS='-p no:cacheprovider --capture=sys --tb=short' python -m pytest -q </dev/null` | 退出 0：`87 passed, 602 warnings in 91.08s`。较基线新增 14 个用例；warnings 来自 Python 3.14 下的第三方 `pytest_asyncio` 弃用提示。 |
| `python -m rtree_workflow validate . --json` | 退出 0：`ok: true`、`errors: []`、`warnings: []`。 |
| `python -m rtree_workflow validate . --diff --json` | 退出 0：`ok: true`、`errors: []`；1 条同步提醒，详情位于 `info.sync_check`。 |
| `python -m rtree_workflow sync-check . --json` | 退出 0：`ok: true`；26 项工作区变更，1 条低优先级建议：特性分支暂缓改总索引，合回后再同步。 |

[母库模板指纹](<../../.manifest.json>)按引擎的模板源文件字节 SHA256 刷新：更新入口、概览指纹并新增本地 Skill 模板指纹，未修改[总状态索引](<../../STATE.md>)。母库继续使用仓内 [Skill](<../../../skills/rtree-workflow/SKILL.md>)，无需另装本地副本。

**发布前待办：** [wheel 资源清单](<../../../pyproject.toml#L19-L25>)已纳入新 Skill 模板；本阶段验收证据覆盖源码模板分发，发布前应单独验证从 wheel 安装后的 `apply` 和 `upgrade`。
