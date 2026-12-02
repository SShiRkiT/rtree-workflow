# M08 · canonical 资源换行与清单一致性

**状态：** `[x]` 本叶最小 LF 修复及续跑证据已交付；历史 driver 失败保留于下文，不代表整体 M08 用户验收。
**基线：** `5a27311f124bbdee00d04c92e3de55675f364b83`；生产源码冻结于 `ce633f287b9b8edc50332304752c6e576a1ed86f`。
**分支：** `dsh-wt/wt-bc10e986`。

## 目标、边界与依赖

根目标是消除 [最终验收记录](<05-validation.md#L145>) 的真实跨检出 SHA256 阻塞。可见交付仅为根 [.gitattributes](<../../../.gitattributes>)、[manifest](<../../.manifest.json>)、[新增回归](<../../../tests/test_cumulative_line_endings.py>) 和本文；生产源码、现有测试、模板语义、版本、策略、基线、总 STATE 与 ADR 不变。

| 叶子 | 依赖 | 写入边界 | 可验证完成条件 |
| --- | --- | --- | --- |
| LF 字节合同 | 已知红证据 | 属性文件；授权 canonical 文本仅 CRLF→LF | 每个资源字节精确等于 HEAD LF blob；源码及模板 Git diff 为零 |
| 标准清单升级 | LF 字节合同 | manifest 仅由标准 upgrade 生成 | dry-run 仅清单；正式执行仅清单；再次预览空；共享 hooks 字节与 mtime 不变 |
| 真实 Git 红绿回归 | 标准升级 | 新增测试 | 仓外跟踪文件夹具；旧无属性 true 检出红；true/input/false clone 绿；真实 hash/upgrade/validate/sync-check |
| 定向验收与收尾 | 前三叶 | 本文 | 指定三测试文件一次定向、源码门禁、diff-check、四文件交付核对 |

## 根因与实施前证据

Git HEAD、index 与已验收 wheel 的 canonical 模板均为 LF；Windows 干净 worktree 的 `core.autocrlf` 将资源检出为 CRLF。11 项模板指纹中，4 项对应 CRLF、7 项对应 LF，任一完整资源源都无法全部匹配。源码钩子模板 CRLF，而实际共享钩子为 canonical LF，因此源码验证额外误报两项 hook 漂移。精确字节 SHA256 合同合理，本修复不改变哈希或运行时换行处理。

实施前源码 `sync-check` 成功；`validate --diff` 错误原文：

```text
Git 钩子 SHA256 漂移：pre-merge-commit
Git 钩子 SHA256 漂移：pre-push
模板 SHA256 已过期：.rtree/.manifest.json
```

完整 manifest 原始字节已备份；实施前 SHA256 为 `7b6c0c701a7e4daa168849f14c3fe29231b59224053258f5b30dd1c2b2275bea`。同时保存所有非模板哈希字段的策略快照和共享双钩子原字节、SHA256、mtime。专属仓外证据目录为 `C:/Users/srtsh/AppData/Local/Temp/rtree-line-endings-exneucvb`。

属性仅约束本母库 canonical 文本：整个 templates、源码与母库两份 workflow Skill、母库 scratch ignore、manifest。现存物理 CRLF 逐项读取并预检：14 个模板文件加 3 个母库资源，仅 CRLF→LF 后均精确等于 HEAD blob，无内容差异。

## 标准升级与字节证据

采用本 worktree 源码 `PYTHONPATH=src`，依次调用 `rtree_upgrade(dry_run=True, upgrade_root_agents=False)`、相同输入正式执行、再次 dry-run；不迁移 Git 模型、不升级根入口。第一次预览 `proposed` 和正式 `changed` 均精确为 `[".rtree/.manifest.json"]`，第二次预览 `proposed=[]`。无 hooks、Skill、scratch 或本地 exclude 修改。

17 个授权资源均归一为 HEAD canonical LF 原字节。标准 upgrade 仅更换下表 4 项 `templates_sha256`，其余 7 项指纹与所有其它字段不变；`hooks_sha256`、`template_version=2.1.0`、`git_model=v2`、`managed_agents`、迁移记录、分支、发布策略、卫生策略均与完整快照相同。母库可选 `history_baseline` 原本不存在，升级后仍不存在。manifest 升级后 SHA256 为 `b2cae0fa92ea760df57c60d3512de02dda4c8f8b5fddeaa60484f9a50ad3cb42`。

| 清单模板键 | 升级前 CRLF SHA256 | 标准升级后 LF SHA256 |
| --- | --- | --- |
| `AGENTS.md` | `a0b56651f36af99f0be029d873943d9e068d34e1286a33515b958c8295d9f99c` | `665324146e35975fb05b649ce93bf4fe13dd7548c9f3672790dcdf377f506fb2` |
| `.rtree/.state-files/M01-foundation/01-feature-template.md` | `1fab614583e26e9cbbce37130c6141be17368e3730b3a92b85dccc41d6c00073` | `0f839686bd6fdf91f05cee67b4334bf9b4ab90a792dc368826352ef6266a3baa` |
| `.rtree/STATE.md` | `0136fb73a563c2dab4d7a3638d12f439939052c68223ad5d206edfd20407910f` | `bd97aa2a2f18d717415c6ca576b060046eca0ae65126017475be62bc7d809cfe` |
| `.rtree/.misc/.skill/rtree-workflow/SKILL.md` | `0778309040e16217b3b4b4d20b84f71d03f47f1eb3f5e6175b3b1a3b77c00f86` | `0e9c349917dde062ad5c9dff87b4ca4fd495d3dfa1605ec1cac1a5110ac79a59` |

共享真实双钩子的原字节与 `mtime_ns` 均保持不变：pre-merge-commit SHA256 `27e06ae80d777a9b71050e2a1b9dced67faaf86021ba0823c4b10576924f4385`、mtime `1795880321000119900`；pre-push SHA256 `094e401bbb7fa6c9c9d09b7981b73f78da0f68e3439828388e4ef8a412ced23f`、mtime `1795880321000617800`。

## 真实 Git 回归与最终门禁

新增测试仅将 `git ls-files` 跟踪文件与新增属性文件复制到仓外 Temp，显式提交干净的 repo-publish 空树基线与 rtree-workflow 研发线；不复制 .git、未跟踪文件、Temp 或 .dsh 树。夹具将真实空树基线作为可选历史基线提交，以验证标准升级保留策略及基线。三种本地 clone 分别使用局部 `core.autocrlf=true/input/false`，不修改全局或源仓配置。仅 patch 两处资源根 provider 指向 clone/templates，哈希、Git、validate 均为真实实现。

真实 clone 绿证据：`core.autocrlf=true/input/false` 三组均检查全部属性资源实际 LF、三份 Skill 字节相同、scratch ignore 镜像相同；实际 11 项模板 hash 与升级后的母库清单完全相等，canonical hooks LF 与清单相等。标准 upgrade 仅在各 clone 自有 Git 目录安装两个 hooks 并补本地 exclude；`validate --diff`、`sync-check` 均通过，重复 upgrade dry-run 无变更，策略和已提交可选基线完整保留，clone 工作区干净。

旧无属性红对照：真实 `core.autocrlf=true` clone 的模板实际为 CRLF、11 项真实 hash 均与 canonical 清单不同，真实 validate 返回 `模板 SHA256 已过期：.rtree/.manifest.json`。这是被明确断言的预期对照，未计为修复失败。

指定三测试文件仅运行一次：`15 passed in 31.38s`，pytest exit `0`（新增真实换行回归 4 例、原模板/资产定向合计 11 例），无 skip。环境为指定 Python 3.14 可执行文件、pytest 8.4.2，`PYTHONPATH=src PYTHONUTF8=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONDONTWRITEBYTECODE=1`，参数 `-q -s -rs -p no:cacheprovider`，stdin 为 DEVNULL，basetemp 和 JUnit/log 均位于上述仓外证据目录。测试后仅对新测试做 PEP 8 折行和 docstring 缩短，无执行逻辑变化，未重复测试。

收尾只读证据脚本执行到异常前已经通过以下断言：HEAD 未移动；生产源码与全部模板相对冻结提交的 Git blob 零 diff；授权归一资源及既有测试语义 Git diff 为零；`git diff --check` exit `0`；唯一已跟踪变更为 manifest，三个未跟踪交付恰为属性文件、新测试、本文；17 项实际 LF 字节逐项等于 HEAD blob；三 Skill 完全相同、scratch 镜像相同；实际 11 项模板 hash 与清单相等；清单恰改指定 4 项、全部非模板哈希字段不变。共享双钩子字节与 mtime 未动的完整验收已由标准 upgrade 执行后证据确认。

收尾证据脚本因将备份文件名误加 `-before` 后缀而 exit `1`，原文如下；实际备份位于证据目录下的 `pre-merge-commit` 与 `pre-push`。此错误发生在最终源码 `sync-check`、`validate --diff` 与最后一次 upgrade 预览之前，三项未执行，不宣称最终门禁通过。按失败停止约定未修正重跑，无产品测试失败；主代理可在评审时使用实际备份名补验，且无需重复定向或全量测试。

```text
Traceback (most recent call last):
  File "<stdin>", line 50, in <module>
  File "C:\Users\srtsh\AppData\Local\Python\pythoncore-3.14-64\Lib\pathlib\__init__.py", line 782, in read_bytes
    with self.open(mode='rb', buffering=0) as f:
         ~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^
  File "C:\Users\srtsh\AppData\Local\Python\pythoncore-3.14-64\Lib\pathlib\__init__.py", line 776, in open
    return io.open(self, mode, buffering, encoding, errors, newline)
           ~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
FileNotFoundError: [Errno 2] No such file or directory: 'C:\\Users\\srtsh\\AppData\\Local\\Temp\\rtree-line-endings-exneucvb\\pre-merge-commit-before'
```

## 从失败点续跑的最终证据

新一轮租约仅更新本文，并允许原外部 Temp 目录的必要证据修复。先 glob 确认真实备份名；原失败 driver 使用 stdin 执行、Temp 没有实体脚本，因此先按原记录保存 [driver 副本](<C:/Users/srtsh/AppData/Local/Temp/rtree-line-endings-exneucvb/final-evidence-failed.py>) 并 read，再仅将备份路径表达式 `(report / (name + '-before'))` 修为 `(report / name)`。续跑仅执行原 driver 中被中断的 hooks 比较循环，未执行原 driver 的已完成前置段或 upgrade 段；随后以 fresh 子进程执行从未运行的源码 CLI 门禁。未重跑 pytest、标准 upgrade 或 dry-run。上述历史 exit `1` 和 traceback 保留不变。

[续跑汇总](<C:/Users/srtsh/AppData/Local/Temp/rtree-line-endings-exneucvb/resume-summary.json>) exit `0`。两个共享真实 hooks 与最初备份逐字节完全相等，SHA256 也分别仍为上文两值；pre-merge-commit 的 `mtime_ns` 前后均为 `1795880321000119900`，pre-push 前后均为 `1795880321000617800`，未发生 hooks 写入。当前清单剔除 `templates_sha256` 后的完整对象，分别与完整原清单的同部分及独立策略快照精确相等；版本、hook 哈希、分支模型、策略、卫生字段及可选基线语义全部保留。

fresh 进程显式使用本 worktree 为 cwd、`PYTHONPATH=src` 和指定 Python 3.14 可执行文件；另外取证确认实际 `engine` 与 templates provider 均指向本 worktree，不使用根检出或已安装包资源。解析 CLI 原始 JSON 的结果如下，未仅根据 wrapper exit 判断成功：

| 源码命令 | CLI exit | ok | errors | warnings | violations | suggestions |
| --- | --- | --- | --- | --- | --- | --- |
| `python -m rtree_workflow sync-check . --json` | `0` | `true` | `[]` | `[]` | `[]` | 1 条 low，完整内容见下方 |
| `python -m rtree_workflow validate . --diff --json` | `0` | `true` | `[]` | 1 条，原文见下方 | `[]` | 该字段未返回，未改写成空列表 |

sync-check 原始 suggestion：

```json
{
  "priority": "low",
  "reason": "特性分支暂缓改总索引，合回后再同步 STATE.md",
  "target": ".rtree/STATE.md",
  "triggers": [".rtree/.state-files/M08-cumulative-review/04-line-endings.md"]
}
```

validate 的唯一 warning 原文：

```text
同步提醒：.rtree/STATE.md：特性分支暂缓改总索引，合回后再同步 STATE.md
```

本轮同时完成 `git diff --check` exit `0`，生产 src 与全部 templates 的 Git blob 相对冻结 `ce633f287b9b8edc50332304752c6e576a1ed86f` 零 diff、当前 worktree 对上述范围语义零 diff；三份 Skill 实际 LF 且逐字节相同，scratch ignore 镜像逐字节相同。原交付的属性文件、清单、新测试在本轮前后 SHA256 完全相同，依次为 `bc050a335e0b595e55c67c42e6ef949561001fac81abac26893a53e4dccf5924`、`b2cae0fa92ea760df57c60d3512de02dda4c8f8b5fddeaa60484f9a50ad3cb42`、`466e659d257702a884d4308caca7b8cb14b829886814b627361c1e74dcffc07d`。

`.rtree/` 同步核验：本叶仅更新本文；特性分支暂缓总 STATE，由主代理合回节点同步。根工作区的物理 LF 归一由主代理另派，本叶未写根工作区。未执行 commit、merge、远端操作；本叶已交付不等于整体 M08 用户验收。
