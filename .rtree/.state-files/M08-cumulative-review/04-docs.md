# M08 · 废弃归档文档的预览与执行一致性

- **状态：** `[x]` 子项已交付；`[x]` 仅表示本叶修订完成，不代表用户已验收。
- **审查基线：** `a42ab4ddd7d5f2cf08a3d6f4996e82b2e8c48172..abd1b5625be21c790d3f513dfcf7dce4e736777b`。
- **工作分支：** `dsh-wt/wt-2d84c250`，独立 worktree；不自行提交或合并。
- **目标：** 只按给定位置修正文档，使 CLI 预览与执行示例的六项计划字段一致，并消除 `ok=false` 被误读为“一定未执行”的表述。

## 缺陷登记

| 编号 | 位置 | 缺陷 | 影响 |
| --- | --- | --- | --- |
| D1 | README 预览示例 | 预览行省略 `--superseded-by ADR-0012`，而下一行执行示例传了 `--superseded-by ADR-0012` | `superseded_by` 参与计划指纹计算，照抄两行会使 `confirm_token` 与执行计划不符而失效 |
| D2 | rtree-init Skill D.2 第 4 步 | 执行命令示例缺少可选 `--superseded-by`，且未说明预览与执行必须同值 | 只按示例执行会漏传或改传替代依据，导致令牌失效，或与已展示的预览不一致 |
| D3 | README 归档事务说明 | “失败保留分支”把引用事务失败与事务已提交后的回读异常混为一谈 | 回读异常时 `ok=false` 但事务可能已提交，读者可能误判为一定未执行并重复操作 |

## 修订内容

- D1：README 预览行补 `--superseded-by ADR-0012`，与后续正式命令的 `path`、`branch`、`reason`、`superseded_by` 完全相同；两条命令只相差 `--confirmed` 与 `--confirm-token`。
- D2：[Skill D.2 第 4 步](<../../../skills/rtree-init/SKILL.md>) 的 CLI 示例补 `[--superseded-by <同一 ADR 或提交>]`，并写明预览省略则执行也省略、预览填写则执行传同一值，增减或改值都会使 `confirm_token` 失效并须重新预览；该方法仍无 `dry_run`。未改动该节的 MCP 调用示例。
- D3：[README](<../../../README.md>) 的“失败保留分支”收窄为“引用事务失败保留分支”，并补一句：事务已提交而回读异常时，`ok=false` 不等于一定未执行，应根据 `executed`、`deleted`、`archive_oid` 核对实际引用，用 `inspect` 确认后再处理。外部 Git 工作树并发限制的原文保留。

## 计划字段一致性

CLI 的预览与执行必须逐一相符的六项计划字段为 `archive_ref`、`tip_oid`、`base_oid`、`workflow_oid`、`reason`、`superseded_by`。其中 `superseded_by` 参与计划指纹，故预览与执行必须传同一值；复核结论是文档中的两对示例均已满足该约束。

## 写入边界与验收

- 仅修改 [README.md](<../../../README.md>)、[skills/rtree-init/SKILL.md](<../../../skills/rtree-init/SKILL.md>) 与本文。未改 rtree-workflow Skill 副本、模板、manifest、源码、旧测试、STATE 与 ADR。
- 验收为 read 回读修改处、核对两组预览/执行参数对应关系，以及 `git diff --check`；按授权未运行 `pytest`，未升级、未安装、未提交、未外部访问。
