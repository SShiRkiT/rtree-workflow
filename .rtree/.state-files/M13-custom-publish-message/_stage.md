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
- 阶段 4 清单指纹已同步：`.rtree/.manifest.json` 中 `templates_sha256['.rtree/.misc/.skill/rtree-workflow/SKILL.md']` 由 `aa76b0d4…` 更新为 `2e509acc…`（仅该字段变动）；`.rtree/.misc/`、`skills/`、`templates/` 下三份 `rtree-workflow/SKILL.md` 字节完全一致（SHA-256 均为 `2e509acca2514d6a2b6f9bdcce08307ec4b1a2d6dfd9908a5c7718de38973092`）。
- 阶段 4 真实仓库 `publish --dry-run` 实测（HEAD `7f46a64c38e1e838ba3e02797568284eb40233d1`，`repo-publish` 全程保持 `6df40fa4384e87e7665a9489a71ac78b5550d5da` 未移动）：
  - 实测 A（省略 message）：`ok=true, changed=true, message=null, publish_commit=null, message_warnings=[]`，审计 48 个公开路径且无违规，`pending_commits` 提取出 7 条公开有效提交（含 M13 文档 `7f46a64`、M13 核心实现 `fec41c7` 与 M12 `1f51050`）。
  - 实测 B（标准语义化 message）：`ok=true`，`message` 首行为 `feat(publish): support custom publish message and preview clues` 且末尾追加 `Rtree-Source: 7f46a64c38e1e838ba3e02797568284eb40233d1`，`message_warnings=[]`，`publish_commit` 非空（预演生成提交对象，ref 未移动）。
  - 实测 C（`update .rtree publish stuff`）：`ok=true`，`message_warnings` 同时命中非 Conventional Commits 提醒与内部元数据词 `.rtree` 泄密提醒。
  - 实测 D（`dry_run=false` 省略 message）：退出码 `1`，`ok=false`，报错 `正式发布必须提供非空提交消息（message）；可先执行 dry_run=true 获取待发布变更线索。`，未写入 ref 或 tag。
- 阶段 4 测试计数：指定 5 文件定向回归 `49 passed`；全量测试 `161 passed, 1 skipped`（无新增跳过）。默认 pytest fd 级捕获在当前 Windows 沙箱中会偶发/密集触发既有 `subprocess` `DuplicateHandle` 句柄异常（`WinError 6`：默认捕获下定向为 `48 passed, 1 failed`、全量为 `160 passed, 1 skipped, 1 failed`，失败均为未改动的 `tests/test_templates_v2.py::TemplatesV2Tests::test_scratch_gitignore_tracks_notes_and_ignores_outputs` 管道创建阶段，非断言失败）；改用 `--capture=sys` 规避沙箱 fd 句柄冲突后，定向 `49 passed`、全量 `161 passed, 1 skipped` 全部通过，单测 `-s` 连续 3 次复跑亦全部通过。
- 阶段 4 门禁结果：`validate . --diff --json` 与 `sync-check . --json` 均返回 `ok: true`，`errors`、`warnings`、`violations` 均为空；根目录 `.pytest_cache` 已清理。

[ADR-0012](<../../.decisions-files/0012-custom-publish-message.md>) · [STATE.md](<../../STATE.md>)
