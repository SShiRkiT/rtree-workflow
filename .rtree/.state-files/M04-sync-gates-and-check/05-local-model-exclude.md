# M04 / 05：在仓库本地排除 DSH 模型文件

**状态：** `[x]` 范围修正及技术复验完成。\
**任务标识：** `05-local-model-exclude`。\
**决策依据：** [ADR-0005](<../../.decisions-files/0005-v2-branch-and-publish-model.md>)。

## 背景与范围

DSH 生成的根目录 `dsh-orchestrator-model.md` 属于当前仓库的本地配置。工作流原本只管理文档、钩子和模板，普通暂存可能把该文件带入研发提交，并进一步进入纯净发布树。

- 初始化、接管和升级经 Git 定位仓库本地 `info/exclude`，保留已有规则与字节，仅按需添加 `/dsh-orchestrator-model.md`。关联工作树使用共同 Git 目录。
- 诊断随应用和升级结果返回，升级预览只读。校验允许本地规则缺失。
- Git 忽略规则只作用于未跟踪的根目录文件。已有索引和提交仍按原有 Git 规则处理。接管和纯净发布的元数据名单沿用根 `AGENTS.md` 和 `.rtree/`。发布前按实际来源提交核对文件树。

## 验收

临时仓库回归覆盖旧提交仍跟踪模型文件、旧提交跟踪但后来删除，以及普通暂存时根目录文件被忽略、子目录同名文件仍可跟踪。接管保留旧提交与真实索引，发布预览保留原有来源树语义。

| 检查 | 实测结果 |
| --- | --- |
| `python -m pytest -s -p no:cacheprovider -q` | `99 passed, 590 warnings`。警告来自 `pytest_asyncio` 的弃用提示。 |
| `git diff --check` | 通过。 |
| `python -m rtree_workflow validate . --json` | `ok: true`，零错误、零警告。 |
| `rtree_sync_check` | `ok: true`，9 项工作区变更，零同步提醒。 |

已同步 M04 阶段与[总索引](<../../STATE.md>)。
