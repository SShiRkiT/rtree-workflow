# M02：跨项目自动化初始化与升级

**状态：** `[x]` 交付及母库严格零警告验收已完成，见下文。  
**前置依赖：** 用户已定稿 [M01 规范与模板](<../M01-spec-and-templates/_stage.md>)，并接受 [ADR-0004 混合架构](<../../.decisions-files/0004-m02-mcp-hybrid-architecture.md>)。  
**隔离约束：** 目标项目使用 `rtree-workflow`，沿用 [ADR-0001](<../../.decisions-files/0001-git-client-zero-pollution-strategy.md>) 的客户主线隔离、双钩子和规范母库例外。阶段目录保留原路径；MCP 是 Agent 入口，CLI 用于直接操作和验收。

## 已交付节点

| 节点 | 交付物 | 依赖 |
| --- | --- | --- |
| 01 确定性核心与 CLI | [Python 核心](<../../../src/rtree_workflow/engine.py>)与 [CLI](<../../../src/rtree_workflow/cli.py>)：三态判定、Git 预检、[模板](<../../../templates/>)渲染、无损迁移、双钩子、清单与校验。核心可独立测试，不依赖模型或 MCP 客户端。 | M01、ADR-0004 |
| 02 MCP 接口 | [stdio MCP Server](<../../../src/rtree_workflow/mcp_server.py>)发布下列六个工具；传输层不复制业务规则，不在 stdout 混入日志。 | 01 的工具契约 |
| 03 薄 Skill | [接入与编排](<../../../skills/rtree-init/SKILL.md>)：`inspect → plan → 确认 → apply → validate`，按需调用 `upgrade`、`snapshot`；空目录最多两轮短问，未明字段填 `TBD`。 | 02 的接口契约 |
| 04 回归与母库自测 | 本仓库已执行升级前校验、预览、热升级及升级后校验，原有错误全部消除；后续补齐三分支基线并完成严格零警告验收。 | 01–03 |

## 六个 MCP 工具契约

所有工具只要求 `path`，其余所列参数为可选。

| 工具 | 可选参数 | 输出及副作用 |
| --- | --- | --- |
| `rtree_inspect` | 无 | 只读识别 `Empty`、`LocalCodeNoGit`、`GitRepo` 三态，返回项目事实、规则、指纹和 Git 状态。 |
| `rtree_plan` | `mode` | 只读返回 `fingerprint`、写入及归档清单、冲突与待确认项。 |
| `rtree_apply` | `mode`、`init_git`、`confirmed`、`expected_fingerprint` | 应用提案，存量规则需要确认；传入已确认提案的指纹时，过期提案不写入。 |
| `rtree_validate` | 无 | 只读返回 `ok`、`errors`、`warnings` 和指标，检查模板、钩子、分支、内链及行数。 |
| `rtree_upgrade` | `dry_run`、`upgrade_root_agents` | 预览或更新钩子和指纹清单，可选更新根入口的受管内容；不覆盖业务文档、第三方钩子或无法安全区分的自定义内容。 |
| `rtree_snapshot` | `message` | 使用 Git plumbing 免切分支、不改动工作区和索引，将根入口和 `.rtree/`（排除 `.rtree/.scratch/`）静默提交至 `rtree-workflow`，返回 `branch`、`commit`、`changed`、`files`。分支已存在且快照树未变时复用原提交。 |

## 验收范围与证据

1. **三态与确认门：** 临时目录覆盖 `Empty`、`LocalCodeNoGit`、`GitRepo`；根目录空仓用 `main` 空提交作为基线，既有项目未确认或提案过期不落盘，不把存量业务文件加入初始化提交。
2. **无损接管：** 核对迁移映射、原件和归档指纹；归档重名、共享或第三方钩子冲突不静默覆盖；复跑不重复迁移。
3. **Git 隔离：** 双钩子覆盖范围内阻止元数据合并与推送；本地钩子不替代远端保护，不向客户远端试推。
4. **热升级与重试：** 验证清单缺失、旧入口、钩子冲突、无损升级和同版本复跑无变更。
5. **母库自测：** `PYTHONPATH=src python -m rtree_workflow validate . --json` 升级前退出 `1`，检出旧铁律、旧 `workflow` 分支引用、缺少 `.rtree/.misc/` 路由、缺两只钩子、缺模板指纹清单。`upgrade . --dry-run --upgrade-root-agents --json` 预览 4 项、写入 0 项；正式 `upgrade . --upgrade-root-agents --json` 写入 [根入口](<../../../AGENTS.md>)、[模板指纹清单](<../../.manifest.json>)及 `pre-merge-commit`、`pre-push`，四份核心业务文档的升级前后 SHA-256 一致。
6. **母库升级后（历史记录）：** `validate` 退出 `0`、`ok: true`、`errors: []`；当时因尚无 `rtree-workflow` 分支以及母库例外提示，仍有两条警告，未达严格验收标准。`python -m unittest discover -s tests -v` 在当时通过 15/15，退出 `0`。
7. **母库严格零警告验收：** 已建立三分支基线：`main` 只跟踪项目本体，`rtree-workflow` 只跟踪工作流元数据，`full-main` 保留完整工作区。回退基线为 `main` 空首提交 `08bdc0c`。规范母库例外已归入 `info`，仍检查钩子和模板漂移；验收门槛为 `validate` 退出 `0`、`ok: true`、`errors: []`、`warnings: []`，以及单元测试 16/16 通过。
