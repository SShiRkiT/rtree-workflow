# M08 · M06 与 M07 累计复核

**状态：** `[>]` 修复已合回，最终验收进行中。\
**依赖** [M06 已有交付](<../M06-history-baseline/_stage.md>)与 [M07 已有交付](<../M07-abandoned-branch/_stage.md>)。\
**范围** 以 [00-scope](<00-scope.md>) 记录的提交区间为准。

## 任务树

| 节点 | 范围与交付 | 依赖 |
| --- | --- | --- |
| [00-scope](<00-scope.md>) | `[x]` 登记累计区间、复核边界和验收条件 | M06、M07 |
| [01-history-and-publish](<01-history-and-publish.md>) | `[x]` 双父发布与固定历史基线修复已合回。新增 12 个真实 Git 场景 | 00 |
| [02-archive-core](<02-archive-core.md>) | `[x]` 旧归档识别和 partial 仓库检查顺序修复已合回。新增 22 个真实 Git 场景。01 与 02 共用定向回归 114 项通过（357.26 秒），检查顺序另经 2 项红测和 11 项绿测验证 | 00 |
| [03-gates-policy](<03-gates-policy.md>) | `[x]` CI 事件原始 Tag 绑定修复已合回。实际 YAML Bash 本地红绿验证通过，定向回归 39 项通过，CI 子集 8 项通过。GitHub 托管事件尚未实测 | 00 |
| `04-interfaces-docs` | `[x]` 同步解析、CLI 示例和受管资产修复均已交付并合回 | 00 |
| ↳ [04-sync-parser](<04-sync-parser.md>) | `[x]` 状态说明误判与模板列表节点漏读修复已合回，80 项定向回归通过（43.35 秒） | 00 |
| ↳ [04-docs](<04-docs.md>) | `[x]` README 与 Skill 的 CLI 归档示例和对应说明已定点修订并合回 | 00 |
| ↳ [04-assets](<04-assets.md>) | `[x]` scratch 受管资产修复已合回。两个真实 clone 场景覆盖修复前后，四项模板资源检查通过，缺少资产与 M07 断链已消除 | 00 |
| `05-validation` | `[>]` 隔离工作树正在对代码冻结版本执行唯一一轮最终完整 pytest，在仓外构建 wheel 并安装至独立虚拟环境，验证真实 CLI 与 MCP 十个工具 | 01 至 04 已合回，冻结于 `ce633f287b9b8edc50332304752c6e576a1ed86f` |
| `06-final` | `[ ]` 汇总累计覆盖、修复、复验、测试计数和工作流门禁结果 | 05 完成后 |

## 阶段验收

- 累计差异全覆盖，已确认问题完成修复与复验。
- 最终完整 pytest 无失败，记录通过数、跳过数和实际跳过原因。
- 仓外安装 wheel 后，CLI 和 MCP 十个工具可用。
- `sync-check` 和 `validate --diff` 通过，工程证据在 `06-final` 登记。
