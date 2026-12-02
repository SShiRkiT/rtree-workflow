# 01-contract：存量公开历史基线共享接口

**状态：** `[x]` 历史基线共享契约、路径豁免和定向测试完成，待 M06 集成验收。
**关联：** M06 历史基线与既有发布策略 2.1.0。

## 范围与契约

- `publish_policy.history_baseline` 为可选字段。缺省时保持既有清单向后兼容。出现时必须是恰好 40 位 ASCII 十六进制提交对象 ID，大小写可输入，返回值规范为小写。`null`、缩写、`refs/...`、附注 Tag、tree、blob 和其他非 commit 对象均拒绝。
- `history_policy.checked_history_baseline(manifest, tip, *, object_type, is_ancestor)` 在缺字段时返回 `None`。字段存在时先严格校验基线和 tip 的完整 OID，再要求两者对象类型均为 `commit`，并通过回调确认基线是 tip 的祖先，包含 tip 本身。tip 缺失、回调异常、类型错误或祖先关系为假均 fail closed 并抛出 `WorkflowError`。
- `policy.audit_paths(..., historical_exemption=True)` 仅跳过 `publish_policy.deny_paths` 与 `allow_paths`，始终保留 `workspace_hygiene.forbidden_root_entries`。根 `AGENTS.md`、`.rtree` 等工作流元数据仍由调用者单独硬查。
- `templates/policy/manifest-policy.schema.json` 在模板版本 2.1.0 下声明可选 `history_baseline`，使用 `^[0-9A-Fa-f]{40}$`。

## 验收证据

- `python -m pytest -p no:cacheprovider --capture=sys -q tests/test_history_baseline_policy.py`：13 passed。覆盖缺字段兼容、大小写规范化、40 位边界、末尾换行、空值、refs、tree/blob/tag、tip 缺失、非祖先、回调异常、非布尔祖先结果、历史豁免边界和 schema 声明。
- `python -m pytest -p no:cacheprovider --capture=sys -q tests/test_history_baseline_engine.py tests/test_history_baseline_hooks.py`：24 passed，覆盖历史基线修复、发布、祖先边界、硬禁根条目、钩子和回滚保护。
- `git diff --check`：通过。仅报告母库既有 `skills/rtree-init/SKILL.md` 的 CRLF 警告。
