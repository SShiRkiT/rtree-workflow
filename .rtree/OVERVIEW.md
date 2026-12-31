# rtree-workflow 研发全景

rtree-workflow（v4.0.0）为 Git 项目提供极简、可跨会话恢复的 Agent 协作与发布工具链：纯 CLI（单一 `rtree` 入口，8 个叶命令）+ 单一 Skill（[SKILL.md](<../skills/rtree-workflow/SKILL.md>)）+ 本地可扩双钩子（`pre-push`、`pre-merge-commit`）。全源码收敛至 **13 个 Python 模块 / 3,767 行**（较 v3.0.0 的 ~9,003 行削减 58.2%）。总体架构取舍见 [ADR-0015](<.decisions-files/0015-v4-minimal-core-pr-merge-and-reverse-audit.md>)。

## 受众边界

[README.md](<../README.md>)（英文主门面）与 [README.zh-CN.md](<../README.zh-CN.md>) 面向客户与首次评估者；本页面向研发与 Agent，说明目录拓扑、模块边界和验收方式。领域术语统一查 [CONTEXT.md](<CONTEXT.md>)。受众分离早期约定见 [ADR-0002](<.decisions-files/0002-directory-naming-and-audience-split.md>)，v3 重建背景见 [ADR-0013](<.decisions-files/0013-v3-architecture-and-oss-rebuild.md>)，v4.0.0 收敛方案见 [ADR-0015](<.decisions-files/0015-v4-minimal-core-pr-merge-and-reverse-audit.md>)。

## 文档与触发矩阵

| 文档 | 读取时机 | 事件驱动写入时机 |
| --- | --- | --- |
| [STATE.md](<STATE.md>) / [.state-files/](<.state-files/>) | 任务启动、恢复或切换前；执行阶段或叶子时读相关详档 | 节点开工、阻塞、验收完成、取消或回退时立即更新详档；特性分支并行期不改总索引，合回 `rtree-workflow` 后立即同步 `STATE.md`。 |
| [DECISION.md](<DECISION.md>) / [.decisions-files/](<.decisions-files/>) | 方向或边界取舍前；需要追溯决策动机时 | 方向拍板、取代或回滚时立即新增或更新 ADR，并同步索引。 |
| [CONTEXT.md](<CONTEXT.md>) | 术语有歧义或实体边界不清时 | 新增、改名、废弃领域术语，或实体边界变化时立即更新。 |
| [OVERVIEW.md](<OVERVIEW.md>) | 首次接手或任务跨模块时 | 目录拓扑、核心模块职责、边界或主链路变化时立即更新。 |

事件写入不等会话结束或提交前集中补写。提交前运行 `rtree validate`（硬阻断缺失必需文件/断链/未替换双大括号模板占位符/发布分支污染；软告警受管块/索引行数、钩子漂移与模板占位）。定期结合 `rtree audit` 与 Skill 4 步反向修剪 SOP 清理陈旧文档。

## v4.0.0 目录拓扑

```text
rtree-workflow/
├── AGENTS.md                        # AI Agent 受管入口（rtree-begin/end 块，公开树仅剥离受管块）
├── LICENSE                          # MIT
├── README.md                        # 英文主门面
├── README.zh-CN.md                  # 中文说明
├── pyproject.toml                   # v4.0.0 元数据与单一 rtree CLI 入口
├── docs/
│   ├── install.md                   # 一句话安装引导
│   ├── assets/                      # 14 张公开视觉资产（EN/ZH 各 7 张）
│   └── integrations/codegraph.md    # 可选外部代码图谱集成说明（不捆绑）
├── skills/rtree-workflow/SKILL.md   # 单一英文权威 Skill，由 rtree install-skills 分发
├── src/rtree_workflow/              # 确定性 Python 核心（13 个模块 / 3,767 行）
├── templates/
│   ├── en/ 与 zh/                   # 双语 AGENTS / README / .rtree 模板
│   ├── shared/.scratch/.gitignore
│   └── git/hooks/                   # 可扩受管段（# rtree-managed-begin/end）双钩子
└── tests/                           # 单元测试、集成链路与文档断链校验
```

