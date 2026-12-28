# M14 12 · 本机存量 v2 仓库平滑迁移（用户门禁）

**状态：** `[x]` 已完成（2026-12-28 用户显式授权后收口：6 个活跃存量仓全部迁移并验收通过，3 个目标已放弃）\
**波次 / 依赖：** Wave 7（依赖 [叶子 11](<11-mother-repo-dogfood-and-verify.md>) + 用户明确授权指令）\
**决策依据：** [ADR-0013](<../../.decisions-files/0013-v3-architecture-and-oss-rebuild.md>)\
**回退基线：** 每个目标仓库升级前须独立记录其当前 `rtree-workflow` HEAD 提交哈希作为单仓回退点

## 唯一写入范围（Write Scope）

- **在 M14 Wave 1–6 执行期间：** 严禁触碰母库外的任何其他仓库。
- **用户显式授权启动后：** 仅操作用户确认清单内的存量 v2 仓库，并同步更新本详档记录每仓迁移结果。

## 存量迁移标准作业程序（SOP）

1. **逐仓只读体检（不写入任何文件）**
   - 对本机待迁移的存量 v2 仓库逐一执行 `rtree inspect <repo> --json` 与 `git -C <repo> status --short`。
   - 汇总体检表呈报用户：仓库路径、当前分支、工作区是否干净、`publish_branch` 名称、是否含未豁免混淆根目录（如 `.tmp`/`.scratch`）、是否自定义 `deny_paths` 与远端列表。
   - 工作区存在未提交改动的仓库默认跳过并标注原因，严禁强行修改脏仓库。

2. **逐仓预演与冲突协商**
   - 对用户批准的干净仓库先执行 `rtree setup <repo> --dry-run --json`（按仓语言选 `--lang zh` 或 `--lang en`）。
   - 默认保留各仓原有 `publish_branch`（如 `repo-publish`），绝不静默改动既有分支映射；若某仓返回 `needs_decision: true`（存在根目录混淆目录），须呈报用户逐项选择 `migrate` 或 `exempt`。

3. **逐仓落地与独立验收**
   - 执行 `rtree setup <repo>` 完成 v2 → v3 无损迁移（更新清单、刷新跨平台双钩子、写入本地 `rtree.python`、保留用户文档与自定义策略）。
   - 紧接执行 `rtree validate <repo> --json` 与 `rtree publish <repo> --dry-run --json`，确认 `ok: true` 且 0 死链。
   - 若目标仓库存在私有备份远端，按用户确认协助登记 `git config --local --add rtree.privateBackupRemote <remote>`。

4. **提交与推送边界**
   - 升级完成后保持各仓变更处于本地工作区供用户审阅，未经用户逐仓授权绝不自动 `git commit` 或 `git push`。

## 验收条件与命令

1. 用户显式指令已下达并执行；6 个活跃仓库全部通过迁移验收，3 个放弃项不再纳入。
2. 全部目标仓库通过 `rtree validate <repo> --json` 与 `rtree publish <repo> --dry-run --json`，迁移提交哈希记录如下。

## 实施结果（2026-12-28）

### 已迁移的 6 个活跃仓库

| 仓库 | 迁移提交哈希 | 状态 |
| --- | --- | --- |
| `dsh-orchestrator` | `3567ecf` | `[x]` 已迁移并验收通过 |
| `rtree-bash` | `829d1f9` | `[x]` 已迁移并验收通过 |
| `rtree-preset` | `35e1054` | `[x]` 已迁移并验收通过 |
| `Smooth Scroll` | `fc54944` | `[x]` 已迁移并验收通过 |
| `rtree-ptc-preset` | `819f559` | `[x]` 已迁移并验收通过 |
| `dsh-web` | `b89b0bd` | `[x]` 已迁移并验收通过 |

### 已放弃的目标（不再迁移）

- `Chaos of Magic Age`
- `Cosmetic ingredient database ver3`
- `video-crafter`

### 迁移后收口

- 全部活跃老仓迁完后，源码中的 v2 迁移兼容逻辑已连根删除：v3 工具链不再接受 v2 清单，`template_version`/`git_model` 不匹配时返回结构化错误，不再原地升级或归一化。
- 在 `dsh-web` 上实测暴露的 `case_folding_collisions` O(n²) 性能坑已改为 O(n)，且 `validate` 扫描跳过 `.rtree/.scratch/.tmp/` 运行态缓存；只读 `rtree validate` 实测约 1.36s，输出 `ok: true, errors: []`（修复前 >90s 挂起）。

[M14 阶段详档](<_stage.md>) · [ADR-0013](<../../.decisions-files/0013-v3-architecture-and-oss-rebuild.md>)
