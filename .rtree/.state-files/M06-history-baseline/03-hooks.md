# 03 双钩子与可信 CI 基线审计

**状态** `[x]` 双钩子与可信 CI 已通过定向验收。

- 推送门禁和可信 CI 逐引用验证受信 `publish_policy.history_baseline`，始终严格审计候选尖端。新引用完整审计项目范围 `tip ^baseline`。既有引用仅在旧对象可解析且为候选祖先时再排除 `^remote`。本地无法解析旧对象时扩大审计范围，CI 在找不到提供的旧对象时失败。根工作流元数据和硬禁根始终覆盖整个可达历史。CI 对无效策略或基线仅报告通用错误。[门禁入口](<../../../src/rtree_workflow/policy_gate.py#L384>)、[可信 CI 部署](<../../../examples/ci/README.md#L12>)。
- 合并门禁完整审计暂存树。配置基线后核验本地公开历史，并审计 `MERGE_HEAD` 或自动合并引入的提交。只有恰好等于策略基线的旧公开尖端可豁免项目路径规则，使研发侧可合入清理提交。研发合并只审新增来源提交的公开路径，保留研发私有元数据。[合并门禁](<../../../src/rtree_workflow/policy_gate.py#L267>)。
- 临时 Git 仓库及裸仓检查器覆盖既有分支的快进、同推新 Tag 时重新严格审计、基线后已删除的新增违规、旧对象非候选祖先、基线区间与已发布区间的根硬限制、两种 Tag、无效基线、自动合并、`MERGE_HEAD`、拉取合并及研发清理。[定向测试](<../../../tests/test_history_baseline_hooks.py>)。
- `python -m pytest -p no:cacheprovider --capture=sys -q tests/test_history_baseline_hooks.py tests/test_m05_gate.py tests/test_hooks_v2.py` 共 49 项通过，含 29 项钩子与可信 CI 定向测试和原有 20 项双钩子回归，用时 113.03 秒。`git diff --check` 退出 0。
