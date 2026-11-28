# 03：受管钩子与公开 CI

**状态** `[x]` 钩子与 CI 检查器已完成定向验收，阶段集成待验收。

本节点负责双钩子、共享审计入口、可信 CI 样例及临时仓库测试。依赖 [01 策略契约](<01-policy.md>)，受管钩子指纹及无损升级由 [02 引擎节点](<02-engine.md>) 接入。

## 接口与信任边界

- 合并门禁审计完整暂存树，研发分支和短期分支保留私有元数据，对其他内容应用同一个路径匹配器。公开合并同时检查根元数据和研发合入来源。参见 [pre-merge-commit](<../../../templates/git/hooks/pre-merge-commit>)。
- 推送门禁逐个审核公开更新的引用顶端和新增历史，检查新引用的完整可达历史。轻量及附注 Tag 都审核解引用后的提交树。私有备份仅按仓库本地配置和限定引用类型豁免。参见 [pre-push](<../../../templates/git/hooks/pre-push>)。
- 本地门禁从 `refs/heads/rtree-workflow` 的已提交清单取策略。CI 独立入口为 `python -I -X utf8 -m rtree_workflow.policy_gate ci --repo <git-dir> --before <oid> --after <oid>`，从 `RTREE_PUBLISH_POLICY_JSON` 取受信发布策略。参见 [共享审计器](<../../../src/rtree_workflow/policy_gate.py>)。
- GitHub Actions 样例从受信公开镜像按完整提交 SHA 固定审计器，并在裸仓库审计候选 Git 对象。组织规则集用于强制 PR 与合并队列检查。推送事件用于事后审计，Tag 规则集控制发布权限。参见 [托管配置](<../../../examples/ci/README.md>)。

## 复验

- `python -m pytest -s -p no:cacheprovider -q tests/test_hooks_v2.py tests/test_m05_gate.py` 在临时 Git 仓库通过 28 项，覆盖原钩子回归与 CI 检查器。测试期间只使用本地 Git 传输。参见 [钩子测试](<../../../tests/test_hooks_v2.py>)、[CI 检查器测试](<../../../tests/test_m05_gate.py>)。
- `git diff --check`、双钩子 `sh -n`、CI YAML 解析和 Bash 脚本语法验证已通过。

### 离线 wheel 冒烟

- Windows 本机 Python 3.14.0、pip 26.1.2 和 setuptools 83.0.0。将发行文件复制到授权的忽略目录内，再从副本运行 `python -I -B -m pip wheel --no-index --no-cache-dir --no-build-isolation --no-deps --wheel-dir <dist> .`，生成 `rtree_workflow-2.1.1-py3-none-any.whl`。通过 `python -I -B -m venv <venv>` 创建一次性环境，用其中的 `python -I -B -m pip install --no-index --no-cache-dir --no-deps <wheel>` 安装。移除 `PYTHONPATH` 后核对包与资源均从 venv 加载，双钩子、模板 Skill、JSON Schema 与 wheel 字节一致，Schema 版本常量为 `2.1.0`。
- 在临时 Git 仓使用已安装的 `rtree-workflow plan <repo> --json` 取得指纹，再运行 `rtree-workflow apply <repo> --confirmed --expected-fingerprint <fingerprint> --json`。核对实际安装的双钩子、模板 Skill、默认发布策略与本地模型文件排除规则。用 SHA-256 匹配的旧受管钩子和旧清单构造升级样本，运行 `rtree-workflow upgrade <repo> --dry-run --upgrade-root-agents --json` 确认只读，再移除 `--dry-run` 执行。新版钩子与 wheel 一致，清单钩子指纹匹配，默认策略迁移成功。
- 在临时研发分支提交策略后，`git merge --no-ff --no-edit <branch>` 允许 `docs/en/wheel-smoke.md`（退出 0），阻断 `docs/zh/wheel-smoke.md`（退出 1，`HEAD` 保持原值）。在没有本地清单的 `repo-publish` checkout 使用 `git push --dry-run <local-bare> HEAD:refs/heads/main`，合法路径退出 0，受禁路径退出 1，临时裸仓无引用。全部临时产物已清理。
- 2026-11-28 23:48:27 +0800，根目录卫生修复落盘后按上述命令离线重建同版本 wheel 并安装到新 venv。用 `git add -f` 将 `.cache/`、`.pytest_cache/`、`.github/` 中的样本文件加入临时仓库索引，再以 `python -I -B -X utf8` 调用已安装模块的 `scan_root()`。默认策略只报告 `.cache` 和 `.pytest_cache` 缺少登记。在 `workspace_hygiene.registered_root_entries` 中加入这两项后，扫描结果为 `[]`。
