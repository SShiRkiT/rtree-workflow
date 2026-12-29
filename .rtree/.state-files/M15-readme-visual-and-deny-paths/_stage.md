# M15：README 视觉产品化、`deny_paths` 自动剔除修复与发版指引增强

**状态：** `[x]` 已完成独立终验 PASS（2026-12-29：`pytest 111 passed in 58.08s`、`rtree validate` 0 错误、14 张公开视觉资产与 12 张独立实拍 PNG 过审、本机 DSH `SKILL.md` SHA-256 `e430faefad3fd7d777149334176a48e2f62d3123e30ee53b3bbcb3a0d73b67d7` 一致），正式提交并纯净发布。\
**主题：** 双语 README 极简小白化重塑与 1:1 对称、14 张公开视觉资产、修复 `publish_policy.deny_paths` 在 `rtree publish` 公开投影中只拦截不剔除的缺陷，并增强 `rtree-workflow` Skill 的 Publish SOP。

## 交付范围

- **双语 README 重塑：** `README.md` 与 `README.zh-CN.md` 重写为 1:1 对称的 222 行极简小白文档；Hero Banner 顶置第 1–5 行；明确说明首次应用后写入仓库根目录 `AGENTS.md`，后续所有本项目会话自动按 `.rtree/` 推进；同步说明 `publish_policy.deny_paths` 支持整份剔除 `AGENTS.md` 或其他内部路径。
- **14 张公开视觉资产（`docs/assets/`）：** 4 张双语双主题 Hero Banner SVG（去除左上冗余标签、左侧面板垂直居中，`rtree文件架构`/`User项目本体` 与 `rtree architecture`/`User project` 居中分区胶囊）；4 张双语双主题发布对比 SVG；6 张循环 GIF（四幕三层 R-Tree 协作 `collab-demo-{zh,en}.gif`、决策留痕 `adr-demo-{zh,en}.gif`、三轮纯白/紫框收拢交付 22.5s 慢速工具展示 `cli-demo-{zh,en}.gif`）。`tests/test_templates_and_docs.py` 补齐 3 项文档与资产契约测试（README HTML 媒体链接存在且在公开资产白名单内、SVG 安全无脚本/外链/内部术语、GIF 头合法与体积上限及循环块），文件共 7 项测试。
- **`publish_policy.deny_paths` 自动剔除修复：** `src/rtree_workflow/policy.py` 新增并导出 `matches_deny_paths`（`policy.py:202`）；`src/rtree_workflow/git_ops.py` 在 `_project_public_tree`、`_audit_tree_entries(project_tree=True)` 与 `publish_clean_tree`（`update-index --force-remove -z --stdin`）自动剔除命中路径（含显式 `AGENTS.md`），并在 `audit.excluded_paths` 输出；修复已豁免根目录与 `deny_paths`/`allow_paths` 组合误报，同时保持 `pre-push`、`pre-merge-commit`、公开树死链与未豁免 `.scratch/` 的严格拦截；`src/rtree_workflow/cli.py:427` 展示 `Excluded paths`；`docs/integrations/codegraph.md:102` 同步表述；新增 6 项单测与端到端回归测试（`tests/test_git_publish_and_push.py` 5 项、`tests/test_models_and_policy.py` 1 项）。
- **发版指引增强：** `skills/rtree-workflow/SKILL.md:88` Publish SOP（纯英文）补充发版/推送前主动检查并收尾 `.rtree/` 记录、按需 `rtree state fold`、关闭已合并短命分支（`rtree branch close --mode merged`）与 `rtree validate`，以及 `publish_policy.deny_paths`（含显式 `AGENTS.md`）在公开投影中自动剔除的说明。

## 验收与自检（2026-12-29）

- `python -B -m pytest -q -p no:cacheprovider` → `111 passed in 54.04s`。
- `rtree validate . --json` → `ok: true, errors: [], violations: []`（`STATE.md` 47 行，限额 120 行）。
- 公开视觉资产 14 张齐全（`docs/assets/`），双语 README 各 222 行。
- 本机已安装的 DSH 宿主 `rtree-workflow` Skill 副本已同步刷新，SHA-256 与 `skills/rtree-workflow/SKILL.md` 一致（`e430faefad3fd7d777149334176a48e2f62d3123e30ee53b3bbcb3a0d73b67d7`）。
- 独立终验 PASS（2026-12-29）：`pytest 111 passed in 58.08s`、`rtree validate` 0 错误、14 张公开视觉资产与 12 张独立实拍 PNG 过审、本机 DSH `SKILL.md` SHA-256 `e430faefad3fd7d777149334176a48e2f62d3123e30ee53b3bbcb3a0d73b67d7` 一致；正式提交并纯净发布。

[STATE.md](<../../STATE.md>)
