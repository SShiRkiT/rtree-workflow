# M08-05：固定生产提交最终工程验收

- **状态：** `[>]` 终验执行与证据交付已完成；固定生产提交最终验收**未通过**，阻塞为母库模板指纹混用 LF/CRLF。完整回归 `378 passed, 1 skipped`，仓外真实安装与 CLI/MCP/Git 冒烟通过。由于真实门禁未通过，本文保留进行中状态，不将 M08 记为通过。
- **累计范围：** 基线 `a42ab4ddd7d5f2cf08a3d6f4996e82b2e8c48172` → 原功能终点 `abd1b5625be21c790d3f513dfcf7dce4e736777b` → 固定生产提交 `ce633f287b9b8edc50332304752c6e576a1ed86f`。两个祖先检查均 exit `0`；验收期间 HEAD 保持固定，不追随根元数据提交。
- **身份与边界：** 独立分支 `dsh-wt/wt-d3b96dbc`；唯一可见写入为本文。未修改源码、旧测试、版本、清单或模板，未 commit/merge、发布、push、创建真实目标 Tag、配置全局环境或调用外部 API。根 STATE、范围与阶段总索引由独立登记节点负责。
- **已读流程与输入：** [根入口](<../../../AGENTS.md>)、rtree-workflow / rtree-init Skill、[STATE](<../../STATE.md>)、[OVERVIEW](<../../OVERVIEW.md>)、[范围](<00-scope.md>) 及 M08 各叶证据；执行既定验收。

## 验收任务树

| 叶子 | 依赖与写入范围 | 可验证完成条件 | 状态 |
| --- | --- | --- | --- |
| 05.1 固定环境 | 固定 HEAD；只读源码 | OID、祖先、解释器与离线构建器确认 | `[x]` |
| 05.2 唯一完整回归 | 05.1；日志/JUnit/basetemp 只在仓外 Temp | 原 managed job 已收集 exit `0`；`378 passed, 1 skipped`，91 个 cumulative 用例及三个旧延迟导入用例均实际通过 | `[x]` |
| 05.3 离线真实安装 | 05.1；构建/venv/临时 Git 项目只在仓外 Temp | 固定 HEAD 归档构建，新 venv 离线安装；隔离来源、CLI/MCP/升级/真实 Git/重试验收 | `[x]` |
| 05.4 源码门禁与交付 | 05.2、05.3；只读源码与唯一本文 | diff-check、sync-check、validate --diff，Skill/示例一致性，失败/限制如实登记 | `[>]` |

## 环境、命令与原始证据

实际运行 Python `3.14.0`、pytest `8.4.2`、pip `26.1.2`、setuptools `83.0.0`、wheel `0.46.3`。没有尝试 bundled 无 pytest 的解释器，没有下载或全局安装。PATH 无 `py` launcher；已查常用安装位置未发现 Python 3.10。因此只有 Python 3.14 运行时证据。对全部 39 个受跟踪 Python 文件用 `ast.parse(..., feature_version=(3, 10))` 检查语法通过，不能替代 3.10 运行时验收。

所有自建运行产物集中在以下专属仓外 Temp；下列路径均相对此 Temp：

```text
C:/Users/srtsh/AppData/Local/Temp/rtree-m08-agent27-tikr90ak
pytest.log / pytest.xml / pytest-summary.json / pytest/
final_collect.py / final-collect.log / source-bytecode/
source.zip / source/ / wheelhouse/ / venv/
build.log / install.log
installed_smoke.py / resume_smoke.py / smoke-report.json / smoke-logs/
installed-smoke.log / installed-smoke-resume.log
source-sync-initial.json / source-validate-initial.json
source-sync-installed.json / source-validate-installed.json
readonly_diagnostics.py / readonly-diagnostics.json / readonly-diagnostics.log
final_gates.py / final-gates.json / final-gates.log
source-sync-check-final.json / source-validate-final.json
installed-sync-check-final.json / installed-validate-final.json
```

唯一完整回归命令如下，stdin 为 `/dev/null`，无外层 `capture=sys`。managed job `bash-dcd3b943b8414e68` 已由 `job_output` 收集，exit `0`；未开定向或第二轮完整测试：

