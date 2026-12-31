# ADR-0012：自定义纯净发布提交消息与预演变更线索

**状态：** 已接受（Accepted）；由 [ADR-0013](<0013-v3-architecture-and-oss-rebuild.md>) 修订。\
**日期：** 2026-12-25
**决策者：** rtree-workflow 维护者
**回退基线：** 1f5105007a2c5bf88f43b9facef731c1191da0ce
**演进关系：** 修订 ADR-0005（纯净发布提交消息与追溯 Trailer）、修订 ADR-0006（MCP 描述符预算计法）

> **v4.0 现行边界（见 [ADR-0015](<0015-v4-minimal-core-pr-merge-and-reverse-audit.md>)）**：`message_warnings` 内部词表、Conventional 正则与 `<150` 字节描述预算已退役；`publish` 支持多段 `-m` 与 `-F/--file`（含 `-` stdin），仅对单行消息发 1 条极简非阻断正文提示。

## 背景与问题

纯净发布生成面向外部读者的 `repo-publish` 提交历史。既有默认占位提交标题无法准确表达对外变更内容，且预演阶段缺少待发布变更线索与公开消息卫生检查，容易导致公开提交信息缺乏语义或误带内部元数据词。

## 决策

1. **统一新增 `message` 参数：** Python API（`publish`、`engine.publish`、`git_ops.publish_clean_tree`）新增关键字参数 `message: str | None = None`；CLI `publish` 新增 `--message` / `-m`（帮助文本：`对外公开的发布提交消息（dry-run 可选，正式发布必填）`）；MCP `rtree_publish` 的 `properties` 新增 `message`（`type: string`），`required` 仍为 `['path']`，空白串由 `_NON_BLANK_ARGUMENTS` 在协议层返回 `-32602`。
2. **正式发布必填，预演可省：** `dry_run=False` 正式发布时强制要求非空 `message`（缺失报 `正式发布必须提供非空提交消息（message）；可先执行 dry_run=true 获取待发布变更线索。`，纯空白报 `发布提交消息不能为空。`），拒绝写入并保持 `repo-publish` 与 Tag 不变。`dry_run=True` 允许省略 `message`，不创建带默认占位标题的悬空提交（有变更时返回 `changed=True, publish_commit=None, message=None`），同时完整返回 `audit` 与 `pending_commits` 供起草公开提交消息；传入 `message` 时返回格式化后的 `message`、`message_warnings` 与预演 `publish_commit`。
3. **`Rtree-Source` Trailer 规范化（`_format_publish_message`）：** 统一换行为 `\n` 并去除首尾多余空白，支持单行标题或 Conventional Commits 多行正文；若末行非空文本已等于 `Rtree-Source: <source_oid>` 则不重复追加，否则以空行分隔自动追加到正文最底行，使 GitHub 提交列表首行保持干净语义化标题，展开详情仍保留 ADR-0005 双向追溯链。
4. **待发布变更线索 `pending_commits`（`_pending_commits`）：** 从上一条 `repo-publish` 提交解析最后一条 `Rtree-Source` 哈希；可达且为 `source_oid` 祖先时，提取 `last_source..source_oid` 范围内最多 50 条提交（优先 `--no-merges`，空时回退 `--first-parent`），过滤仅修改内部元数据或策略拒绝路径的噪音提交，仅返回至少含一条公开有效路径的 `[{oid, subject}]`；无历史基线或不可达时安全返回 `[]`。
5. **非阻塞公开消息卫生检查 `message_warnings`（`_publish_message_warnings`）：** 对追加 Trailer 前的原始消息检查三项：(a) 首行超过 72 字符提醒可能折行截断；(b) 首行不符合 Conventional Commits（`feat`/`fix`/`bugfix`/`docs`/`style`/`refactor`/`perf`/`test`/`build`/`ci`/`chore`/`revert` 及可选 `(scope)`/`!`）提醒；(c) 大小写不敏感扫描 9 个内部元数据词（`.rtree`、`AGENTS.md`、`rtree-workflow`、`.scratch`、`release-base/`、`archive/abandoned/`、`.state-files`、`.decisions-files`、`.manifest.json`），防公开提交信息泄密。
6. **MCP 描述符预算修订（修订 ADR-0006）：** 新增 `message` 后 `rtree_publish` 的 UTF-8 字节预算仍严格 `< 150`（`377 // 3 = 125`），`tests/test_protocol.py` 中逐字符拆分 JSON 标点的正则启发式计数由 147 升至 161；保持字节预算 `< 150` 不变，仅将该正则上限微调至 `180`，不通过删减 JSON Schema 字段类型凑预算。

## 备选方案与取舍

- **继续保留默认占位标题、正式发布 `message` 可选：** 放弃，无法消除无语义的公开提交标题。
- **由引擎自动拼接内部 commit subject 作为发布提交消息：** 放弃，容易把内部元数据路径、过程记录或敏感词直接带入公开历史。
- **删除 JSON Schema 字段类型以压低标点正则计数：** 放弃，削弱 MCP 协议契约与客户端参数校验。
- **卫生检查直接硬拦截正式发布：** 放弃，误报成本高，改以非阻塞 `message_warnings` 呈报并在人工审批环节复核。

## 后果与回退

- 正式发布调用方须显式提供非空 `message`；预演调用向后兼容，可省略 `message` 并直接利用 `pending_commits` 起草公开提交消息。
- 核心实现已合回 `fec41c79667a323d4276d7c4ef57e00f59931703`（7 个文件）；如需回退，可基于基线 `1f5105007a2c5bf88f43b9facef731c1191da0ce` 还原代码并同步撤回技能文档改动。

## 验收依据

- 阶段 2 定向测试 `tests/test_publish_message.py` + `tests/test_protocol.py` 共 `14 passed`；worktree 全量测试 `159 passed, 1 skipped`（2 项既有 Windows 沙箱句柄抖动用例重试通过，非本次改动引入）。
- 阶段 4 合回后的最终全量验收与真实 `dry_run` 预演记录将在收尾时补记至 M13 阶段详档。

[决策索引](<../DECISION.md>) · [ADR-0005](<0005-v2-branch-and-publish-model.md>) · [ADR-0006](<0006-continuous-sync-gates-and-diff-check.md>)
