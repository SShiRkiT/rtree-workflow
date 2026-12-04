# M09 · STATE.md 当前研发焦点去冗余规则与温和提醒

**状态：** `[x]` 已完成。\
**目标：** 在 `rtree-workflow` Skill、标准 `STATE.md` 模板与校验/同步诊断逻辑中固化「当前研发焦点仅保留活跃或阻塞节点」的去冗余规范，避免跨章节重复堆砌并挤占 `STATE.md` 的 90 行上限，同时不破坏存量仓库。

## 变更范围

- **Skill SOP 三份受管副本同步**（LF 字节一致）：[skills/rtree-workflow/SKILL.md](<../../../skills/rtree-workflow/SKILL.md>)、[templates 副本](<../../../templates/.rtree/.misc/.skill/rtree-workflow/SKILL.md>)、[母库 .rtree 副本](<../../.misc/.skill/rtree-workflow/SKILL.md>)，在「二、事件驱动写时机」与「三、主从职责与收尾核验（DoD）」中明确：`## 1. 当前研发焦点（Current Focus）` 仅记录进行中（`[>]`）或当前阻塞中的活跃节点（无则写「当前无进行中节点」），节点验收完成（`[x]`）、发版完成或已取消（`[-]`）同步回 `rtree-workflow` 后必须移出，只保留在 `## 3. 阶段进度总览` 与 `## 5. 最近更新`。
- **模板更新**：[STATE.md.tpl](<../../../templates/.rtree/STATE.md.tpl>) 在 `## 1. 当前研发焦点（Current Focus）` 下补充去冗余注释与「当前无进行中节点」占位提示，并补充 `## 5. 最近更新（Recent Updates）` 章节；保持 LF 换行且远低于 90 行上限。
- **温和提醒（非破坏性）**：[engine.py](<../../../src/rtree_workflow/engine.py>) 新增 `_state_focus_warnings`，接入 `rtree_validate` 与 `rtree_sync_check`（返回 `warnings` 与 `priority: "low"` 的 `.rtree/STATE.md` 提醒，`ok` 保持 `true`、`errors` 为空），忽略注释、代码块、活跃/阻塞条目及其他章节。
- **母库升级与指纹刷新**：通过 `rtree_upgrade` 同步母库 `.rtree/.misc/.skill/rtree-workflow/SKILL.md` 并刷新 [.manifest.json](<../../.manifest.json>) 中 `templates_sha256`（保持 `template_version: "2.1.0"` 不变）。
- **回归测试**：新增 [test_state_focus_dedup.py](<../../../tests/test_state_focus_dedup.py>) 覆盖三份 Skill 与模板内容/LF 字节、升级不覆盖既有 `STATE.md`、各类陈旧焦点温和提醒及零误报场景。

## 验收证据

- 定向回归（含 `test_state_focus_dedup.py`、`test_templates_v2.py`、`test_m04_sync_and_validate.py`、`test_cumulative_sync.py`、`test_cumulative_line_endings.py`、`test_branch_archive_interfaces.py`）：`107 passed`（0 failed）。
- 母库门禁：`python -m rtree_workflow sync-check . --json`、`python -m rtree_workflow validate . --diff --json` 与 `git diff --check` 均通过，零错误、零警告、零违规。
