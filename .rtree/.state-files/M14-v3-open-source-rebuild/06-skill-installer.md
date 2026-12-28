# M14 06 · 多宿主 Skill 安装器 `skill_installer.py`

**状态：** `[ ]` 待办\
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

[M14 阶段详档](<_stage.md>) · [ADR-0013](<../../.decisions-files/0013-v3-architecture-and-oss-rebuild.md>)
