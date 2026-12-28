# rtree-workflow 当前状态

**当前焦点：** 当前无进行中节点。

**状态标记：** `[ ]` 待办，`[>]` 进行中，`[x]` 阶段已定稿或子项已交付（子项交付不等于阶段通过用户验收），`[-]` 已取消（可记录替代方案，不表示验收完成）。

## 阶段进度树

- `[x]` **M01–M05 已完成**｜[M01 规范与模板](<.state-files/M01-spec-and-templates/_stage.md>) · [M02 初始化与升级](<.state-files/M02-initializer-cli/_stage.md>) · [M03 分支与纯净发布](<.state-files/M03-v2-branch-and-publish/_stage.md>) · [M04 持续同步与校验](<.state-files/M04-sync-gates-and-check/_stage.md>) · [M05 发布策略与工作区卫生](<.state-files/M05-publish-policy/_stage.md>)
- `[x]` **M06：公开历史基线与存量项目修复发布**｜[阶段详档](<.state-files/M06-history-baseline/_stage.md>)
- `[x]` **M07：未合并废弃分支归档**｜[阶段详档](<.state-files/M07-abandoned-branch/_stage.md>)
- `[x]` **M08：M06 与 M07 累计复核**｜[阶段详档](<.state-files/M08-cumulative-review/_stage.md>)
- `[x]` **M09：STATE.md 当前研发焦点去冗余规则与温和提醒**｜[阶段详档](<.state-files/M09-state-focus-dedup/_stage.md>)
- `[x]` **M10：校验性能优化**｜同目标加速 11.61 倍；初跑 442 通过、3 失败、1 跳过，定向复验 4 通过；静态工具缺失未验｜[阶段详档](<.state-files/M10-validate-performance/_stage.md>)
- `[x]` **M11：研发上下文生命周期与跨会话续接**｜A–E 已合回母库；定向回归 38 项通过，全量中途终止｜[阶段详档](<.state-files/M11-context-continuity/_stage.md>)
- `[x]` **CodeGraph MCP 标准接入**｜Skill、发布硬拒绝及 `AGENTS.md` 受管段升级已交付；定向回归 7 项通过｜[阶段详档](<.state-files/M12-codegraph/_stage.md>)
- `[x]` **M13：自定义纯净发布提交消息与预演线索**｜核心实现与阶段 4 终验已完成；定向 49 通过，全量 161 通过、1 跳过；真实 dry_run 预演与指纹同步通过｜[阶段详档](<.state-files/M13-custom-publish-message/_stage.md>)
- `[ ]` **M14：v3.0.0 架构精简与开源通用化重构**｜[ADR-0013](<.decisions-files/0013-v3-architecture-and-oss-rebuild.md>) 与 6 波次 12 叶子规格详档已定稿，待开启调度模式后并行实施｜[阶段详档](<.state-files/M14-v3-open-source-rebuild/_stage.md>)

## 基线与下一步

- **M14 回退基线（2026-12-28）：** `b22d1e71a2ef9d2bfcba963643fee10388b1d956`（`rtree-workflow` HEAD，v2.4.0 之后）；下一步由用户重新开启调度模式后按 Wave 1 → Wave 6 顺序派发执行，叶子 12 保持门禁等待。
- **回退基线：** M02 基线 `08bdc0c`（`main` 空首提交）；M03 基线 `2cd6f6bd63d4657c97f5ae237c7bf59047cb7248`；M04 回退至 `release-base/v2.0.0`。
- **测试精简（2026-12-22）：** 删除 21 个重型 Git 防御测试文件，剩余 150 项；全量 149 通过、1 跳过，93.15 秒。
- **Skill 描述更新（2026-12-23）：** 三份副本补充 PTC 模式调用约束，字节一致；相关回归 34 项通过。
- **CodeGraph 接入（2026-12-24）：** 纳入 rtree 标准接入规范、DSH MCP 示例与本地索引边界；Python MCP 实现保持不变。
- **M13 发布消息规范（2026-12-25）：** 回退基线 `1f5105007a2c5bf88f43b9facef731c1191da0ce`，核心实现合回 `fec41c79667a323d4276d7c4ef57e00f59931703`；新增 `message`、`pending_commits`、`message_warnings` 与 `Rtree-Source` Trailer，修订 ADR-0006 描述符预算并新增 ADR-0012；阶段 4 终验、清单指纹同步与真实 `dry_run` 预演均已通过。
- **发版记录**　`v2.4.0` 已通过自定义语义化发布消息纯净发布至本地 `repo-publish`（`8841678361327415f8925ac1905fd2866d99485d`）；轻量标签 `v2.4.0` 与该分支同指此提交，`release-base/v2.4.0` 与研发基线同指 `5862b445b99521c8c6510bc02ebc7c4ce5c33029`，自定义语义化发布消息与 Trailer 上线生效。
- **发版记录**　`v2.3.2` 已通过真实 MCP 纯净发布至本地 `repo-publish`（`6df40fa4384e87e7665a9489a71ac78b5550d5da`）；轻量标签 `v2.3.2` 与该分支同指此提交，`release-base/v2.3.2` 与研发基线同指 `10c7ec1761e1c261c35b5b3711b7717de9998042`。远端状态以远端实际引用为准。
- **发版记录**　`v2.2.0` 纳入 M04 本地模型排除及 M05 发布策略。版本来源、纯净发布和远端核验以 [M05 验收记录](<.state-files/M05-publish-policy/_stage.md>) 及对应 Git 引用为准。
