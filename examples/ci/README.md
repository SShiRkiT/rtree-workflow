# 公开仓库发布策略检查

[GitHub Actions 样例](<github-public-policy.yml>) 审计 PR 合并结果、合并队列提交、公开分支及 Tag 推送。候选仓库仅以裸仓库方式取得完整 Git 对象。样例在 GitHub.com 的公开仓库运行。

Tag 推送先按事件引用名抓取原始对象，并在调用可信审计器之前，要求抓取对象的完整 OID 与事件 `after` 精确相等。附注 Tag 必须由事件提供原始 Tag 对象 OID；仅提供解引用后的 commit OID 无法证明原始 Tag 身份，样例会明确拒绝。即使两个附注 Tag 指向同一个提交，只要事件对象与抓取对象不同也会拒绝。轻量 Tag 的原始对象就是 commit，匹配时可正常审计。匹配成功后，审计器仍检查完整原始对象，包含附注归档标记；不会退化为只审计 commit。

## 部署

1. 在维护者控制的公开镜像保留经过审查的 R-Tree 版本，使其包含审计模块。将 `YOUR-ORG/YOUR-PUBLIC-TRUSTED-RTREE-MIRROR` 改为该镜像，将组织或仓库 Actions 变量 `RTREE_AUDITOR_COMMIT` 设为该版本完整的 40 位提交 SHA。只有受信维护者可以修改镜像、工作流和变量。
2. 由受信维护者通过管理面配置 Actions 密文 `RTREE_PUBLISH_POLICY_JSON`，提供包含 `template_version`、`publish_policy` 和 `workspace_hygiene` 的完整 JSON。建议将 JSON 压成单行以便 GitHub 屏蔽日志中的值。仅复制发布策略字段。检查失败会显示候选路径，并隐藏规则内容。密文只保存路径策略。私仓访问凭据应独立管理。
3. 对 PR 与合并队列，在组织规则集中从独立的受保护仓库将此工作流设为必需工作流，确保候选 PR 无法改写门禁。目标分支设置为 `main`、`master`、`repo-publish` 及实际对外发布分支，并与工作流的 PR 分支触发范围对齐。启用必需 PR、审查审批以及按项目需要的合并队列。部署后核对受信工作流能取得管理面密文，而且新提交和合并队列都收到成功状态。GitHub 默认不给 fork PR 提供密文，因此这类 PR 会因缺少策略而失败。需要受理 fork 时，使用独立运行的受信 GitHub App 检查，给候选提交回报必需状态，并由 App 的管理面向同一审计器提供策略。
4. 在公开仓库的受保护默认分支启用受信版本的工作流，接收分支和 Tag 的 `push` 事件。推送事件用于事后审计，且只能发现违规；真正阻止接收的是上几步配置的规则集与引用保护。对版本 Tag 启用规则集，限制创建、更新和删除权限，只授权受信发布自动化或维护者。发布自动化应在创建或推送公开 Tag 之前使用同一审计器验证候选对象，并把实际事件引用名通过 `--ref-name` 传给审计器。

## 独立审计命令

使用已安装可信包的解释器，从独立位置运行以下命令。新引用将 `BEFORE_OID` 设为全零。现有引用须提供旧提交或旧 Tag 对象及完整历史。PR 使用可信的目标基线和平台生成的合并提交。Tag 对象会被解引用到提交，指向其他对象的 Tag 会被拒绝。删除引用不产生待发布提交。

```sh
python -I -X utf8 -m rtree_workflow.policy_gate ci \
  --repo "$AUDIT_REPO" --before "$BEFORE_OID" --after "$AFTER_OID" \
  --ref-name "$EVENT_REF"
```

`--ref-name` 传入实际事件产生的完整引用名，例如 `refs/heads/main` 或 `refs/tags/v1.2.3`；省略时只按对象审计。审计器检查来源引用名、目标引用名与附注 Tag 对象身份：`refs/tags/archive/`、`refs/tags/release-base/` 与 `refs/archive/` 这类内部引用不能改名后发往公开远端，携带 `kind=rtree.branch-archive` 附注记录的 Tag 对象同样被拒绝。历史基线只豁免路径规则，对归档拦截没有豁免效力。

缺少策略、JSON 无效、缺失非零的 `--before` 对象和浅克隆均失败。`--before` 是托管方给出的旧引用或 PR 目标提交。需要放行既有历史中的旧项目路径时，由受信维护者在密文的 `publish_policy.history_baseline` 中登记完整 40 位提交 SHA。该对象必须是真实提交，且为每个候选尖端的祖先或尖端本身。

候选尖端始终按完整策略检查。新引用按项目规则审计 `tip ^baseline`，未登记策略基线时检查完整可达历史。既有引用快进时，项目规则范围同时排除策略基线和 `--before` 各自的可达历史。若 `--before` 不是候选尖端的祖先，则项目规则范围只按策略基线计算。根工作流元数据和硬禁根条目在整个可达历史中持续检查。

CI 的失败输出会隐藏受信策略正文和无效的策略基线值。若路径曾经进入公开历史，后续删除文件仍会保留历史对象，现存镜像也可能持有副本。

## 本地钩子运行环境

双钩子调用 `PATH` 中受信 Python 解释器里的已安装包。若工具安装在虚拟环境中，运行 Git 的终端或图形工具需要使用同一环境。钩子从本地 `refs/heads/rtree-workflow` 的已提交清单读取策略，在纯净 checkout 中也可以使用。缺少该引用或有效清单会阻断公开检查。通过可信渠道维护本地研发引用，公开仓库的构建机可直接使用独立 CI 命令。私有备份远端需同时在本地 `git config --add rtree.privateBackupRemote <remote>` 精确登记，并满足既有备份目标约束，才允许传输 `archive/*`、`archive/abandoned/*` 与 `release-base/*`。
