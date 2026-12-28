# M14 12 · 本机存量 v2 仓库平滑迁移（用户门禁）

**状态：** `[ ]` 待办（门禁暂停：须等待 [叶子 11](<11-mother-repo-dogfood-and-verify.md>) 母库终验通过并由用户显式下达指令后方可启动）\
**波次 / 依赖：** Deferred（依赖 [叶子 11](<11-mother-repo-dogfood-and-verify.md>) + 用户明确授权指令）\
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

1. 仅在用户显式指令触发后执行；未获指令时保持 `[ ]` 待办并随 M14 主体交付说明处于门禁等待状态。
2. 触发执行后，所有用户批准的目标仓库均通过 `rtree validate <repo> --json` 与 `rtree publish <repo> --dry-run --json`，并在本详档登记各仓回退基线与验证结论。

[M14 阶段详档](<_stage.md>) · [ADR-0013](<../../.decisions-files/0013-v3-architecture-and-oss-rebuild.md>)