## 13 模块职责与行数表（合计 3,767 行）

| 模块 | 行数 | 职责与公开接口 |
| --- | ---: | --- |
| [__init__.py](<../src/rtree_workflow/__init__.py>) | 27 | 包导出与版本元数据 |
| [__main__.py](<../src/rtree_workflow/__main__.py>) | 17 | `python -m rtree_workflow` 入口转发 |
| [_files.py](<../src/rtree_workflow/_files.py>) | 229 | 路径安全校验、双语模板渲染、文件与清单读写 |
| [_markdown.py](<../src/rtree_workflow/_markdown.py>) | 342 | `rtree-begin/end` 受管块注入/剥离、相对链接与占位符检查、ADR 与状态解析 |
| [branch_archive.py](<../src/rtree_workflow/branch_archive.py>) | 161 | 轻量分支收尾：`merged`（可选 `--keep-tag`）与 `abandoned`（`--dry-run`→`--yes`，纯文本附注 Tag `refs/tags/archive/abandoned/<branch>` + 原子删分支） |
| [cli.py](<../src/rtree_workflow/cli.py>) | 265 | 单一 `rtree` CLI：8 个叶命令、`--json` 输出与退出码 `0`/`1`/`2` |
| [detector.py](<../src/rtree_workflow/detector.py>) | 35 | 项目三态识别（`Empty`、`LocalCodeNoGit`、`GitRepo`）与根路径校验 |
| [engine.py](<../src/rtree_workflow/engine.py>) | 650 | 统一门面：编排 `inspect`/`setup`/`validate`/`audit`/`publish`/`push`/`branch close`，含 `rtree_audit` 反向修剪证据采集与 `--merge-pr` 调度 |
| [git_ops.py](<../src/rtree_workflow/git_ops.py>) | 1,278 | 共享 Git 层：两分支拓扑、纯净投影（剥离 `.rtree/`/受管块、剔除 `deny_paths`、404 断链检查）、多段 `-m`/`-F`、`--merge-pr` 双父/原生 Octopus Merge、增量 `safe_push` 与历史采集 |
| [models.py](<../src/rtree_workflow/models.py>) | 130 | v4.0.0 常量（`template_version = "4.0.0"`、软告警行数上限）与精简清单模型 |
| [policy.py](<../src/rtree_workflow/policy.py>) | 132 | 清单校验（向后容忍旧 v3 冗余字段）与 `publish_policy.deny_paths` 公开路径审计 |
| [policy_gate.py](<../src/rtree_workflow/policy_gate.py>) | 172 | 去重后的本地双钩子门禁：受管段安装与漂移检测、`pre-push` 放行私有备份并审计公开远端、`pre-merge-commit` 保护 `main`/`master`/`publish_branch`/`release/*` |
| [skill_installer.py](<../src/rtree_workflow/skill_installer.py>) | 329 | 单代理 Skill 安装（`claude`/`cursor`/`codex`/`gemini` 或 `--dir`，裸调用退出码 `2`） |
| **合计** | **3,767** | **13 个 Python 模块** |

## Git 两分支、清单与外部 PR 机制

