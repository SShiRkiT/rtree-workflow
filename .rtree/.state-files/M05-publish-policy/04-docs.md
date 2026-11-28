# 04-docs：发布规范与既有入口迁移

**状态：** `[x]` 文档与受管入口迁移完成定向验收，阶段待集成。\
**关联：** [M05](<_stage.md>) 与 [ADR-0007](<../../.decisions-files/0007-publication-policy-and-hygiene.md>)。

## 范围与验收

- 更新公开 README、仓根入口、两份 Skill、目标项目兜底 Skill 与概览。写清非公开资产和运行态目录、已接管项目升级、完整树发布预演、远端防线和历史处置。
- 定向更新已接管项目的根入口，保留自定义命令、段落、子章节和换行风格，并回归验证重复运行的幂等性。
- 验收命令为 `python -m pytest -p no:cacheprovider -s -q tests/test_templates_v2.py` 与 `git diff --check`。

## 进度与证据

- 启动时 `rtree_sync_check` 识别既有 9 项工作区变更，零提醒。`rtree_validate(diff=true)` 通过，零错误、零警告。
- `python -m pytest -p no:cacheprovider -s -q tests/test_templates_v2.py` 通过 9 项，覆盖旧入口的定向升级、自定义内容保留、LF/CRLF、幂等性和 Skill 字节一致性。加跑 M04 的升级入口回归后，合并结果为 10 项通过。弃用警告来自 `pytest_asyncio`。
- `git diff --check` 通过。当前源码的 `validate --diff` 未报告根入口漂移。工作区集成校验仍待 01 详档、重复 ADR 草稿清理、母库钩子和清单指纹同步，以及阶段总索引更新。发布预演输出与公开 CI 示例由对应节点完成集成核验。
