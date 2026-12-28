# M14 01 · 核心契约、策略模型与 Markdown 确定性算法

**状态：** `[x]` 已交付（自测通过）\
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

## 交付证据与对外冻结接口清单

**交付状态：** `[x]` 已交付；以下公开签名与返回语义已冻结，Wave 2/3 可直接引用。

### 实改文件与自测证据

- 修改：`src/rtree_workflow/{models,policy,history_policy,_markdown,_files,detector}.py`、`templates/policy/manifest-policy.schema.json`、本详档。
- 冒烟自测：`python -B .rtree/.scratch/.tmp/smoke_leaf01.py` → 输出 `ALL SMOKE ASSERTIONS PASSED`（退出码 0，临时脚本测完删除）。
- 实测覆盖：方案默认策略（deny 空、5 个混淆根目录、exempt 豁免、大小写归一化）、scan_root 忽略 node_modules/.venv/dist/build/target/.vscode/.idea/.claude/.cursor/.pytest_cache 等正常目录、detect_confusing_root_entries、v3 清单校验与 schema 正则、legacy v2 识别、AGENTS 块注入/幂等替换/剥离/损坏配对报错、公开树 404 断链（含跳过围栏与行内代码及双参数调用）、大小写冲突对、显式状态与 ADR 状态顺序、`STATE.md` 标题式与列表式折叠及重复运行幂等、`_files` 双语资源定位与渲染、`detector` 三态分类。
- 临时导入说明：当前本波次自测通过以临时包桩绕过未迁移的 `__init__.py`；直接执行 `python -B -c "import rtree_workflow.models"` 会因写域外旧模块报 `ImportError`（实测 `src/rtree_workflow/git_ops.py:21` 仍从 `models` 导入已删除的 `GIT_MODEL_V2`，`engine.py` 仍导入旧 `detect` 与 v1/v2 常量）。Wave 2/3 各自替换旧导入后，标准包导入即可恢复。

### 冻结公开接口（models / policy / history_policy）

- `models.py`：常量 `TEMPLATE_VERSION="3.0.0"`、`GIT_MODEL_V3="v3"`、`DEFAULT_PUBLISH_BRANCH="main"`、`WORKFLOW_BRANCH="rtree-workflow"`、`WORKFLOW_REF="refs/heads/rtree-workflow"`、`PRIVATE_BACKUP_REMOTE_CONFIG="rtree.privateBackupRemote"`、`PYTHON_CONFIG_KEY="rtree.python"`、`RTREE_SOURCE_TRAILER="Rtree-Source"`、`ARCHIVE_TAG_PREFIX="archive/"`、`RTREE_BLOCK_BEGIN/END`、`LINE_LIMITS`（STATE=120）、`MANIFEST_PATH`、`HOOK_NAMES`、`REQUIRED_FILES`。
- `Manifest` 字段：`template_version, git_model, branch, publish_branch, lang, hooks_enabled, hooks_sha256, publish_policy, workspace_hygiene`（全部带默认值；`to_dict() -> ManifestData`、`from_dict(data: ManifestData) -> Manifest`，深拷贝可变字段）；`PublishPolicyData`（`deny_paths` 必填，`allow_paths/history_baseline` 可选）；`WorkspaceHygieneData`（`forbidden_root_entries/exempt_root_entries`）；`ProjectState="Empty"|"LocalCodeNoGit"|"GitRepo"`；`WorkflowError`。旧 v1/v2 常量、`CommandMap`、`RuleFile`、`Migration`、`ProjectFacts`、`Mode`、`SKILL_DIR`、`WORKFLOW_SKILL` 已移除。
- `policy.POLICY_TEMPLATE_VERSION = "3.0.0"`。
- `policy.default_sections() -> dict[str, dict[str, object]]` 返回独立默认节：`publish_policy={"deny_paths": []}`、`workspace_hygiene={"forbidden_root_entries":[".scratch",".state-files",".decisions-files",".misc",".tmp"],"exempt_root_entries":[]}`。
- `policy.validate_manifest(manifest: dict) -> None`：仅接受 v3 `template_version`；失败信息英文；v2 清单提示运行 `rtree setup`；要求 5 个核心混淆根目录全部存在（允许额外加严），拒绝未知字段与非法 glob/根条目。
- `policy.is_legacy_v2_manifest(data: object) -> bool`：识别 `template_version 2.x`、`git_model=="v2"` 或存在 `registered_root_entries` 的旧清单。
- `policy.audit_paths(manifest: dict, paths: Iterable[str], *, historical_exemption: bool = False) -> list[dict]`：违规项键固定为 `path/rule/reason`；空默认 `deny_paths`；`allow_paths` 可选；根条目检查大小写归一化且尊重 `exempt_root_entries`；历史豁免仅跳过发布 deny/allow 规则。
- `policy.scan_root(root: Path, manifest: dict) -> list[dict]`：仅枚举根目录（不跟随链接、不调用 Git），命中 `forbidden_root_entries` 且不在 `exempt_root_entries` 才返回违规；违规键 `path/rule/reason`，同大小写折叠键去重且优先报告清单规范大小写条目。
- `policy.detect_confusing_root_entries(root: Path) -> list[str]`：返回根目录实际存在的 5 类混淆条目名（大小写折叠去重、优先规范大小写，供 setup 询问 migrate/exempt）。
- `history_policy.checked_history_baseline(manifest: dict, tip: str | None, *, object_type: Callable[[str], str | None], is_ancestor: Callable[[str, str], bool]) -> str | None`：签名不变，报错全英文。