- **研发线与发布线**：`rtree-workflow` 跟踪项目源码、`AGENTS.md` 与 `.rtree/`；发布分支（清单 `publish_branch`，母库为 `repo-publish` 映射 `origin/main`）仅含纯净公开树。`rtree publish` 剥离 `.rtree/`、受管 `AGENTS.md` 块与 `publish_policy.deny_paths` 命中路径，并拦截公开树 404 断链。
- **精简清单 `.rtree/.manifest.json`**：仅保留 `template_version`（`"4.0.0"`）、`lang`、`publish_branch`、可选 `publish_remote_branch`、`publish_policy: {"deny_paths": []}`、`hooks_enabled` 与 `hooks_sha256`（读取时向后容忍旧 v3 冗余字段）。
- **可扩双钩子**：`pre-push` 与 `pre-merge-commit` 以 `# rtree-managed-begin` / `# rtree-managed-end` 包裹受管区，用户可在尾段自由追加自定义命令；`pre-merge-commit` 精确保护 `main`/`master`/`publish_branch`/`release/*`。
- **安全推送**：`rtree push <remote> [--remote-branch BRANCH] [--version vX.Y.Z]` 只推发布分支与指定版本 Tag，增量审计未推送新提交，永不 `--force` 或 `--tags`；列入 `rtree.privateBackupRemote` 的私有远端可接收完整研发历史。
- **外部 PR 紫色 `Merged` 双路径**：路径 A（本地先审/改/测）：拉 PR → 任意方式（`cherry-pick`/`squash`/`merge`）合入 `rtree-workflow` → `rtree publish --merge-pr <ref>`（单 PR 双父合并；重复传入触发原生 Octopus Merge）→ `rtree push origin`；路径 B（GitHub 网页直合）：网页点 Merge / Squash and merge → 本地 `fetch` 对齐发布分支并同步回 `rtree-workflow`。

## 核心闭环（8 个叶命令）

1. **Inspect**：`rtree inspect [path]` 只读检查仓库分支、清单与配置。
2. **Setup / Adopt**：`rtree setup [path] [--lang en|zh] [--dry-run]` 初始化双语 `.rtree/`、注入 `AGENTS.md` 受管块（保留块外正文）并安装双钩子受管段。
3. **Validate**：`rtree validate [path]` 硬阻断必需文件缺失、断链、未替换双大括号模板占位符与发布分支污染；软告警行数（`AGENTS.md` 仅受管块 ≤85、`STATE.md` ≤120、`DECISION.md` ≤100）、钩子漂移与模板占位。
4. **Audit & Reverse-Prune**：`rtree audit [path] [--limit N]` 确定性采集行数超标、孤立 ADR、相对断链、陈旧状态（>20 commits）、近期 `fix`/`revert`/`refactor` 踩坑提交、`.scratch/` 笔记与修订过的旧 ADR，配合 Skill 4 步反向修剪 SOP 清理过期记录。
5. **Publish**：`rtree publish [path] [--dry-run] [-m MSG ...] [-F FILE|-] [--merge-pr REF ...] [--version vX.Y.Z]` 投影纯净提交并支持多段说明与外部 PR 合并标记。
6. **Push**：`rtree push [path] <remote> [--remote-branch BRANCH] [--version vX.Y.Z]` 增量审计并安全推送。
7. **Branch Close**：`rtree branch close [path] <branch> --mode merged [--keep-tag]` 或 `--mode abandoned --reason "..." --dry-run` → `--yes`（纯文本附注 Tag `refs/tags/archive/abandoned/<branch>` + 原子删分支）。
8. **Install Skills**：`rtree install-skills --target <claude|cursor|codex|gemini>`（或 `--dir <path>`），单代理安装，裸调用退出码 `2`。

## 开发环境与工程规范

- **环境与入口**：Python >= 3.10，仅标准库，零运行时依赖；editable 安装 `python -m pip install -e . --no-build-isolation --no-deps`，暴露单一 `rtree` CLI 入口（`python -m rtree_workflow <command>` 等价）。
- **常用验证**：全量测试 `python -m pytest -q -p no:cacheprovider`；工作流校验 `rtree validate . --json`；反向修剪采集 `rtree audit . --json`；发布预演 `rtree publish . --dry-run --json`；可选外部代码图谱说明见 [codegraph.md](<../docs/integrations/codegraph.md>)。
- **代码风格**：Python 严格遵循 PEP 8，公开接口写明类型标注与 docstring；Windows 下无输入子进程显式传 `stdin=subprocess.DEVNULL`。
- **内部与运行态边界**：非公开调研与维护记录放 [.scratch/](<.scratch/>)；诊断、沙箱与缓存只放 `.rtree/.scratch/.tmp/` 或仓库外，收尾清理。
- **历史文档**：历史 ADR 的演进关系以 [DECISION.md](<DECISION.md>) 索引为准；早期阶段详档保留原文，已移除的旧路径仅作纯文本历史记录。
