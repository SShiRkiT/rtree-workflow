# M14 06 · 多宿主 Skill 安装器 `skill_installer.py`

**状态：** `[x]` 已交付（自测通过）\
**波次 / 依赖：** Wave 2（依赖 [叶子 02](<02-templates-skills-packaging.md>)；与 [叶子 03](<03-git-ops-publish-push.md>)、[叶子 04](<04-policy-gate-hooks.md>)、[叶子 05](<05-branch-close.md>) 并行）\
**决策依据：** [ADR-0013](<../../.decisions-files/0013-v3-architecture-and-oss-rebuild.md>)\
**回退基线：** `b22d1e71a2ef9d2bfcba963643fee10388b1d956`

## 唯一写入范围（Write Scope）

- 新增：`src/rtree_workflow/skill_installer.py`
- 本详档 `.rtree/.state-files/M14-v3-open-source-rebuild/06-skill-installer.md`

## 交付规格与接口契约

1. **宿主目录注册表（支持全局与项目两级）**
   - 内置目标宿主映射（`SUPPORTED_TARGETS = ("claude", "cursor", "codex", "gemini")`）：
     - `claude`：全局 `~/.claude/skills/rtree-workflow/SKILL.md`；项目级 `<project>/.claude/skills/rtree-workflow/SKILL.md`
     - `cursor`：全局 `~/.cursor/skills/rtree-workflow/SKILL.md`；项目级 `<project>/.cursor/skills/rtree-workflow/SKILL.md`
     - `codex`（含 agentskills.io 通用标准）：全局 `~/.agents/skills/rtree-workflow/SKILL.md`；项目级 `<project>/.agents/skills/rtree-workflow/SKILL.md`
     - `gemini`：全局 `~/.gemini/skills/rtree-workflow/SKILL.md`；项目级 `<project>/.gemini/skills/rtree-workflow/SKILL.md`
   - 自定义目录参数 `custom_dir`（对应 CLI `--dir <path>`）：安装至 `<custom_dir>/rtree-workflow/SKILL.md`，覆盖 DSH 或任意其他 Agent 宿主，核心代码零硬编码 DSH 路径。

2. **核心接口签名**
   ```python
   def canonical_skill_path() -> Path: ...

   def install_skills(
       *,
       targets: Sequence[str] = (),
       project_root: str | Path | None = None,
       custom_dir: str | Path | None = None,
       dry_run: bool = False,
   ) -> dict[str, object]: ...
   ```
   - `canonical_skill_path()` 同时兼容仓库源码 editable 安装（`<repo>/skills/rtree-workflow/SKILL.md`）与 wheel 安装后的 `share/rtree-workflow/skills/rtree-workflow/SKILL.md`；若缺失抛出清晰 `WorkflowError`。
   - `targets` 支持传入单个或多个宿主名（或 `"all"` 安装全部 4 个内置目标）；若同时指定 `custom_dir` 则一并写入；若 `targets` 为空且 `custom_dir` 为空，默认等价 `("all",)`。
   - **安全与幂等写入：**
     - 校验目标路径不穿过恶意符号链接重定向；
     - 对比源文件与目标文件 SHA-256，返回每项的状态：`created` / `updated` / `unchanged`（`dry_run=True` 时仅计算并返回 `would_create` / `would_update` / `unchanged`）；
     - 写入时确保父目录自动创建、使用 UTF-8 LF 原子落盘，绝不删除同级其他 Skill。

3. **返回结构**
   - `{"ok": True, "dry_run": bool, "source": str, "source_sha256": str, "installed": [{"target": str, "path": str, "status": str}]}`。

## 验收条件与命令

1. 模块仅依赖 Python 标准库，严格遵循 PEP 8 与完整类型标注，英文报错与 docstring。
2. 使用临时目录模拟 `HOME`、`--project` 与 `--dir` 验证：
   - `dry_run=True` 不落盘且正确预测 `would_create`；
   - 首次执行返回 `created`，二次幂等执行返回 `unchanged`，修改目标文件后再次执行返回 `updated` 且 SHA-256 与 `skills/rtree-workflow/SKILL.md` 完全一致；
   - 非法 target 名返回清晰英文 `ok: False` 错误。
