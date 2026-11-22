# M04 / 01：模板与文档同步门禁

**状态：** `[x]` 已完成。\
**任务标识：** `01-templates-and-docs`。\
**决策依据：** [ADR-0006](<../../.decisions-files/0006-continuous-sync-gates-and-diff-check.md>)；本叶子已完成模板、Skill、入口、概览与 Markdown 兼容升级改动。

## 实际改动

- 新增母库 [skills/rtree-workflow/SKILL.md](<../../../skills/rtree-workflow/SKILL.md>)，并新增目标项目模板本地兜底 [templates/.rtree/.misc/.skill/rtree-workflow/SKILL.md](<../../../templates/.rtree/.misc/.skill/rtree-workflow/SKILL.md>)；两份内容保持一致，覆盖读时机、四类文档事件驱动写入矩阵、主从职责和收尾核验。
- 精简母库 [AGENTS.md](<../../../AGENTS.md>) 与 [templates/root/AGENTS.md.tpl](<../../../templates/root/AGENTS.md.tpl>)，移除“新会话”措辞，顶部强制指向 `skill` 工具和本地 Skill；底部仅保留持续同步与提交门禁指向。
- [skills/rtree-init/SKILL.md](<../../../skills/rtree-init/SKILL.md>) 明确聚焦初始化、接管、校验、升级、发布和归档，日常规范交由 `rtree-workflow` Skill。
- [src/rtree_workflow/_markdown.py](<../../../src/rtree_workflow/_markdown.py>) 将受管标题更新为“持续同步与提交门禁（Definition of Done）”，兼容旧“会话收尾同步门禁”标题、旧同步正文和“新会话”路由文案，升级时保留自定义章节。
- 更新 [.rtree/OVERVIEW.md](<../../OVERVIEW.md>) 与 [templates/.rtree/OVERVIEW.md.tpl](<../../../templates/.rtree/OVERVIEW.md.tpl>)，补齐四类文档读写触发、主从分工和同步诊断入口，清理母库 v1 `workflow` 与 M02 未开发残留。
- ADR-0006 改为正式记录母库 Skill 与目标项目本地兜底路径，去除待确认表述。

## 验收证据

- `AGENTS.md` 共 35 行，低于 85 行上限；母库与模板均不含“新会话”。
- 两份 Skill 内容逐字一致；模板链接指向存在的本地 Skill。
- 运行 `python -m py_compile src/rtree_workflow/_markdown.py` 通过。
- 运行 `python -m pytest -q tests/test_templates_v2.py` 作为回归检查；旧迁移用例若仍断言旧标题，需由 M04 测试叶子同步断言，本文档不修改 `tests/`。
- `.rtree/` 同步核验：已更新 `.rtree/OVERVIEW.md`、模板概览、ADR-0006 与本功能详档；未修改 `.rtree/STATE.md`，因当前为特性分支并行期，合回 `rtree-workflow` 后由主代理同步总索引。
