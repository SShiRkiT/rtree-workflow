# rtree-workflow 当前状态

**当前焦点：** M15 终验通过，正式提交并纯净发布。

**状态标记：** `[ ]` 待办，`[>]` 进行中，`[x]` 阶段已定稿或子项已交付（子项交付不等于阶段通过用户验收），`[-]` 已取消（可记录替代方案，不表示验收完成）。

## 1. 当前研发焦点（Current Focus）

- M15 终验通过：双语 README 极简重塑（各 222 行、1:1 对称、Hero Banner 顶置第 1–5 行）、14 张公开视觉资产（`docs/assets/`，与 12 张独立实拍 PNG 过审）、`publish_policy.deny_paths` 在 `rtree publish` 公开投影自动剔除缺陷修复、`rtree-workflow` Skill Publish SOP 增强；本机 DSH 宿主 Skill 副本 SHA-256 一致（`e430faefad3fd7d777149334176a48e2f62d3123e30ee53b3bbcb3a0d73b67d7`）；独立终验 `pytest 111 passed in 58.08s`、`rtree validate` 0 错误。当前正式提交至 `rtree-workflow` 并纯净发布。

## 2. 并行开发看板（Parallel Work in Progress）

| 任务分支或 Agent | 功能节点 | 写入范围 | 前置依赖 / 状态 |
| --- | --- | --- | --- |
| 暂无 | — | — | Wave 7 已收口，无并行任务在途 |

## 3. 阶段进度总览（Stages & Features Overview）

状态：`[x]` 已完成 / `[>]` 进行中 / `[ ]` 待办 / `[-]` 已取消（含被替代）。`[-]` 表示功能取消而非验收完成，子项交付也不代表阶段通过验收。

- `[x]` **M01–M05** (folded): [M01 规范与模板](.state-files/M01-spec-and-templates/_stage.md) · [M02 初始化与升级](.state-files/M02-initializer-cli/_stage.md) · [M03 分支与纯净发布](.state-files/M03-v2-branch-and-publish/_stage.md) · [M04 持续同步与校验](.state-files/M04-sync-gates-and-check/_stage.md) · [M05 发布策略与工作区卫生](.state-files/M05-publish-policy/_stage.md)
- `[x]` **M06–M10** (folded): [M06 公开历史基线](.state-files/M06-history-baseline/_stage.md) · [M07 未合并废弃分支归档](.state-files/M07-abandoned-branch/_stage.md) · [M08 M06 与 M07 累计复核](.state-files/M08-cumulative-review/_stage.md) · [M09 STATE.md 焦点去冗余规则](.state-files/M09-state-focus-dedup/_stage.md) · [M10 校验性能优化](.state-files/M10-validate-performance/_stage.md)
- `[x]` **M11–M12** (folded): [M11 研发上下文生命周期与跨会话续接](.state-files/M11-context-continuity/_stage.md) · [M12 CodeGraph MCP 标准接入](.state-files/M12-codegraph/_stage.md)
- `[x]` **M13** (folded): [M13](.state-files/M13-custom-publish-message/_stage.md)
- `[x]` **M14：v3.0.0 架构精简与开源通用化重构**｜Wave 1–7 全部收口：母库自举、UI 级双语 README 与 `docs/install.md`、junction 修复、6 个活跃存量仓迁移、源码 v2 兼容清理、`case_folding_collisions` O(n²) 修复；pytest 102 passed / validate ok / dsh-web validate 1.36s｜[阶段详档](.state-files/M14-v3-open-source-rebuild/_stage.md)
- `[x]` **M14 叶子 12：本机存量 v2 仓库平滑迁移**｜6 个活跃仓迁移并验收通过（`dsh-orchestrator` `3567ecf`、`rtree-bash` `829d1f9`、`rtree-preset` `35e1054`、`Smooth Scroll` `fc54944`、`rtree-ptc-preset` `819f559`、`dsh-web` `b89b0bd`）；3 项放弃（`Chaos of Magic Age`、`Cosmetic ingredient database ver3`、`video-crafter`）｜[12 迁移详档](.state-files/M14-v3-open-source-rebuild/12-sibling-v2-repos-upgrade.md)
- `[x]` **M15：README 视觉产品化、`deny_paths` 自动剔除修复与发版指引增强**｜14 张公开视觉资产与 222 行 1:1 双语 README 落地；`publish_policy.deny_paths` 在公开投影自动剔除并输出 `excluded_paths`；Skill Publish SOP 增强；`pytest 111 passed in 58.08s` / `rtree validate` 0 错误 / 独立终验 PASS；正式提交并纯净发布｜[阶段详档](.state-files/M15-readme-visual-and-deny-paths/_stage.md)

