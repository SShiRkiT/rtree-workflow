# M14 01 · 核心契约、策略模型与 Markdown 确定性算法

**状态：** `[ ]` 待办\
**波次 / 依赖：** Wave 1（无前置依赖，与 [叶子 02](<02-templates-skills-packaging.md>) 并行）\
**决策依据：** [ADR-0013](<../../.decisions-files/0013-v3-architecture-and-oss-rebuild.md>)\
**回退基线：** `b22d1e71a2ef9d2bfcba963643fee10388b1d956`

## 唯一写入范围（Write Scope）

- `src/rtree_workflow/models.py`
- `src/rtree_workflow/policy.py`
- `src/rtree_workflow/history_policy.py`
- `src/rtree_workflow/_markdown.py`
- `src/rtree_workflow/_files.py`
- `src/rtree_workflow/detector.py`
- `templates/policy/manifest-policy.schema.json`
- 本详档 `.rtree/.state-files/M14-v3-open-source-rebuild/01-core-models-policy-markdown.md`

## 交付规格与接口契约

1. **`models.py`（v3 常量与 Manifest 数据结构）**
   - 升级版本常量：`TEMPLATE_VERSION = "3.0.0"`、`GIT_MODEL_V3 = "v3"`、`DEFAULT_PUBLISH_BRANCH = "main"`、`WORKFLOW_BRANCH = "rtree-workflow"`、`WORKFLOW_REF = "refs/heads/rtree-workflow"`、`PRIVATE_BACKUP_REMOTE_CONFIG = "rtree.privateBackupRemote"`、`PYTHON_CONFIG_KEY = "rtree.python"`、`RTREE_SOURCE_TRAILER = "Rtree-Source"`、`ARCHIVE_TAG_PREFIX = "archive/"`。
   - **删除**：`GIT_MODEL_V1`、`RELEASE_BASE_TAG_PREFIX`、`RULE_FILES`、`CommandKey`、`CommandMap`、`COMMAND_PLACEHOLDERS`、`RuleFile`、`Migration`、`SKILL_DIR`、`WORKFLOW_SKILL` 等旧 v1/v2 残留。
   - 调整行数上限：`LINE_LIMITS = {"AGENTS.md": 85, ".rtree/STATE.md": 120, ".rtree/DECISION.md": 100}`。
   - 定义 v3 `Manifest` / `ManifestData` 字段：
     - `template_version: str`（`"3.0.0"`）
     - `git_model: str`（`"v3"`）
     - `branch: str`（`"rtree-workflow"`）
     - `publish_branch: str`（默认 `"main"`，接管或迁移时按实际分支保留）
     - `lang: Literal["en", "zh"]`（默认 `"en"`）
     - `hooks_enabled: bool`（默认 `True`）
     - `hooks_sha256: dict[str, str]`
     - `publish_policy: PublishPolicyData`（`deny_paths: list[str]`、可选 `allow_paths: list[str]`、可选 `history_baseline: str`）
     - `workspace_hygiene: WorkspaceHygieneData`（`forbidden_root_entries: list[str]`、`exempt_root_entries: list[str]`）
   - 不再保存 `templates_sha256`、`migrated_rules`、`managed_agents`、`registered_root_entries`。
   - 定义 `RTREE_BLOCK_BEGIN = "<!-- rtree-begin -->"` 与 `RTREE_BLOCK_END = "<!-- rtree-end -->"`。

2. **`policy.py` 与 `templates/policy/manifest-policy.schema.json`（反转卫生模型 + 空默认黑名单）**
   - `_DEFAULT_DENY_PATHS = ()`（空元组，不再硬编码 `docs/zh/**` 或 `.codegraph/**`）。
   - `_DEFAULT_FORBIDDEN_ROOT_ENTRIES = (".scratch", ".state-files", ".decisions-files", ".misc", ".tmp")`（移出 `.agents`、`.dsh-isolated`）。
   - 彻底删除 `_RUNTIME_ROOT_ENTRIES`（`node_modules`、`.venv`、`dist`、`build`、`target`、`.pytest_cache` 等）和隐藏目录误判逻辑。
   - `scan_root(root: Path, manifest: dict) -> list[dict]` 仅拦截位于根目录且命中 `forbidden_root_entries` 且不在 `exempt_root_entries` 中的条目（忽略符号链接跟随，大小写归一化去重）；不再扫描或调用 `git ls-files`。
   - 提供 `detect_confusing_root_entries(root: Path) -> list[str]` 供 `rtree setup` 接管阶段识别已有混淆根目录并向用户发起迁移/豁免决策。
   - 更新 `validate_manifest` 与 `manifest-policy.schema.json` 为 v3 结构（兼容读取旧 v2 清单给 `setup` 做迁移识别，可提供 `is_legacy_v2_manifest(data)` 辅助函数）。
   - 报错信息全部使用清晰英文。