```bash
PYTHONUTF8=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONDONTWRITEBYTECODE=1 \
  'C:/Users/srtsh/AppData/Local/Python/pythoncore-3.14-64/python.exe' \
  -m pytest -q -s -rs -p no:cacheprovider \
  --basetemp 'C:/Users/srtsh/AppData/Local/Temp/rtree-m08-agent27-tikr90ak/pytest' \
  --junitxml 'C:/Users/srtsh/AppData/Local/Temp/rtree-m08-agent27-tikr90ak/pytest.xml' \
  </dev/null >'C:/Users/srtsh/AppData/Local/Temp/rtree-m08-agent27-tikr90ak/pytest.log' 2>&1
```

## 唯一完整回归结果

`378 passed, 1 skipped in 803.03s (0:13:23)`，共 379 项，失败 `0`、错误 `0`，managed job exit `0`。日志及 JUnit 逐例交叉核对；JUnit SHA256 `1c05bc7b77e76cb789e5efd61edf00d5b628f1a2fda24490e35b84f9a8921242`。

| 累计复核文件 | 本轮实际通过 | skipped |
| --- | ---: | ---: |
| [test_cumulative_archive](<../../../tests/test_cumulative_archive.py>) | 24 | 0 |
| [test_cumulative_assets](<../../../tests/test_cumulative_assets.py>) | 2 | 0 |
| [test_cumulative_ci](<../../../tests/test_cumulative_ci.py>) | 5 | 0 |
| [test_cumulative_publish](<../../../tests/test_cumulative_publish.py>) | 12 | 0 |
| [test_cumulative_sync](<../../../tests/test_cumulative_sync.py>) | 48 | 0 |
| **合计** | **91** | **0** |

旧 M07 三个延迟导入用例逐项在 JUnit 确认通过，没有因模块缺失 skip：

