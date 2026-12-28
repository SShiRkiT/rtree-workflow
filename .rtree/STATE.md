# rtree-workflow 当前状态

**当前焦点：** 当前无进行中节点（M14 全部收口，含 Wave 7 开源收口与 6 个活跃存量仓迁移）。

**状态标记：** `[ ]` 待办，`[>]` 进行中，`[x]` 阶段已定稿或子项已交付（子项交付不等于阶段通过用户验收），`[-]` 已取消（可记录替代方案，不表示验收完成）。

## 1. 当前研发焦点（Current Focus）

- 当前无进行中节点。M14 叶子 01–12 与 Wave 7 已全部收口：母库自举、UI 级双语 README 与 `docs/install.md`、junction 修复、6 个活跃存量仓迁移、源码 v2 兼容清理、`case_folding_collisions` O(n²) 修复均已完成；Wave 7 变更待用户审阅提交。

## 2. 并行开发看板（Parallel Work in Progress）

| 任务分支或 Agent | 功能节点 | 写入范围 | 前置依赖 / 状态 |
| --- | --- | --- | --- |
| 暂无 | — | — | Wave 7 已收口，无并行任务在途 |

## 3. 阶段进度总览（Stages & Features Overview）

状态：`[x]` 已完成 / `[>]` 进行中 / `[ ]` 待办 / `[-]` 已取消（含被替代）。`[-]` 表示功能取消而非验收完成，子项交付也不代表阶段通过验收。

- `[x]` **M01–M05** (folded): [M01 规范与模板](.state-files/M01-spec-and-templates/_stage.md) · [M02 初始化与升级](.state-files/M02-initializer-cli/_stage.md) · [M03 分支与纯净发布](.state-files/M03-v2-branch-and-publish/_stage.md) · [M04 持续同步与校验](.state-files/M04-sync-gates-and-check/_stage.md) · [M05 发布策略与工作区卫生](.state-files/M05-publish-policy/_stage.md)
- `[x]` **M06–M10** (folded): [M06 公开历史基线](.state-files/M06-history-baseline/_stage.md) · [M07 未合并废弃分支归档](.state-files/M07-abandoned-branch/_stage.md) · [M08 M06 与 M07 累计复核](.state-files/M08-cumulative-review/_stage.md) · [M09 STATE.md 焦点去冗余规则](.state-files/M09-state-focus-dedup/_stage.md) · [M10 校验性能优化](.state-files/M10-validate-performance/_stage.md)
- `[x]` **M11–M12** (folded): [M11 研发上下文生命周期与跨会话续接](.state-files/M11-context-continuity/_stage.md) · [M12 CodeGraph MCP 标准接入](.state-files/M12-codegraph/_stage.md)
- `[x]` **M13：自定义纯净发布提交消息与预演线索**｜核心实现与阶段 4 终验已完成；v3 重构后由 CLI 与 4 工具 MCP 承接｜[阶段详档](.state-files/M13-custom-publish-message/_stage.md)
- `[x]` **M14：v3.0.0 架构精简与开源通用化重构**｜Wave 1–7 全部收口：母库自举、UI 级双语 README 与 `docs/install.md`、junction 修复、6 个活跃存量仓迁移、源码 v2 兼容清理、`case_folding_collisions` O(n²) 修复；pytest 102 passed / validate ok / dsh-web validate 1.36s｜[阶段详档](.state-files/M14-v3-open-source-rebuild/_stage.md)
- `[x]` **M14 叶子 12：本机存量 v2 仓库平滑迁移**｜6 个活跃仓迁移并验收通过（`dsh-orchestrator` `3567ecf`、`rtree-bash` `829d1f9`、`rtree-preset` `35e1054`、`Smooth Scroll` `fc54944`、`rtree-ptc-preset` `819f559`、`dsh-web` `b89b0bd`）；3 项放弃（`Chaos of Magic Age`、`Cosmetic ingredient database ver3`、`video-crafter`）｜[12 迁移详档](.state-files/M14-v3-open-source-rebuild/12-sibling-v2-repos-upgrade.md)

## 4. 近期阻塞与风险提示（Blockers & Risks）

| 类型 | 问题与影响范围 | 负责人 | 下一步 / 解除条件 |
| --- | --- | --- | --- |
| 无 | 当前无阻塞；Wave 7 源码、测试、文档与 `.rtree/` 记录待审阅 | 用户 | 用户审阅后统一提交并重新发布 |

## 5. 最近更新（Recent Updates）