3. 回报改动摘要与自检结果，更新本详档状态。

## 交付证据

- **新增模块：** `src/rtree_workflow/skill_installer.py`（仅依赖标准库与包内轻量 `models.WorkflowError`、`_files.is_redirect/write_bytes/canonical_skill_path`；模块导入零副作用，不触发旧 `__init__.py`/`engine.py`）。
- **公开接口：** `SUPPORTED_TARGETS = ("claude", "cursor", "codex", "gemini")`、`canonical_skill_path() -> Path`、`install_skills(*, targets=(), project_root=None, custom_dir=None, dry_run=False) -> dict[str, object]`；完整类型标注、英文 docstring 与报错，284 行均 ≤ 79 列、无 CR。
- **宿主目录：** `claude → .claude/skills/rtree-workflow/SKILL.md`、`cursor → .cursor/skills/rtree-workflow/SKILL.md`、`codex → .agents/skills/rtree-workflow/SKILL.md`、`gemini → .gemini/skills/rtree-workflow/SKILL.md`；`project_root` 非空写入项目级目录否则写入 `Path.home()`；`custom_dir` 额外写入 `<custom_dir>/rtree-workflow/SKILL.md`（`target="custom"`）。
- **解析与写入：** `canonical_skill_path()` 复用 `_files` 并带 `share/rtree-workflow/skills/rtree-workflow/SKILL.md` / 源码树回退；写入前统一校验全部目标，比较目标与规范化源内容 SHA-256（`created`/`updated`/`unchanged`，`dry_run` 为 `would_create`/`would_update`/`unchanged`），经 `_files.write_bytes` 以 UTF-8 LF 原子落盘。
- **自检结果（临时脚本放 `.rtree/.scratch/.tmp/` 验证并已清理）：**
  - 命名空间包桩导入 `skill_installer` 未加载旧 `__init__.py`/`engine.py`；源码布局 `canonical_skill_path()` 命中 `skills/rtree-workflow/SKILL.md`；隔离临时子进程模拟 wheel 布局命中 `share/rtree-workflow/skills/rtree-workflow/SKILL.md`（并验证 `_files` 抛错时 `skill_installer` 回退生效）。
  - mock `Path.home()` 与 `HOME`/`USERPROFILE` 环境变量：`dry_run=True` 返回 4 项 `would_create` 且零目录/文件创建；首次执行 `created`（4 个宿主路径均落盘）；二次执行 `unchanged`；篡改目标为 CRLF 内容后 `dry_run` 返回 `would_update` 且不落盘，正式执行 `updated` 并恢复 LF 字节；已安装文件与 `skills/rtree-workflow/SKILL.md` 的 SHA-256 及字节内容完全一致、无 `\r`；同级 `other-skill/SKILL.md` 保留完好。
  - `--project`（自动创建项目父目录）、`--dir` 单独与组合、`targets="all"`、单字符串/逗号分隔/大小写归一化均通过；非法 target（含与合法 target 混合、与 `custom_dir` 同时传入）在写盘前返回 `{"ok": False, "error": "..."}` 零写入；非字符串 target 返回清晰英文报错。
  - 安全预检：目标根为文件、`SKILL.md` 为目录、父级非目录均在零写入前拒绝；Windows 目录联接（junction）模拟 `rtree-workflow` 目录重定向、`.claude` 中间目录重定向与文件目标均被拒绝且受害者位置零写入（本机无文件符号链接创建权限，`SKILL.md` 自身符号链接场景由同一 `is_redirect` 检查覆盖，另以目录占用用例验证）。
  - 模拟单个目标写入抛 `PermissionError`：返回 `ok: False`、`error` 与已成功项 `installed`，其余目标仍正常写入。
  - `python -m py_compile src/rtree_workflow/skill_installer.py` 通过；行宽/尾随空格/制表符/CR 检查通过。
- **写域遵守：** 未修改 `_files.py`、`models.py`、`__init__.py`、`engine.py`、`pyproject.toml` 及任何其他源码文件。

[M14 阶段详档](<_stage.md>) · [ADR-0013](<../../.decisions-files/0013-v3-architecture-and-oss-rebuild.md>)
