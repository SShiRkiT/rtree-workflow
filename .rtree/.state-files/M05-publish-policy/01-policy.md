# 01-policy：共享发布策略与工作区卫生基础库

**状态：** `[x]` 策略接口、schema 与定向测试完成，待主线集成验收。
**关联：** [M05](<_stage.md>) 与 [ADR-0007](<../../.decisions-files/0007-publication-policy-and-hygiene.md>)。

## 范围与契约

- `src/rtree_workflow/policy.py` 提供 `default_sections()`、`validate_manifest()`、`audit_paths()` 和 `scan_root()`。清单要求 `template_version == "2.1.0"`，包含 `publish_policy` 与 `workspace_hygiene` 两节。缺失或旧版本统一抛出 `WorkflowError` 并提示 `rtree_upgrade`。
- 发布策略使用仓库相对 POSIX glob。`**` 可跨目录，`*` 只匹配单层。deny 优先，提供 `allow_paths` 时未命中即违规。默认 deny 为 `docs/zh/**`，`docs/adr/**`、`docs/releases/**` 和 `lib/**` 可正常通过路径审计。
- 工作区策略的硬禁根条目包含 `.scratch`、`.state-files`、`.decisions-files`、`.misc`、`.tmp`、`.dsh-isolated` 和 `.agents`。`registered_root_entries` 用于显式登记根条目，硬禁项始终拦截。`.git` 与 `.rtree` 为显式元数据例外。物理扫描只枚举根条目，未登记的已知运行态目录即使已暂存或跟踪也会报错。其他隐藏根目录可按 Git 索引识别产品目录，例如已跟踪的 `.github/`。
- `templates/policy/manifest-policy.schema.json` 提供 stdlib 之外无需依赖的机器可读 schema，`pyproject.toml` 将其加入 wheel data-files。

## 验收证据

- `PYTHONDONTWRITEBYTECODE=1 python -m pytest -s -p no:cacheprovider -q tests/test_m05_policy.py` 得 16 passed，1 skipped（宿主无法创建目录符号链接）。新增临时 Git 仓回归以 `git add -f` 暂存 `.cache/`、`.pytest_cache/` 和 `.github/` 内的实际文件。修复前两个缓存目录同时漏报，修复后两项均有登记违规。显式登记后通过，登记 `.scratch` 则被清单校验拒绝。
- `python -c "import json; json.load(open('templates/policy/manifest-policy.schema.json', encoding='utf-8'))"`：schema JSON 可解析。本机没有可用 `jsonschema` 校验器，测试以标准库读取 schema，交叉断言默认清单、版本常量、必填节、点号硬禁项和 `.`/`..` 非法根项，并用 runtime 对 `docs/zh/a.md` 得到 `docs/zh/**` 违规。
- `git diff --check` 与工作区同步校验由主代理在 M05 集成节点执行。母库原有 9 项旧改动保持未触碰，当前叶子只新增策略模块、策略测试、schema、wheel 资源声明和本详档。
