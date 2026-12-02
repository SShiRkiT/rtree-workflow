# M08 · 母库干净检出受管资产

**状态：** `[x]` 最小修复与定向真实 Git 验证已完成。\
**依赖：** M08 累计复核。\
**范围：** 根 [.gitignore](<../../../.gitignore>)、受管 [.gitignore](<../../.scratch/.gitignore>) 与 [回归测试](<../../../tests/test_cumulative_assets.py>)。

## 问题与修复边界

- 本隔离树首次 `rtree_validate` 原样报错：`.rtree/.state-files/M07-abandoned-branch/05-verification.md:18 Markdown 断链：../../.scratch/.gitignore` 与 `缺少受管资产：.rtree/.scratch/.gitignore`。
- 修复前 `git check-ignore -v .rtree/.scratch/.gitignore` 输出 `.gitignore:2:.rtree/.scratch/*`，根忽略规则只放行占位文件，错误忽略了受管资产；本隔离树该资产缺失。
- 仅将根注释改为保留占位与受管忽略规则，在原占位负规则后增加单个受管资产负规则。标准模板按原始字节复制，不改模板、manifest 或生产源码，不放开普通 scratch 笔记与临时输出。

## 验收证据

- `[x]` 仓外真实 Git 红证据 **1 项**：旧规则夹具的 `git add -- .rtree/.scratch/.gitignore` 退出 1，忽略来源为 `.gitignore:2:.rtree/.scratch/*`；显式提交其余元数据后本地 clone 缺失资产，实际 `rtree_validate` 报 `缺少受管资产：.rtree/.scratch/.gitignore`。
- `[x]` 仓外真实 Git 绿证据 **1 项**：实际待交付根规则与标准模板经普通 `git add`（未用 `-f`）、提交、本地 clone，资产精确等于模板原始字节，原 manifest 字节与占位文件均保留；普通笔记与临时输出均不跟踪、不克隆，实际缺少必需资产检查不再报该文件。
- `[x]` 四项必要模板资源测试通过：隐藏资产枚举、受管模板散列、scratch 规则真实 Git 行为、打包资源清单。未运行全量测试。
- `[x]` 两次实际用例执行合计 **6 个不同用例获得通过证据**；首次定向为 1 failed / 5 passed，修正测试契约后仅补跑绿用例 1 passed / 0 failed。两次均使用 `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONDONTWRITEBYTECODE=1`、`-p no:cacheprovider -s`、`stdin=/dev/null` 与仓外 `--basetemp`。
- `[x]` `cmp --silent` 确认实际受管资产与 canonical 模板逐字节一致；`git diff --exit-code -- templates/.rtree/.scratch/.gitignore .rtree/.manifest.json` 确认标准模板和 manifest 未改；`git diff --check` 通过。
- `[x]` 收尾 `rtree_sync_check` 返回 `ok=true`，恰有四项授权变更；随后 `rtree_validate(diff=true)` 返回 `ok=true`、errors 为空、violations 为空，原缺少资产与 M07 断链错误已消除。仅保留特性分支暂缓总索引同步的提醒，[STATE.md](<../../STATE.md>) 由主代理合回后同步。

修复后 `git check-ignore -v --no-index` 实测忽略来源：

```text
.gitignore:4:!.rtree/.scratch/.gitignore .rtree/.scratch/.gitignore
.gitignore:2:.rtree/.scratch/* .rtree/.scratch/notes.md
.rtree/.scratch/.gitignore:3:.tmp/ .rtree/.scratch/.tmp/output.txt
```

实际定向命令（`test_temp` 均为仓外 `mktemp -d` 创建并验证绝对路径的独立目录）：

```bash
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONDONTWRITEBYTECODE=1 PYTHONIOENCODING=utf-8 \
'C:/Users/srtsh/AppData/Local/Python/pythoncore-3.14-64/python.exe' -m pytest \
-q -p no:cacheprovider -s --basetemp "$test_temp" \
tests/test_cumulative_assets.py \
tests/test_templates_v2.py::TemplatesV2Tests::test_documents_include_every_markdown_and_hidden_asset \
tests/test_templates_v2.py::TemplatesV2Tests::test_hidden_assets_participate_in_manifest_hashes \
tests/test_templates_v2.py::TemplatesV2Tests::test_scratch_gitignore_tracks_notes_and_ignores_outputs \
tests/test_templates_v2.py::TemplatesV2Tests::test_pyproject_packages_hidden_asset_and_hooks </dev/null

PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONDONTWRITEBYTECODE=1 PYTHONIOENCODING=utf-8 \
'C:/Users/srtsh/AppData/Local/Python/pythoncore-3.14-64/python.exe' -m pytest \
-q -p no:cacheprovider -s --basetemp "$test_temp" \
tests/test_cumulative_assets.py::CumulativeAssetsTests::test_delivered_rules_preserve_canonical_asset_in_clone </dev/null
```

## 测试环境记录

工具提供的 bundled Python 首次启动 pytest 前即退出 1，原文：`D:\AI workspace\DeepseekHarness\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe: No module named pytest`。未收集或执行用例；改用已安装 pytest 的 `C:\Users\srtsh\AppData\Local\Python\pythoncore-3.14-64\python.exe`，不安装依赖。

首次实际定向执行为 **1 failed, 5 passed in 1.94s**，退出 1。红用例与四项模板资源测试已通过；绿用例在我额外添加的原始字节散列等于 manifest 指纹的断言处失败，原文：

```text
E       AssertionError: 'b895ec49431b665c9aa26a095b77b280570fd337f6bccc7845181a457cd433d0' != '60ff3e79d8e3d025d71337ade07cc29d4dcc064b0a3713e3d6c9f60cd723db5c'
E       - b895ec49431b665c9aa26a095b77b280570fd337f6bccc7845181a457cd433d0
E       + 60ff3e79d8e3d025d71337ade07cc29d4dcc064b0a3713e3d6c9f60cd723db5c
```

`git ls-files --eol` 证实 canonical 模板是 `i/lf w/crlf`，实际模板与复制资产的原始字节 SHA256 均为 `b895ec49431b665c9aa26a095b77b280570fd337f6bccc7845181a457cd433d0`；已有 manifest 指纹仍为 `60ff3e79d8e3d025d71337ade07cc29d4dcc064b0a3713e3d6c9f60cd723db5c`，`git diff --exit-code` 确认二者均未修改。修正测试契约为 clone 保留实际标准模板字节和原 manifest 字节，未修改标准、manifest 或生产实现，仅补跑失败的绿用例，不重跑红用例和四项模板测试。

## 剩余边界

clone 后 Git 钩子仍须通过标准安装或升级流程配置；本节点只修复受管资产被忽略和干净检出缺失的问题，不声称所有 clone 无需设置即可通过全部 validate。