- [test_engine_forwards_options_and_core_errors](<../../../tests/test_branch_archive_interfaces.py#L213>)。
- [test_preview_token_gate_and_confirmed_execution](<../../../tests/test_branch_archive_interfaces.py#L477>)。
- [test_apply_mcp_and_upgrade_cli_report_local_exclude](<../../../tests/test_cli_mcp_v2.py#L256>)。

唯一平台 skip 是 [test_scan_root_does_not_follow_symlinked_directory](<../../../tests/test_m05_policy.py#L234>)，完整理由为 `当前平台无法创建目录符号链接`；日志精确记录 `SKIPPED [1] tests\test_m05_policy.py:234: 当前平台无法创建目录符号链接`。因此不声称该目录 symlink 场景已实际通过，也不声称全平台通过。

## 离线构建、真实安装与来源

固定 HEAD 经 `git archive --format=zip ce633f287b9b8edc50332304752c6e576a1ed86f` 导出 153 个条目，再在专属 Temp 解包构建；没有复制工作树、`.dsh` 工作树或根临时资产。下面的路径缩写仅代表上文的 Temp，实际命令传入完整绝对路径：

```text
python -m pip wheel --no-build-isolation --no-deps --no-cache-dir --no-index <Temp>/source --wheel-dir <Temp>/wheelhouse
python -m venv <Temp>/venv
<Temp>/venv/Scripts/python.exe -m pip install --no-index --no-deps --no-cache-dir <Temp>/wheelhouse/rtree_workflow-2.2.0-py3-none-any.whl
```

构建安装 managed job `bash-f45a6f662e6b4724` 已由 `job_output` 收集，exit `0`。新 venv 的 `include-system-site-packages = false`。wheel 版本 `2.2.0`、90,911 bytes；SHA256：

```text
a19956db4d726995aa8e5edaea519372fde5a0a3f90a4729a73d6a720a572c95
```

仓外 cwd 清除 `PYTHONPATH` / `PYTHONHOME`，用新 venv Python `-I`（续跑显式 `-X utf8`）执行。实际导入 `rtree_workflow`、`branch_archive`、`history_policy`、`cli`、`mcp_server` 的来源全部断言位于新 venv 的 `Lib/site-packages/rtree_workflow`；资源根实际为新 venv 的 `share/rtree-workflow/templates`，没有借源码 `PYTHONPATH`。已将隐藏 scratch、Skill、STATE、功能详档模板与安装数据、wheel ZIP 原始字节逐一比较。两个 console entry point 分别为 `rtree-workflow = rtree_workflow.cli:main`、`rtree-mcp = rtree_workflow.mcp_server:main`。

产品实际 [HOOK_NAMES](<../../../src/rtree_workflow/models.py#L21>) 只有 `pre-merge-commit`、`pre-push` 两个 v2 钩子，wheel 中二者均存在且安装数据与 ZIP 字节一致；不存在可验收的第三个钩子。任务文字“三 v2 hooks”与当前产品契约不同，不能据此声称三钩子通过。

## 安装包 CLI、升级与真实 Git 操作

- 模块入口与 console 入口 `--help` 均 exit `0`；对新建仓外项目先真实 `plan`、检查预览不写文件，再带 `confirmed` 与 `expected_fingerprint` 执行 `apply`，产生真实 v2 Git 仓库，当前分支为 `rtree-workflow`。随后 `validate --diff`、`sync-check` 均 exit `0`。
- 在无 `history_baseline` 的 manifest 上，连续两次标准 upgrade 都先只读 dry-run、再真实操作，`proposed=[]` / `changed=[]`；两次均未人为添加 `history_baseline: None`。策略与 hygiene 完整保留。
- 在同一 Temp 项目提交已有策略 `internal/**` 与有效完整基线 OID `265504ff13e1502c3fbf3b0cc93ee3f5ec87cb2f` 后，连续两次 dry-run / 真实 upgrade 保留 `publish_policy`、`workspace_hygiene` 和该基线。第一次只把 manifest 序列化为标准格式；第二次 `proposed=[]` / `changed=[]`。`validate --diff`、`sync-check` 均通过。
- PATH 前置新 venv 的 Scripts，断言找到的 `python` 就是该 venv 的解释器；通过 `git hook run pre-merge-commit` 和 `git hook run pre-push -- local-validation unused` 实际执行两个安装钩子，均 exit `0`；未发布、未推送或访问外部目标。
- 创建真正未合入的 `feat/installed-wheel-discard`，提交完整替代依据为研发线已提交 OID `f17332f421f65082084d506bd1338265b778da3b`。CLI 与 MCP 使用完全一致的 path/branch/reason/superseded_by 预览，两个预览回执完全相同；全文件哈希、refs、index 均保持不变。另核对省略可选值与显式 `confirmed=false` 的 CLI/MCP 默认转发完全相同。
- 带 `confirmed=true` / 预览 token 的 MCP 正式事务通过；以下六字段与预览逐一相等。`archive_oid` 为真正附注 Tag，对象类型 `tag`，解引用精确为原 tip；分支引用删除、index 不变，inspect 显示 `status=abandoned`，validate / sync-check 通过。

```text
archive_ref = refs/tags/archive/abandoned/feat/installed-wheel-discard/7840cdd9a3e59971f9b9b05713daf02ee6e89ece
tip_oid = 7840cdd9a3e59971f9b9b05713daf02ee6e89ece
base_oid = f17332f421f65082084d506bd1338265b778da3b
workflow_oid = f17332f421f65082084d506bd1338265b778da3b
reason = M08 安装包验收：方案已由固定提交替代
superseded_by = f17332f421f65082084d506bd1338265b778da3b
archive_oid = 27d7741a0d271e4972099e43dd0c8656e4abf283
confirm_token = d863a1f96621027a7942947954d080a3bae2a861d13bfcf373668d40acb8b122
```

完成后重复执行返回 `already_completed=true`、`executed=false`，归档 OID 不变。随后只在同一 Temp 仓库从原 tip 重建同名分支，再用旧 token 重试；收到精确拒绝 `归档引用已存在，拒绝覆盖：refs/tags/archive/abandoned/feat/installed-wheel-discard/7840cdd9a3e59971f9b9b05713daf02ee6e89ece`，refs 完全不变且重建分支仍存在。最后 validate / sync-check 再次通过。

安装 driver 首次 job `bash-d118225bfbb8478b` exit `1`，原因是 driver 将真实 inspect 回执键 `archive_ref` 错写成 `ref`；产品回执正确。driver 打印还因 Python `-I` 忽略 `PYTHONUTF8` 而触发 `UnicodeEncodeError: 'charmap' codec can't encode characters in position 8313-8328: character maps to <undefined>`。只纠正仓外 driver，并用 `-I -X utf8` 从未执行的归档后检查续跑；未重跑构建、pytest、升级、预算、预览或归档事务。续跑 job `bash-4913520b9f26423c` exit `0`，两个 job 均已 `job_output` 收集，最终报告 `ok=true`。

## 真实 MCP stdio 与两种预算

NDJSON 使用安装模块入口，Content-Length 使用安装 console `rtree-mcp`，两者均实际初始化并协商 `2024-11-05`，处理 `notifications/initialized` 无响应，实际 `tools/list` 和 `tools/call` 成功、stderr 为空。未知协议协商回落到 `2025-11-25`。每个传输均看到完整 10 工具；调用覆盖 inspect、validate、sync-check，其他调用覆盖 upgrade、abandon。公开三层 abandon 签名的六参及默认值一致：`root/path`、`branch`、`reason`、`confirmed=False`、`superseded_by=None`、`confirm_token=None`；schema 必填 path/branch/reason，无额外参数。

预算统计对象为整个 initialize result 和每份完整工具 descriptor，不删 description/schema/可选字段。对紧凑 `json.dumps(..., ensure_ascii=False, separators=(",", ":"))` 同时计数：

```text
正则：[A-Za-z0-9_]+|[\u4e00-\u9fff]|[^\sA-Za-z0-9_\u4e00-\u9fff]
UTF-8 估算：len(compact_json.encode("utf-8")) // 3
门槛：二者均严格 < 150
```

下表是两种传输各自实测、结果相同：

| 完整对象 | 正则估算 | UTF-8 bytes//3 |
| --- | ---: | ---: |
| initialize result | 82 | 67 |
| rtree_inspect | 78 | 66 |
| rtree_plan | 104 | 83 |
| rtree_apply | 144 | 115 |
| rtree_validate | 94 | 76 |
| rtree_upgrade | 107 | 90 |
| rtree_snapshot | 91 | 74 |
| rtree_publish | 147 | 116 |
| rtree_archive_branch | 139 | 115 |
| rtree_abandon_branch | 149 | 118 |
| rtree_sync_check | 76 | 65 |

每种传输最高值均为正则 `149`、UTF-8 `118`，严格通过但正则预算只余 1。

## 源码最终只读门禁与阻塞

`git diff --check` exit `0`；固定 HEAD 与两个祖先检查通过，可见 Git 状态仅本文。三份 [源码 Skill](<../../../skills/rtree-workflow/SKILL.md>)、[模板 Skill](<../../../templates/.rtree/.misc/.skill/rtree-workflow/SKILL.md>)、[母库 Skill](<../../.misc/.skill/rtree-workflow/SKILL.md>) 字节完全相同，SHA256 `0778309040e16217b3b4b4d20b84f71d03f47f1eb3f5e6175b3b1a3b77c00f86`。[README 预览/确认示例](<../../../README.md#L72>) 与 [rtree-init 预览/确认示例](<../../../skills/rtree-init/SKILL.md#L82>) 两对的 branch/reason/superseded_by 一致；可选值省略/填写规则一致，确认与 token 是正式执行的新增参数。

源码模式命令先 sync-check、后 validate，使用 Python 3.14、`PYTHONPATH=src` 与禁写字节码：

```text
python -m rtree_workflow sync-check . --json                 exit 0
python -m rtree_workflow validate . --diff --json             exit 1
```

源码模式 errors 精确为：

```text
Git 钩子 SHA256 漂移：pre-merge-commit
Git 钩子 SHA256 漂移：pre-push
模板 SHA256 已过期：.rtree/.manifest.json
```

进一步用固定 HEAD 构建的安装包在仓外 cwd、清除 PYTHONPATH/PYTHONHOME、`-I -X utf8` 下对同一源码工作树核验，先 sync-check exit `0`、再 validate --diff exit `1`（job `bash-6c1a1b2dfb804e8a` 已收集）。双钩子漂移消失，仍有 `模板 SHA256 已过期：.rtree/.manifest.json`。这是实际失败，不能用安装包临时项目通过覆盖母库门禁。

只读字节诊断证明模板清单混用了换行：Git index/归档资源全部 LF，本工作树资源全部 CRLF；所有工作树模板仅将 CRLF 转 LF 后都等于固定归档/安装资源。下列四项 manifest SHA 对应 CRLF，其余七项对应 LF，因此不论直接读当前工作树还是 canonical wheel 都不能全部匹配：

| 模板清单键 | manifest / 当前 CRLF SHA256 | 固定归档与安装 LF SHA256 |
| --- | --- | --- |
| AGENTS.md | a0b56651f36af99f0be029d873943d9e068d34e1286a33515b958c8295d9f99c | 665324146e35975fb05b649ce93bf4fe13dd7548c9f3672790dcdf377f506fb2 |
| .rtree/.state-files/M01-foundation/01-feature-template.md | 1fab614583e26e9cbbce37130c6141be17368e3730b3a92b85dccc41d6c00073 | 0f839686bd6fdf91f05cee67b4334bf9b4ab90a792dc368826352ef6266a3baa |
| .rtree/STATE.md | 0136fb73a563c2dab4d7a3638d12f439939052c68223ad5d206edfd20407910f | bd97aa2a2f18d717415c6ca576b060046eca0ae65126017475be62bc7d809cfe |
| .rtree/.misc/.skill/rtree-workflow/SKILL.md | 0778309040e16217b3b4b4d20b84f71d03f47f1eb3f5e6175b3b1a3b77c00f86 | 0e9c349917dde062ad5c9dff87b4ca4fd495d3dfa1605ec1cac1a5110ac79a59 |

实际双钩子 SHA 与 manifest / canonical LF 均一致：pre-merge-commit `27e06ae80d777a9b71050e2a1b9dced67faaf86021ba0823c4b10576924f4385`，pre-push `094e401bbb7fa6c9c9d09b7981b73f78da0f68e3439828388e4ef8a412ced23f`；源码 CRLF 钩子模板分别为 `26217ce9ef32e350f76311d46cba1f2d04052ea56fd9d1e12cef70edb2b978e8` / `81d32fa8ad56c3e22b637449096d5fe809f075ba23de42434adcc242fbb9b32f`。未刷新 manifest、未修改真实共享 hooks，也未弱化精确字节检查。

scratch 受管资产已被 Git 跟踪，固定归档中母库与模板的 scratch ignore 字节相同；无缺失 scratch 资产或旧 M07 断链错误。sync-check 无 errors/warnings/violations，只有一条低优先级提醒：特性分支暂缓 STATE 总索引，合回后由根登记节点同步。该提醒允许暂缓，模板 SHA256 错误仍是独立真实阻塞。

完整回归结束与本文证据补全后，最终只读核验 job `bash-21a845192a3a4518` 已收集 exit `0`；这是诊断 driver 成功登记预期失败，不代表 validate 通过。它再次分别以源码和安装 canonical 环境执行 sync-check（各 exit `0`）、validate --diff（各 exit `1`），错误与上文精确一致；diff-check exit `0`、HEAD 固定、Git 可见状态只含本文，源码无字节码残留。每条 argv/cwd/exit 和错误保存在专属 Temp 的 final-gates 报告中。

## 限制与收尾

- CI 已有证据是实际 YAML Bash 的五个本地真实 Git 场景，没有 GitHub 托管实测；官方公开资料未保证附注 Tag 事件 `after` 必为原始 Tag OID。只有 peeled commit C 的事件按设计 fail closed，不弱化精确对象绑定，不宣称托管兼容性已证实。此部署限制不阻止其余本地工程验收。
- Python 3.10 仅有语法兼容检查，没有运行时证据；当前产品仅双 v2 钩子。
- 自建 Temp 整体保留供主审复核，包括原始日志、JUnit、wheel、新 venv、源码归档、临时真实 Git 仓库与 driver 报告；没有清理其他人的临时目录。测试子进程在源码中产生的 10 个忽略字节码文件均核对创建时间在本轮开始之后、绝对路径精确属于本工作树且为 `.pyc`，随后移入专属 Temp 的 `source-bytecode/`。收尾源码检查无 build、egg-info、dist、pytest cache 或字节码目录残留；可见状态只含本文。
- 所有启动的 managed jobs 已收集退出：唯一 pytest `0`、离线构建安装 `0`、安装 driver 初次 `1` / 仅续跑 `0`、源码模式门禁 `1`、安装 canonical 模式源码门禁 `1`。初次 driver 自身错误和源码 SHA256 真实门禁失败均已原样保留；无仍相关的后台 job，未另启常驻 jobserver。
- `.rtree/` 同步核验：唯一更新本文；sync-check 通过，总索引暂缓提醒交由根登记节点在合回时同步。当前结论是完整回归和安装包真实工程链路通过，源码模板指纹门禁未通过，不得把 M08 标记为最终验收通过。修复该元数据一致性超出本叶唯一写入范围，须由主代理另行安排。
