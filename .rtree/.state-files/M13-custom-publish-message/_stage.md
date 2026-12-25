# M13：自定义纯净发布提交消息与预演线索

## 目标

要求正式纯净发布提供面向公开读者的语义化提交消息 `message`，在预演阶段提供 `pending_commits` 变更线索与非阻塞 `message_warnings` 卫生检查，并自动规范化 `Rtree-Source` 追溯 Trailer。

## 交付

- 核心实现已合回 `fec41c79667a323d4276d7c4ef57e00f59931703`（回退基线 `1f5105007a2c5bf88f43b9facef731c1191da0ce`），涉及 `src/rtree_workflow/__init__.py`、`cli.py`、`engine.py`、`git_ops.py`、`mcp_server.py`、`tests/test_protocol.py`、`tests/test_publish_message.py`。
- API / CLI（`--message`、`-m`）/ MCP（`rtree_publish.properties.message`，`required` 仍为 `['path']`）统一支持 `message`；正式发布强制非空，预演可省且不产生默认占位悬空提交。
- 新增 `_format_publish_message`（`Rtree-Source` Trailer 去重与底行追加）、`_pending_commits`（最多 50 条公开有效提交线索）与 `_publish_message_warnings`（72 字符、Conventional Commits 与 9 项内部元数据词检查）。
- 修订 ADR-0006 描述符计数约束：`rtree_publish` UTF-8 字节预算保持 `< 150`（`377 // 3 = 125`），`tests/test_protocol.py` 标点正则启发式上限微调至 `180`。
- 文档同步：新增 ADR-0012 并更新 `.rtree/DECISION.md`、`.rtree/STATE.md`、`skills/rtree-init/SKILL.md`、三份字节一致的 `rtree-workflow/SKILL.md` 与 `README.md`。

## 验收

- 阶段 2 定向测试 `tests/test_publish_message.py` + `tests/test_protocol.py`：`14 passed`。
- 阶段 2 worktree 全量测试：`159 passed, 1 skipped`（2 项既有 Windows 沙箱句柄抖动用例重试通过，非本次改动引入）。
- 三份日常 Skill 副本更新后字节完全一致。
- 阶段 4 合回后的最终全量验收、清单指纹刷新与真实 `dry_run` 预演待后续工程节点收尾补记。

[ADR-0012](<../../.decisions-files/0012-custom-publish-message.md>) · [STATE.md](<../../STATE.md>)
