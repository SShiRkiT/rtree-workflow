# M11 · 研发上下文生命周期与跨会话续接

**状态：** `[x]` A–E 已交付并合回母库；定向回归通过，全量回归中途由用户终止，详见 [E 验收记录](<04-integration-verification.md>)。\
**阶段目标：** 无外部上下文工具时也能可靠续接；同任务折叠不触发无差别复读；身份变化不误用旧证据。\
**决策依据：** [ADR-0010](<../../.decisions-files/0010-context-lifecycle-and-continuity.md>)。\
**回退基线：** `ca1181dee6314319e2e02b2402cea2c6ade534bc`（M01–M10 已完成）。

## 当前状态

- `rtree-workflow` 的 `c863cfc` 已含 A。主代理将 B、C、D 直接整合到该主线工作区，未在旧工作树继续开发。
- E 已更新总索引、受管指纹与验收记录。M11 完成后焦点已清空，无进行中节点。用户目录安装及 BC 宿主验证不在本次验收范围内。

## 验收证据（叶子 A：方向与基线）

- **编号：** M11 与 ADR-0010 开工前未被占用；方向基线为已核验的 `ca1181dee6314319e2e02b2402cea2c6ade534bc`。
- **交付：** 正式 ADR-0010（71 行，含 8 行事件矩阵与 6 项续接摘要最小内容）、决策索引追加一行、本阶段详档。
- **门禁：** 交付后 `python -m rtree_workflow validate . --json` 退出 0，errors、warnings、violations 均为空；`python -m rtree_workflow sync-check . --json` 退出 0，errors、warnings、violations 均为空。特性分支暂缓改总索引的 1 条低优先级提醒属预期。
- **范围：** 本叶仅修改上述三份规范文档；未改 `.rtree/STATE.md`、源码、测试、模板、Skill、清单或策略，未运行 pytest 与发布安装。

## 派工树

| 叶子 | 范围 | 依赖 | 状态 |
| --- | --- | --- | --- |
| A 方向与基线 | 正式 ADR、决策索引与阶段详档 | 无，先行 | `[x]` |
| [B 日常 Skill](<01-daily-skill.md>) | 三份受测 Skill 的续接与失效规则 | A | `[x]` |
| [C 行为与契约测试](<02-behavior-contract-tests.md>) | 续接行为走查与契约回归测试 | A，可与 B、D 并行 | `[x]` |
| [D 入口与术语](<03-entrypoints-terms.md>) | 研发入口、术语与路由 | A，可与 B、C 并行 | `[x]` |
| [E 集成与终验](<04-integration-verification.md>) | 总索引、阶段收口、受管指纹与终验 | B、C、D 完成并评审后串行 | `[x]` |

调度按接手时宿主状态执行。每个叶子只写自己的范围；失败时回报卡点、实际差异、命令与退出码、未验项，禁止自行扩域。

## 叶子交付范围与验收方法

### 叶子 A｜方向与基线（`[x]`）

- **唯一写入范围：** `.rtree/.decisions-files/0010-context-lifecycle-and-continuity.md`、`.rtree/DECISION.md`、`.rtree/.state-files/M11-context-continuity/_stage.md`。本叶详档为本 `_stage.md`。
- **交付范围：** 先行确认编号、事件矩阵、非目标与回退基线；落盘正式 ADR、决策索引行与本阶段详档；确定阶段目录并为各叶子分配独立详档。总索引只由主线负责人维护。
- **验收方法：** 核对 M11 与 ADR-0010 编号未被占用；回读三份交付确认含有本阶段目标、叶子 A–E 的唯一写入范围与验收方法，且 B–E 状态为 `[ ]`；运行 `python -m rtree_workflow validate . --json` 与 `python -m rtree_workflow sync-check . --json` 均退出 0，validate 的 errors、warnings、violations 均为空。

### 叶子 B｜日常 Skill（`[x]`）

- **唯一写入范围：** `skills/rtree-workflow/SKILL.md`、`templates/.rtree/.misc/.skill/rtree-workflow/SKILL.md`、`.rtree/.misc/.skill/rtree-workflow/SKILL.md`、`.rtree/.state-files/M11-context-continuity/01-daily-skill.md`。
- **交付范围：** 在三份受测 Skill 中写入续接与失效规则，采用 ADR-0010 的事件矩阵与续接摘要最小内容；保留事件驱动写入和门禁。调度关闭时主代理承担执行与同步责任。
- **验收方法：** 核对三份受测 Skill 为 LF 且字节一致（SHA-256 相同）；逐项确认事件矩阵、失效规则、摘要最小内容、事件驱动写入与门禁条款存在且未弱化；在 B 详档记录核对结果并按通用验收 SOP 运行定向回归与文档门禁。

### 叶子 C｜行为与契约测试（`[x]`）