3. **`history_policy.py`（仅保留有效历史基线校验）**
   - 保留 `checked_history_baseline` 与历史范围豁免计算；确保报错均为英文。

4. **`_markdown.py`（确定性 Markdown 引擎核心）**
   - **块级注入与剥离：**
     - `strip_rtree_block(text: str) -> str | None`：剥离 `<!-- rtree-begin -->...<!-- rtree-end -->`（含配对校验；若块标记损坏报 `WorkflowError`）；若剔除后仅剩空白则返回 `None`（发版整文件省略 `AGENTS.md`），否则整理多余连续空行并返回净化后的字符串（末尾保留单换行）。
     - `has_rtree_block(text: str) -> bool`：供 `policy_gate` 与发版校验检测公开树是否残留 `<!-- rtree-begin -->`。
     - `inject_rtree_block(existing: str | None, block: str) -> str`：无既有文件时直接返回带块标记的正文；有既有文件且已含块标记时原位替换该块；有既有文件但不含块标记时在末尾以空行非破坏性追加，严禁改写块外用户文本。
   - **公开树 404 死链审计：**
     - `public_broken_links(public_files: dict[str, bytes]) -> list[tuple[str, int, str]]`：遍历投影公开树中所有 `.md` 文件，解析站内相对链接（忽略 `http://`、`https://`、`mailto:`、纯 `#anchor`、围栏代码块与行内代码），解析归一化 POSIX 路径并验证目标文件或目录是否存在于 `public_files` 键集中；返回 `(source_path, line_number, target)` 列表。
   - **跨平台大小写文件名冲突检查：**
     - `case_folding_collisions(paths: Iterable[str]) -> list[tuple[str, str]]`：按 `path.casefold()` 检测同一父目录或路径树下仅大小写不同的冲突对。
   - **严格显式状态与 ADR 解析：**
     - `parse_explicit_state(value: str) -> str | None`：仅认显式符号 `[x]`/`[>]`/`[-]`/`[ ]`（允许反引号包裹），彻底废弃自然语言（“已完成”/“未完成”等）猜测，消除“未完成被误判为已完成”漏洞。
     - `parse_decision_status(value: str) -> str | None`：先判终止/演进态（`superseded`/`取代`、`rolled-back`/`回滚`、`deprecated`/`废弃`），再判 `accepted`/`采纳`/`接受` 与 `proposed`/`提议`，彻底修复 `Accepted; superseded by ADR-XXXX` 误判缺陷。
   - **`STATE.md` 自动折叠算法：**
     - `fold_state_md(text: str, *, keep_recent: int = 2) -> tuple[str, bool, list[str]]`：识别阶段进度列表中的阶段条目（`M01`、`M02` 等），仅对距最新阶段至少 `keep_recent` 期且标记为 `[x]` 的连续阶段生效；保留最新 `keep_recent` 期不变，不跨过 `[ ]`/`[>]`/`[-]` 阶段，将每连续最多 5 个可折叠 `[x]` 阶段归并为单行摘要并保留各阶段 `_stage.md` 链接；返回 `(new_text, changed, folded_stage_ids)`，幂等可重复运行。
   - 删除旧版 `_LEGACY_GIT`、`_OLD_RULE`、`_V1_AGENTS_HASH` 等仅面向 v1/v2 中文旧模板的升级死代码。

5. **`detector.py` 与 `_files.py`**
   - `detector.py` 仅保留 `project_root(path)` 与 `detect_state(root)`（`Empty` / `LocalCodeNoGit` / `GitRepo`）；彻底删除语言构建/测试/检查命令正则猜测（`detect_commands`）和旧 AI 规则文件迁移扫描（`scan_rules`）。
   - `_files.py` 补充读取打包资源路径辅助（定位 `templates/en/`、`templates/zh/`、`templates/git/hooks/`、`skills/rtree-workflow/SKILL.md`），同时兼容源码 editable 安装与 wheel 安装。

## 验收条件与命令

1. 所有修改文件符合 PEP 8，公开函数与数据结构含完整类型标注和英文 docstring，无硬编码中文报错、无 DSH 私有字段。
2. 命令行快速自检（不留 `.pytest_cache`）：
   - `python -c "import rtree_workflow.models, rtree_workflow.policy, rtree_workflow._markdown, rtree_workflow.detector"` 退出码 0；
   - 现场构造短脚本验证 `strip_rtree_block`（纯块返回 `None`、含外围文本保留原内容）、`public_broken_links`（命中 `.rtree/STATE.md` 断链）、`case_folding_collisions`（命中 `State.md` vs `STATE.md`）、`parse_explicit_state("未完成") is None`、`parse_decision_status("Accepted; superseded by ADR-0009") == "superseded"`、`fold_state_md` 幂等折叠。
3. 回报实际改动文件清单、导出函数签名汇总与自检结果，并更新本详档状态。

[M14 阶段详档](<_stage.md>) · [ADR-0013](<../../.decisions-files/0013-v3-architecture-and-oss-rebuild.md>)
