# ADR-0007：非公开资产、工作区卫生与纯净发布策略

**状态：** 已接受（Accepted），M05 已落地；由 [ADR-0013](<0013-v3-architecture-and-oss-rebuild.md>) 修订。\
**回退基线：** `release-base/v2.0.0` 是双常驻分支模型的可核验基线。回退评估应同时保留 M04 的已验收行为和证据。\
**关联阶段：** [M05](<../.state-files/M05-publish-policy/_stage.md>)。

> **v4.0 现行边界（见 [ADR-0015](<0015-v4-minimal-core-pr-merge-and-reverse-audit.md>)）**：`allow_paths`、`workspace_hygiene` 根目录协商、`history_baseline` 全历史审计与企业 CI 示例已退役；仅保留 `publish_policy.deny_paths` 剔除语义与本次公开树/新增推送提交审计。

## 背景与决策

[ADR-0005](<0005-v2-branch-and-publish-model.md>) 建立了 `rtree-workflow` 与 `repo-publish` 的双常驻分支。仅排除根入口与工作流目录不足以防止放错位置的内部说明、Issue 和调研材料随项目本体对外发布。

1. 内部调研、内部维护说明、内部 Issue 等非公开资产必须且只能放 `.rtree/.scratch/`。按授权跟踪经过敏感信息检查的纯文本。正式项目状态、ADR、术语、研发概览及专属流程继续走各自规范路径。
2. 诊断输出、沙箱、缓存等运行态落在 `.rtree/.scratch/.tmp/`、隔离 worktree 或仓库外，收尾清理。根 `.scratch/`、`.state-files/`、`.decisions-files/` 等混淆入口及未登记且留在工作区的运行态残留按 error 处理。
3. 更新受管模板至 `template_version=2.1.0`，保留 `git_model=v2`。新版清单必填 `publish_policy.deny_paths`，可省略 `allow_paths`。根目录约束由 `workspace_hygiene.forbidden_root_entries` 与 `registered_root_entries` 表达。任何项目配置均无法覆盖内置硬禁根。
4. 每次正式发布前调用 `rtree_publish(dry_run=true)`，核对完整树路径清单、违规项、文件数、增删改及来源提交，再以对应预演取得正式发布审批。路径策略只能核验路径，允许路径内的正文仍需审阅。`docs/zh/**` 是可替换的项目配置示例。
5. 本地双钩子用于防误操作。公开 CI 采用来自 PR 之外的可信策略与固定版本审计器，将结果设为远端 required checks，保护公开分支与版本 Tag。示例集中在 `examples/ci/`。

## 历史处置与回退

发现已有错误发布时先暂停推进公开引用，记录受影响的 `main`、Tag、提交和接触范围，交由有权限的维护者批准后续处置。删除路径或回滚公开提交只改变当前树，删除 Tag 只改变引用，历史对象及已传播副本可能继续存在。严禁擅自改写历史或强推。需要撤回泄露内容时，按事件响应流程另行评估历史、镜像和凭据的处置。

若策略或迁移出现回归，暂停发布，在隔离环境用基线复验双常驻分支与 M04 行为，保留原始历史与证据。以新版门禁通过和用户批准的发布预演恢复对外发布。

返回 [决策索引](<../DECISION.md>)。
