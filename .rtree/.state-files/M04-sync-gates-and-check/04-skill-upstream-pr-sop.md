# M04 / 04：补充外部 PR 与远端 main 超前处理 SOP

**状态：** `[x]` 已完成。\
**任务标识：** `04-skill-upstream-pr-sop`。\
**决策依据：** [ADR-0005](<../../.decisions-files/0005-v2-branch-and-publish-model.md>)、[ADR-0006](<../../.decisions-files/0006-continuous-sync-gates-and-diff-check.md>)。

## 变更范围

- 在 [rtree-init Skill](<../../../skills/rtree-init/SKILL.md#L68-L77>) 的 `## E. 纯净发布、热修与防误推` 节下新增「外部 PR 与远端 main 超前处理 SOP」：
  - 明确外部 PR 可在远端直接合并（路径 1，推荐，保留 PR 记录与作者归属），或由本地 `rtree-workflow` 先吸收 PR 分支再推送关闭（路径 2）；
  - 固化远端 `main` 超前或分叉时的 5 步无损对齐 SOP（`fetch` → 研发主线先 `merge --no-ff` 吸收并验收 → `rtree_publish(upstream_commit, strategy="allow_clean_merge", dry_run=true)` 预览双父提交 → `dry_run=false` 写入 → 快进推送 `repo-publish:main`）；
  - 明确上游历史含 `.rtree/` 或根 `AGENTS.md` 时的拦截处理边界（远端清理后再合并，严禁 `--force` 或绕过钩子）。
- 在 [CLI/MCP 契约测试](<../../../tests/test_cli_mcp_v2.py#L309-L321>) 中补充 `upstream_commit`、`allow_clean_merge` 的 Skill 文档关键字防回归断言。
- 同步登记 [M04 阶段详档](<_stage.md>) 与 [总状态索引](<../../STATE.md>)（含补登已合回的 `03-fix-mcp-publish-dry-run`）。

## 验收

| 检查 | 实测结果 |
| --- | --- |
| `git diff --check` | 退出 0，无空白或行尾错误。 |
| 全量 `pytest` | 退出 0，`90 passed, 602 warnings`（第三方 `pytest_asyncio` 弃用提示）。 |
| `rtree_validate(diff=True)` | `ok: true`，`errors: []`，`warnings: []`。 |
| `rtree_sync_check` | `ok: true`，5 项变更，0 条未同步提醒。 |
