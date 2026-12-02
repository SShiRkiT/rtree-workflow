# 04-docs：取消状态、双归档与引用身份文档

**状态：** `[x]` 规范、模板与操作文档改写完成，待合回终验。\
**关联：** [M07](<_stage.md>) 与 [ADR-0009](<../../.decisions-files/0009-abandoned-branch-archive.md>)。

## 范围与验收

- 新增 `rtree_abandon_branch` 与 `abandon-branch` 的对外说明，保留 `rtree_archive_branch` 原签名，并写明两种归档互不替代。
- 写入 `[-]` 取消状态、取消详档固定字段、先登记后预览再确认的 SOP、恢复历史的边界，以及公开隔离与私有备份放行条件。
- 三份 rtree-workflow Skill 正文保持字节一致；`rtree-init` 不加模板副本。
- 验收仅做 `git diff --check`、三份 Skill 字节一致，以及行数门禁与本地链接自检；不运行 pytest，不刷新受管清单指纹。

## 改动清单

| 文件 | 改动 |
| --- | --- |
| [skills/rtree-workflow/SKILL.md](<../../../skills/rtree-workflow/SKILL.md>) | 新增第五节：`[-]` 取消状态、取消详档固定字段、先提交后归档的顺序、恢复历史边界与远端保护说明。 |
| [templates/.rtree/.misc/.skill/rtree-workflow/SKILL.md](<../../../templates/.rtree/.misc/.skill/rtree-workflow/SKILL.md>) | 与母本字节一致的模板副本。 |
| [.rtree/.misc/.skill/rtree-workflow/SKILL.md](<../../.misc/.skill/rtree-workflow/SKILL.md>) | 与母本字节一致的仓内副本。 |
| [skills/rtree-init/SKILL.md](<../../../skills/rtree-init/SKILL.md>) | 工具速查补第 10 个工具；D 章拆为已合回归档与未合并废弃归档；补 `abandon-branch` CLI、令牌失效、事务边界、恢复历史与纯净发布排除归档；工具总数改为十个。 |
| [AGENTS.md](<../../../AGENTS.md>) | 分支条款补两种归档与取消原因前置；收尾 DoD 补取消留痕提醒，保持 36 行未超 85 行上限。 |
| [templates/root/AGENTS.md.tpl](<../../../templates/root/AGENTS.md.tpl>) | 同上分支条款、引用身份与取消留痕，保留占位符和 41 行结构。 |
| [templates/.rtree/STATE.md.tpl](<../../../templates/.rtree/STATE.md.tpl>) | 状态行注明 `[-]` 含被替代且不等于验收完成；收尾段补取消详档固定字段与拟归档引用。 |
| [templates/.rtree/.state-files/M01-foundation/01-feature-template.md.tpl](<../../../templates/.rtree/.state-files/M01-foundation/01-feature-template.md.tpl>) | 取消记录区块补固定可读字段示例，不改既有表格列。 |
| [README.md](<../../../README.md>) | 工具表补 `abandon-branch`、`sync-check` 与工具总数；补两段 CLI 简例和双归档对照表；补引用身份、CI `--ref-name` 与源码升级说明。 |
| [examples/ci/README.md](<../../../examples/ci/README.md>) | 独立审计命令补 `--ref-name`；补来源/目标引用名与附注对象身份检查、历史基线不豁免归档、私有备份两项条件与推送后只能发现。 |
| [.rtree/OVERVIEW.md](<../../OVERVIEW.md>) | 目录与职责补 `branch_archive.py` 模块边界；Git 隔离段补两种归档。 |
| [.rtree/CONTEXT.md](<../../CONTEXT.md>) | 新增 merged / abandoned / superseded 术语与禁用说法。 |

## 进度与证据

- 三份 rtree-workflow Skill 用 `md5sum` 校验一致（同一摘要），副本由母本直接复制，未单独改写。
- `git diff --check` 无输出，未引入行尾空白或混合 EOL；改动沿用各文件原有 CRLF。
- 行数门禁：`AGENTS.md` 36 行（限 85）、`templates/root/AGENTS.md.tpl` 41 行；`.rtree/STATE.md` 与 `.rtree/DECISION.md` 本叶未改。
- 链接自检：新增链接均指向仓内实际文件，未新增 `rtree-init` 模板副本，未改 ADR 正文、M06 详档、STATE 总索引、DECISION 索引、manifest 与测试。
- 未运行 `pytest`，未刷新 `.rtree/.manifest.json` 的 `templates_sha256`；受管指纹同步与全量回归由 05 终验节点负责。
