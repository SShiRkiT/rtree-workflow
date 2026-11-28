# M05 / 02：清单升级、引擎门禁与发布预演

**状态** `[x]` 实现与定向验收完成。

升级将旧清单补齐策略骨架，预览列出完整清单与拟变更项。已有合法策略原样保留，损坏或未来版本要求人工处理。旧 v2 双钩子按模板摘要辨认，自定义冲突保留原文件。

发布以固定的研发主线提交读取策略，同一门禁用于预演和执行，并在更新引用前核对策略提交。审计完整候选树和公开父提交历史，返回 `audit.policy_commit`、`audit.paths`、`audit.file_count`、`audit.diff` 及 `audit.violations`。增删改比较上一发布树，模式、类型及内容变化均记作修改。

`validate` 和 `sync-check` 检查实体根、暂存与未跟踪路径、研发尖端及发布树和祖先。预演仍以选定的已提交源树为准。工作区物理根错误独立于 Git 忽略规则。

执行 `PYTHONDONTWRITEBYTECODE=1 python -m pytest -s -p no:cacheprovider -q tests/test_m05_engine.py tests/test_engine_v2.py tests/test_git_v2.py`，36 项通过。回归覆盖深层允许规则、发布差异、两类违规、旧公开历史、策略来源、无效清单及升级幂等，拒绝发布时断言引用和标签保持原值。

关联 [M05 阶段](<_stage.md>) 和 [ADR-0007](<../../.decisions-files/0007-publication-policy-and-hygiene.md>)。