## 4. 近期阻塞与风险提示（Blockers & Risks）

| 类型 | 问题与影响范围 | 负责人 | 下一步 / 解除条件 |
| --- | --- | --- | --- |
| 无 | 当前无阻塞；M15 终验通过，正式提交并纯净发布 | 用户 | 按发布 SOP 提交至 `rtree-workflow` 并执行 `rtree publish` 纯净发布 |

## 5. 最近更新（Recent Updates）

- **2026-12-29 · M15 README 视觉产品化与 deny_paths 自动剔除修复：** 双语 `README.md`/`README.zh-CN.md` 重塑为 1:1 对称的 222 行小白化文档，Hero Banner 顶置第 1–5 行，明确首次应用写入根目录 `AGENTS.md` 且后续所有本项目会话自动按 `.rtree/` 推进，并说明 `publish_policy.deny_paths` 支持整份剔除 `AGENTS.md` 或其他内部路径；`docs/assets/` 新增 14 张公开视觉资产（4 张双语双主题 Hero Banner SVG、4 张双语双主题发布对比 SVG、6 张循环 GIF：四幕 `collab`/`adr` 演示与 22.5s 慢速 `cli-demo`）并补齐媒体链接/SVG 安全/GIF 体积与循环契约测试；修复 `publish_policy.deny_paths` 只拦截不剔除缺陷：`policy.py` 新增并导出 `matches_deny_paths`，`git_ops.py` 在 `_project_public_tree`/`_audit_tree_entries`/`publish_clean_tree` 自动剔除命中路径（含显式 `AGENTS.md`）并输出 `audit.excluded_paths`，修复已豁免根目录组合误报且保持 `pre-push`/`pre-merge-commit`/死链/未豁免 `.scratch/` 严格拦截，`cli.py` 展示 `Excluded paths`，`docs/integrations/codegraph.md:102` 同步表述；`skills/rtree-workflow/SKILL.md:88` Publish SOP 补充发版前收尾检查与 `deny_paths` 剔除说明；研发自检 `pytest 111 passed in 54.04s`；独立终验 PASS：`pytest 111 passed in 58.08s`、`rtree validate` 0 错误、14 张公开视觉资产与 12 张独立实拍 PNG 过审、本机 DSH `SKILL.md` SHA-256 `e430faefad3fd7d777149334176a48e2f62d3123e30ee53b3bbcb3a0d73b67d7` 一致，正式提交并纯净发布。

- **2026-12-28 · Wave 7 开源收口与源码 v2 兼容退场：** 完成 UI 级双语 README 与 `docs/install.md`、junction 修复；6 个活跃存量仓迁移并验收通过（`dsh-orchestrator` `3567ecf`、`rtree-bash` `829d1f9`、`rtree-preset` `35e1054`、`Smooth Scroll` `fc54944`、`rtree-ptc-preset` `819f559`、`dsh-web` `b89b0bd`），3 项放弃（`Chaos of Magic Age`、`Cosmetic ingredient database ver3`、`video-crafter`）；删除 `--converge-publish-branch`、`v2_legacy`、`is_legacy_v2_manifest`、`registered_root_entries` 与旧清单/钩子迁移路径，v2 清单返回结构化错误；`case_folding_collisions` 重写为 O(n) 并让 `validate` 跳过 `.rtree/.scratch/.tmp/`，`dsh-web` 只读 `rtree validate` 实测 1.36s `ok: true, errors: []`；全量 `pytest` → `102 passed`，母库 `rtree validate . --json` → `ok: true, errors: []`。