- **唯一写入范围：** 相关 `tests/` 文件（含新增测试）与 `.rtree/.state-files/M11-context-continuity/02-behavior-contract-tests.md`。不改 `src/`、规范源或模板。
- **交付范围：** 编写下述场景的行为与契约测试；先区分现有失败与新增失败，不可通过删除原有语义保证来让测试转绿。逐项记录预期读取、实际动作与禁止动作。静态文案断言不能代替真实会话验证，未实测须注明。
- **行为走查场景：** 至少覆盖以下八项。
  1. 无 BC 的新会话。
  2. 同任务连续折叠两次。
  3. 摘要缺验收条件。
  4. 同 HEAD 但文件被改。
  5. 重启后存在在途任务。
  6. Fork 同仓和跨仓。
  7. 方向变更。
  8. 验收前仍执行门禁。
- **验收方法：** 运行通用验收 SOP 的定向回归，另跑新增测试；逐项提交走查记录，写明预期读取、实际动作、禁止动作和真实会话实测或未实测状态；按已知契约保留原有语义。

### 叶子 D｜入口与术语（`[x]`）

- **唯一写入范围：** `AGENTS.md`、`templates/root/AGENTS.md.tpl`、`.rtree/OVERVIEW.md`、`.rtree/CONTEXT.md` 及 `.rtree/.state-files/M11-context-continuity/03-entrypoints-terms.md`；按需改动。
- **交付范围：** 入口仅指向规则，不在入口重写规则正文；区分恢复与续接，保留渐进式读取。无须改动时交付对照结论，不制造空改动。
- **验收方法：** 逐文件核对路由可达、术语定义一致、渐进式读取保留且入口只指向规则；有改动时运行相关文档与模板门禁并在 D 详档记录证据；无改动时记录对照结论。

### 叶子 E｜集成与终验（`[x]`）

- **唯一写入范围：** `.rtree/STATE.md`、`.rtree/.state-files/M11-context-continuity/_stage.md` 的阶段收口、`.rtree/.state-files/M11-context-continuity/04-integration-verification.md`，以及按项目流程确认的必要的受管指纹。
- **交付范围：** 在 B、C、D 完成并评审后串行集成；由主线负责人独写总索引、阶段收口、E 详档与必要的受管指纹。按项目流程预览受管变化，不手改哈希绕过校验。记录定向与全量结果；合回后清理已完成焦点。用户安装另行确认。
- **验收方法：** 先 `rtree_sync_check`，再 `rtree_validate`；核对受管漂移、变更清单和未验证项。运行通用验收 SOP 的定向与全量测试并记录结果；确认变更范围仅含本次交付，运行态残留已清理。回报分开标注「母库已合回」「本机已安装」「BC 已验证」；没有证据的状态一律不标完成。

## 已知契约

- [焦点测试](<../../../tests/test_state_focus_dedup.py>) 分别检查写入规则和 DoD 引用，兼容母库「当前焦点」与模板编号标题。保留活跃项、无活跃占位、完成项移出与 90 行上限，另查历史归并条件。未改解析器。
- `tests/test_templates_v2.py:246-249` 核对受管模板与规范源字节一致。取消、归档和发布只可精简重复操作说明，保留触发条件、禁止项及 `rtree-init` 入口，并确认目标说明确实可达。

## 通用验收 SOP

- **定向回归：** `python -m pytest -q tests/test_state_focus_dedup.py tests/test_templates_v2.py tests/test_cumulative_line_endings.py`，另跑新增测试。
- **全量回归：** `python -m pytest -q`，由叶子 E 在集成阶段执行。
- **门禁次序：** 先运行 `python -m rtree_workflow sync-check . --json`，再运行 `python -m rtree_workflow validate . --json`；核对受管漂移、变更清单和未验证项。失败先定位，不用重复运行掩盖失败。
- **运行态卫生：** 测试或诊断不得在仓库根遗留 `.pytest_cache/` 等未登记运行态目录；可用 `-p no:cacheprovider` 避免生成缓存，或仅清理本次运行产生的残留后再跑门禁。不得修改 `.gitignore` 或发布策略清单来绕过。

## 受测 Skill 副本与安装边界

三份受测 Skill 副本：

1. `skills/rtree-workflow/SKILL.md`（日常规范源）。
2. `templates/.rtree/.misc/.skill/rtree-workflow/SKILL.md`（新项目模板）。
3. `.rtree/.misc/.skill/rtree-workflow/SKILL.md`（母库受管副本）。

本机 `D:\AI workspace\DeepseekHarness\.dsh\skills\rtree-workflow\SKILL.md` 是独立安装副本。母库改动不会自动证明宿主已更新；获准安装后先检查用户差异并备份，复核实际加载内容，不要覆盖独立改动。

## 范围边界

- 本阶段先做母库规范、模板与测试；具体实现内容由各叶子交付，方向与基线阶段不预写。
- 非目标以 [ADR-0010](<../../.decisions-files/0010-context-lifecycle-and-continuity.md>) 为准：不做 200K 出站保护，不做压缩经济性统计，不改 Python 引擎与 MCP 接口，不建常驻状态文件，不强制 YAML 校验，不把摘要当事实库。
- BC 等外部上下文工具的兼容性另案处理，不阻塞母库交付。独立 BC 工作包不在本仓派工，不能从本阶段推导出跨仓修改授权。

[阶段 ADR](<../../.decisions-files/0010-context-lifecycle-and-continuity.md>) · [决策索引](<../../DECISION.md>) · [STATE.md 总索引](<../../STATE.md>)