### 冻结公开接口（_markdown）

- `strip_rtree_block(text: str) -> str | None`：剥离全部配对块；损坏/嵌套/未配对抛 `WorkflowError`；剥离后仅空白返回 `None`；无块但含正文时原样返回；含块时整理多余空行并以单换行结尾。
- `has_rtree_block(text: str) -> bool`：检测任意 `rtree-begin/end` 标记残留（含损坏标记文本），供 `policy_gate` 与发版校验。
- `inject_rtree_block(existing: str | None, block: str) -> str`：`block` 可传纯正文（自动包标记）或已带完整标记的模板块；无既有内容直接返回块；已有块原位替换；无块时在末尾空行追加且不改写块外文本；既有块损坏/多块报 `WorkflowError`。
- `public_broken_links(public_files: dict[str, bytes], all_public_paths: Iterable[str] | None = None) -> list[tuple[str, int, str]]`：**兼容叶子 03 的双参数调用** `public_broken_links(public_md_files, all_public_paths)`；单参数时以 `public_files` 键集为目标全集；忽略外链、纯锚点、围栏代码、行内代码与注释；目标支持文件与目录前缀存在性；返回 `(source_path, 1-based line, target)`。
- `case_folding_collisions(paths: Iterable[str]) -> list[tuple[str, str]]`：按 `casefold()` 检测同父目录及目录树下大小写冲突；对按输入首次遇见顺序输出。
- `parse_explicit_state(value: str) -> str | None`：仅解析行首显式标记（允许列表符号与反引号），返回 `"completed"/"active"/"cancelled"/"pending"`；自然语言一律 `None`。
- `parse_decision_status(value: str) -> str | None`：先判终止态 `"superseded"/"rolled-back"/"deprecated"`，再判 `"accepted"`、`"proposed"`；`"Accepted; superseded by ADR-0009" -> "superseded"`。
- `fold_state_md(text: str, *, keep_recent: int = 2) -> tuple[str, bool, list[str]]`：识别三级标题阶段块（标题内显式 `[x]` 标记 + `M01` 编号）与顶层 `- [x]` 阶段列表行；仅折叠距最新至少 `keep_recent` 期的连续 `[x]` 阶段，不跨未完成/已取消阶段，每连续最多 5 个归并为一行 `- [x] **M01–M05** (folded): [M01](.../_stage.md) ...`；返回 `(new_text, changed, folded_stage_ids)`；已含 `(folded)` 或旧式 `**Mxx–Myy**` 折叠摘要行会跳过，重复运行幂等。
- 保留供校验复用的 `broken_links(root: Path, file: Path, text: str) -> list[tuple[int, str]]`、`placeholders(text: str) -> list[tuple[int, str]]` 及私有 `_HEADING/_unfenced/_without_comments`。

### 冻结公开接口（_files / detector / schema）

- `_files.template_root() -> Path`、`language_template_root(lang: str) -> Path`、`hook_templates() -> dict[str, bytes]`、`skill_path() -> Path`、`canonical_skill_path() -> Path`（均兼容源码 editable 与 wheel 的 `share/rtree-workflow/...`）。
- `_files.documents(lang: str = "en") -> dict[str, Path]`：键为项目相对目标路径（`AGENTS.md`、`README.md`、`.rtree/**`、`.rtree/.scratch/.gitignore`）；`language_template_root` 校验 `en|zh`。
- `_files.render(template: Path, project_name: str) -> bytes`：**签名已从 v2 的 commands 参数精简为项目名**，模板输出 UTF-8 + LF，仅替换双花括号包裹的项目名占位符。
- 保留 `_files` 原有 `sha256/is_redirect/local_path/write_bytes/files_under`（报错已改英文）。
- `detector.project_root(path: str | Path) -> Path`、`detector.detect_state(root: Path) -> ProjectState`；`detect_commands`、`scan_rules`、`detect`、`ProjectFacts` 已删除。
- `templates/policy/manifest-policy.schema.json`：`$id` 升为 3.0.0，`template_version.const="3.0.0"`，`workspace_hygiene` 必填 `forbidden_root_entries + exempt_root_entries`（删除 `registered_root_entries`）。

### 给下游 Wave 2/3 的衔接提醒

- Wave 2 的 `git_ops.py`、`policy_gate.py`、`branch_archive.py` 与 Wave 3 `engine.py` 需移除对已删常量/函数的旧导入；发布时调用 `_markdown.strip_rtree_block`，断链审计调用 `_markdown.public_broken_links(public_md_files, all_public_paths)`，配置读取调用 `_files.documents(lang)` 与 `render(template, project_name)`。
- 若需区分 v2 清单，先调用 `policy.is_legacy_v2_manifest(raw)` 读取迁移，不要向 `validate_manifest` 传入 v2 结构；渲染的 `AGENTS.md` 模板已自带完整块标记，可直接传给 `inject_rtree_block`。
- `scan_root` 违规结构与旧版一致（`path/rule/reason`，reason 已改英文）；`STATE.md` 折叠 summary 内含 `(folded)` 标记，重复调用 `fold_state_md` 不会重复折叠。

[M14 阶段详档](<_stage.md>) · [ADR-0013](<../../.decisions-files/0013-v3-architecture-and-oss-rebuild.md>)