- **2026-12-28 · Wave 7 开源收口与源码 v2 兼容退场：** 完成 UI 级双语 README 与 `docs/install.md`、junction 修复；6 个活跃存量仓迁移并验收通过（`dsh-orchestrator` `3567ecf`、`rtree-bash` `829d1f9`、`rtree-preset` `35e1054`、`Smooth Scroll` `fc54944`、`rtree-ptc-preset` `819f559`、`dsh-web` `b89b0bd`），3 项放弃（`Chaos of Magic Age`、`Cosmetic ingredient database ver3`、`video-crafter`）；删除 `--converge-publish-branch`、`v2_legacy`、`is_legacy_v2_manifest`、`registered_root_entries` 与旧清单/钩子迁移路径，v2 清单返回结构化错误；`case_folding_collisions` 重写为 O(n) 并让 `validate` 跳过 `.rtree/.scratch/.tmp/`，`dsh-web` 只读 `rtree validate` 实测 1.36s `ok: true, errors: []`；全量 `pytest` → `102 passed`，母库 `rtree validate . --json` → `ok: true, errors: []`。

- **2026-12-28 · v3.0.0 正式发布与远端同步：** `rtree-workflow` 提交 `5316eb8` 已纯净发布至 `repo-publish` `8bbb4ce6ba28a5ba1022744818d6930ef586c4fa`（57 文件、0 违规），并经 `rtree push origin --version v3.0.0` 推送至 `origin/main` 与 `v3.0.0` Tag；研发主线同步推送至私有备份远端 `origin/rtree-workflow`。

- **2026-12-28 · M14 独立终验与 P1/P2 修复回归：** 修复 4 项 P1（`branch close --mode abandoned --dry-run` 退出码改为 0 与 README 对齐；存量仓 `setup` 跳过样板 `M01-foundation/` 与 `0000-adr-template.md` 并清理母库已生成的两项；`_markdown.parse_decision_status` 修正 `supersedes`/主动取代误判并清除 `engine.py` 重复正则与 7 处多余分号；`mcp_server.py` 清除 `warnings.warnings` 重复词）与 2 项 P2（母库 `AGENTS.md` 收敛为纯受管块使公开树自动省略、精简 `.gitignore`、清理清单无效 `docs/zh/**`、`.dsh-orchestrator/` 写入 `.git/info/exclude`）。补齐 4 条回归用例后全量复验通过：`pytest 91 passed in 28.22s`、`rtree validate` 0 错误、隔离克隆 `publish --dry-run` 57 文件 0 违规（公开树不含 `AGENTS.md`）。
- **2026-12-28 · M14 叶子 11 母库自举与 v3.0.0 终验：** 本地包 `rtree-workflow 3.0.0` 安装并验证 `rtree` / `rtree-workflow` / `rtree-mcp` 入口；`rtree setup . --lang zh` 完成 v2→v3 无损清单迁移（保留 `publish_branch: repo-publish`）、双钩子刷新与 `rtree.python` 写入、`AGENTS.md` 收敛为单一 `rtree-begin/end` 受管块；旧 ADR 0004/0005/0006/0007/0009/0011/0012/0013 状态与 `DECISION.md` 索引同步；删除 `.rtree/.misc/.skill/` 旧副本；历史详档与旧 ADR 正文中指向 v3 已删路径的失效链接剥离为纯文本；终验门禁通过（pytest `87 passed in 25.80s`、`rtree validate` `ok: true, errors: []`、隔离临时克隆 `rtree publish --dry-run` `ok: true / 57 文件 / 0 违规`、`rtree install-skills` 双演练）。母库直接 `rtree publish . --dry-run` 待用户提交本次 v3 改动后复跑（`publish_manifest` 仅读 HEAD 已提交清单，HEAD 仍为 v2 清单）。
- **2026-12-28 · M14 Wave 1–5 交付：** 叶子 01–10 完成核心契约/策略/Markdown、双语模板与单一 Skill、两分支发布与安全推送、本地钩子门禁、`close_branch`、多宿主 Skill 安装器、`setup/validate/state_fold` 引擎、CLI 与 4 工具 MCP、双语 README 与集成文档、<30 秒测试金字塔重建。
- **2026-12-25 · M13 发布消息规范：** 新增自定义语义化 `message`、`pending_commits`、`message_warnings` 与 `Rtree-Source` Trailer；`v2.4.0` 已纯净发布至本地 `repo-publish`（`8841678361327415f8925ac1905fd2866d99485d`）。
- **基线与发版记录：** `v3.0.0` 发布至 `repo-publish` `8bbb4ce6ba28a5ba1022744818d6930ef586c4fa`（来源 `5316eb809fd7ecd4a2b6c5df7f8a0bc0e93a2b57`，已推 `origin/main` 与 `v3.0.0`）；M14 回退基线 `b22d1e71a2ef9d2bfcba963643fee10388b1d956`（v2.4.0 之后）；`v2.4.0` 发布至 `repo-publish` `8841678361327415f8925ac1905fd2866d99485d`；`v2.3.2` 发布至 `repo-publish` `6df40fa4384e87e7665a9489a71ac78b5550d5da`；`v2.2.0` 见 [M05 验收记录](.state-files/M05-publish-policy/_stage.md)。远端状态以远端实际引用为准。