- **2026-12-28 · v3.0.0 正式发布与远端同步：** `rtree-workflow` 提交 `5316eb8` 已纯净发布至 `repo-publish` `8bbb4ce6ba28a5ba1022744818d6930ef586c4fa`（57 文件、0 违规），并经 `rtree push origin --version v3.0.0` 推送至 `origin/main` 与 `v3.0.0` Tag；研发主线同步推送至私有备份远端 `origin/rtree-workflow`。

- **2026-12-28 · M14 独立终验与 P1/P2 修复回归：** 修复 4 项 P1（`branch close --mode abandoned --dry-run` 退出码改为 0 与 README 对齐；存量仓 `setup` 跳过样板 `M01-foundation/` 与 `0000-adr-template.md` 并清理母库已生成的两项；`_markdown.parse_decision_status` 修正 `supersedes`/主动取代误判并清除 `engine.py` 重复正则与 7 处多余分号；`mcp_server.py` 清除 `warnings.warnings` 重复词）与 2 项 P2（母库 `AGENTS.md` 收敛为纯受管块使公开树自动省略、精简 `.gitignore`、清理清单无效 `docs/zh/**`、`.dsh-orchestrator/` 写入 `.git/info/exclude`）。补齐 4 条回归用例后全量复验通过：`pytest 91 passed in 28.22s`、`rtree validate` 0 错误、隔离克隆 `publish --dry-run` 57 文件 0 违规（公开树不含 `AGENTS.md`）。
- **2026-12-28 · M14 叶子 11 母库自举与 v3.0.0 终验：** 本地包 `rtree-workflow 3.0.0` 安装并验证 `rtree` / `rtree-workflow` / `rtree-mcp` 入口；`rtree setup . --lang zh` 完成 v2→v3 无损清单迁移（保留 `publish_branch: repo-publish`）、双钩子刷新与 `rtree.python` 写入、`AGENTS.md` 收敛为单一 `rtree-begin/end` 受管块；旧 ADR 0004/0005/0006/0007/0009/0011/0012/0013 状态与 `DECISION.md` 索引同步；删除 `.rtree/.misc/.skill/` 旧副本；历史详档与旧 ADR 正文中指向 v3 已删路径的失效链接剥离为纯文本；终验门禁通过（pytest `87 passed in 25.80s`、`rtree validate` `ok: true, errors: []`、隔离临时克隆 `rtree publish --dry-run` `ok: true / 57 文件 / 0 违规`、`rtree install-skills` 双演练）。母库直接 `rtree publish . --dry-run` 待用户提交本次 v3 改动后复跑（`publish_manifest` 仅读 HEAD 已提交清单，HEAD 仍为 v2 清单）。
- **2026-12-28 · M14 Wave 1–5 交付：** 叶子 01–10 完成核心契约/策略/Markdown、双语模板与单一 Skill、两分支发布与安全推送、本地钩子门禁、`close_branch`、多宿主 Skill 安装器、`setup/validate/state_fold` 引擎、CLI 与 4 工具 MCP、双语 README 与集成文档、<30 秒测试金字塔重建。
- **2026-12-25 · M13 发布消息规范：** 新增自定义语义化 `message`、`pending_commits`、`message_warnings` 与 `Rtree-Source` Trailer；`v2.4.0` 已纯净发布至本地 `repo-publish`（`8841678361327415f8925ac1905fd2866d99485d`）。
- **基线与发版记录：** `v3.0.0` 发布至 `repo-publish` `8bbb4ce6ba28a5ba1022744818d6930ef586c4fa`（来源 `5316eb809fd7ecd4a2b6c5df7f8a0bc0e93a2b57`，已推 `origin/main` 与 `v3.0.0`）；M14 回退基线 `b22d1e71a2ef9d2bfcba963643fee10388b1d956`（v2.4.0 之后）；`v2.4.0` 发布至 `repo-publish` `8841678361327415f8925ac1905fd2866d99485d`；`v2.3.2` 发布至 `repo-publish` `6df40fa4384e87e7665a9489a71ac78b5550d5da`；`v2.2.0` 见 [M05 验收记录](.state-files/M05-publish-policy/_stage.md)。远端状态以远端实际引用为准。
