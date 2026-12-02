# 02-engine：公开历史基线与发布修复

**状态** `[x]` 引擎实现和定向回归已完成。

升级以当前 `repo-publish` 的完整提交 OID 作为首次候选基线，仅在旧公开历史命中项目路径策略且全史硬规则通过时生成。预览和正式升级返回基线 OID 与触发路径。升级校验工作区策略与已提交基线的一致性。

发布使用研发主线已提交策略。每个公开父提交分别验证共同基线，并独立审计基线祖先及 `parent ^baseline`。生成树按当前项目策略全量审计，公开历史始终检查硬禁根和工作流元数据。当前公开尖端等于基线时，诊断可把待修复路径记录为警告。

## 验收

- `PYTHONDONTWRITEBYTECODE=1 python -m pytest -p no:cacheprovider --capture=sys -q tests/test_history_baseline_engine.py tests/test_m05_engine.py` 得到 18 项通过，用时 92.12 秒。回归覆盖升级预览只读、正式登记和幂等、已提交策略、旧尖端告警与修复发布、格式和祖先检查、硬禁根与工作流元数据，以及后续侧支重复旧树并在合并时删除违规路径。
- `git diff --check` 通过。当前源码的 `sync-check` 检出 25 项工作区变更，零违规，零同步提醒。
