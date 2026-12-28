# rtree-workflow 研发全景

rtree-workflow（v3.0.0）为 Git 项目提供可跨会话恢复的 Agent 协作与发布工具链：CLI 优先（`rtree`），可选极薄 4 工具 stdio MCP；代码与工作流元数据在 `rtree-workflow` 研发主线中可追溯，对外发布分支只承载纯净公开树。完整的日常协作规范见 [rtree-workflow Skill](<../skills/rtree-workflow/SKILL.md>)，总体架构取舍见 [ADR-0013](<.decisions-files/0013-v3-architecture-and-oss-rebuild.md>)。

## 受众边界

[README.md](<../README.md>)（英文主门面）与 [README.zh-CN.md](<../README.zh-CN.md>) 面向客户与首次评估者；本页面向研发与 Agent，说明目录拓扑、模块边界和验收方式。领域术语统一查 [CONTEXT.md](<CONTEXT.md>)。产品与工作流元数据分离的早期约定见 [ADR-0002](<.decisions-files/0002-directory-naming-and-audience-split.md>)；v3.0.0 的实施背景见 [ADR-0013](<.decisions-files/0013-v3-architecture-and-oss-rebuild.md>)。

## 文档与触发矩阵

| 文档 | 读取时机 | 事件驱动写入时机 |
| --- | --- | --- |
| [STATE.md](<STATE.md>) / [.state-files/](<.state-files/>) | 任务启动、恢复或切换前；执行阶段或叶子时读相关详档 | 节点开工、阻塞、验收完成、取消或回退时立即更新详档；特性分支并行期不改总索引，合回 `rtree-workflow` 后立即同步 `STATE.md`。取消节点用 `[-]` 标记并写明非空原因与归档引用，取消文档须先提交到研发主线。 |
| [DECISION.md](<DECISION.md>) / [.decisions-files/](<.decisions-files/>) | 方向或边界取舍前；需要追溯决策动机时 | 方向拍板、取代或回滚时立即新增或更新 ADR，并同步索引。 |
| [CONTEXT.md](<CONTEXT.md>) | 术语有歧义或实体边界不清时 | 新增、改名、废弃领域术语，或实体边界变化时立即更新。 |
| [OVERVIEW.md](<OVERVIEW.md>) | 首次接手或任务跨模块时 | 目录拓扑、核心模块职责、边界或主链路变化时立即更新。 |

事件写入不等会话结束或提交前集中补写。主代理为每份详档指定唯一写入者，并把 `.rtree/` 更新纳入叶子 Definition of Done；提交前运行 `rtree validate`（`rtree validate . --json` 输出 `errors` / `warnings` / `info`）。

## v3.0.0 目录拓扑

```text
rtree-workflow/
├── AGENTS.md               # AI Agent 受管入口（rtree-begin/end 块，公开树整体剥离）
├── LICENSE                 # MIT
├── README.md               # 英文主门面
├── README.zh-CN.md         # 中文说明
├── mcp-config.example.json # 可选 4 工具 MCP 客户端配置示例
├── pyproject.toml          # v3.0.0 元数据与 rtree / rtree-workflow / rtree-mcp 入口
├── docs/integrations/codegraph.md  # 可选外部代码图谱集成说明（不捆绑）
├── skills/rtree-workflow/SKILL.md  # 单一英文权威 Skill，由 rtree install-skills 分发
├── src/rtree_workflow/     # 确定性 Python 核心
├── templates/
│   ├── en/ 与 zh/          # 双语 AGENTS / README / .rtree 模板
│   ├── shared/.scratch/.gitignore
│   ├── git/hooks/          # 跨平台 pre-merge-commit、pre-push 双钩子
│   └── policy/manifest-policy.schema.json
└── tests/                  # <30 秒测试金字塔
```

不再包含 v1 兼容路径、snapshot 工具、`examples/ci/` 企业 CI 子系统、`templates/root/`，也不随模板复制 `.rtree/.misc/.skill/` 旧副本；Skill 只有 `skills/rtree-workflow/SKILL.md` 一份权威源。

## 模块职责边界

| 模块 | 职责与公开接口 | 不承担的职责 |
| --- | --- | --- |
| [engine.py](<../src/rtree_workflow/engine.py>) | 统一门面：`rtree_inspect`、`rtree_setup`（含 v2→v3 清单迁移与根目录冲突协商）、`rtree_validate`、`rtree_state_fold`、`rtree_publish`、`rtree_push`、`rtree_close_branch` | 直接拼装 Git 命令细节；模板文本内容 |
| [git_ops.py](<../src/rtree_workflow/git_ops.py>) | v3 两分支拓扑 `init_v3_repo`；`publish_clean_tree`（剥离 `AGENTS.md` 块、公开树 404 断链审计、`Rtree-Source` Trailer）；`safe_push`（只推发布分支与版本 Tag）；`audit_tree` / `audit_history`；元数据检测 | 分支收尾归档策略；本地钩子脚本执行 |
| [policy_gate.py](<../src/rtree_workflow/policy_gate.py>) | 本地双钩子门禁：私有备份远端放行、公开远端防手滑审计与一键配置提示 | 企业级远端 CI 审计 |
| [branch_archive.py](<../src/rtree_workflow/branch_archive.py>) | `close_branch` 统一收尾：`merged` 校验祖先后删除；`abandoned` 预览、`confirm_token` 与 `archive/abandoned/<branch>/<tip_oid>` 附注 Tag 原子留底 | 已合回分支的 `archive/<branch>` 标签创建（由 `--keep-tag` 提供） |
| [skill_installer.py](<../src/rtree_workflow/skill_installer.py>) | `install_skills`：安装单一 Skill 到 claude / cursor / codex / gemini 宿主目录，支持 `--project` 与 `--dir` 自定义路径 | 修改 Skill 正文；安装宿主插件 |
| [cli.py](<../src/rtree_workflow/cli.py>) | `rtree` / `rtree-workflow` argparse CLI：`inspect`、`setup`、`validate`、`publish`、`push`、`branch close`、`state fold`、`install-skills`、`mcp`；`--json` 与退出码 0/1/2 | 业务判定逻辑 |
| [mcp_server.py](<../src/rtree_workflow/mcp_server.py>) | 4 工具 stdio MCP：`rtree_inspect`、`rtree_validate`、`rtree_publish`、`rtree_close_branch`，`path` 必填；`rtree-mcp` 入口 | 推送能力（MCP 永不自动 push） |
| [models.py](<../src/rtree_workflow/models.py>) | v3 常量（`TEMPLATE_VERSION = "3.0.0"`、`GIT_MODEL_V3`、`LINE_LIMITS`、`REQUIRED_FILES`）与清单数据模型 | 文件读写 |
| [policy.py](<../src/rtree_workflow/policy.py>) | 清单校验、公开路径策略审计、根目录卫生扫描（5 个混淆根目录与豁免登记） | 决定发布提交内容 |
| [_markdown.py](<../src/rtree_workflow/_markdown.py>) | `rtree-begin/end` 受管块注入与剥离、相对链接与公开树断链审计、占位符、大小写折叠冲突、显式 `[x]/[>]/[-]/[ ]` 状态解析、ADR 状态解析、`STATE.md` 折叠 | 页面渲染 |
| [history_policy.py](<../src/rtree_workflow/history_policy.py>) | 公开历史基线校验与历史豁免计算 | 路径策略本身 |
| [detector.py](<../src/rtree_workflow/detector.py>) | 项目三态识别（`Empty`、`LocalCodeNoGit`、`GitRepo`）与根路径校验；不猜测语言命令 | 创建或修改任何文件 |
| [_files.py](<../src/rtree_workflow/_files.py>) | 本地路径安全校验、双语模板清单与渲染、文件写入 | Git 操作 |

## Git 两分支与纯净发布主线

- `rtree-workflow` 是研发与私有备份主线，跟踪项目本体、根 `AGENTS.md` 与 `.rtree/`。`rtree publish` 由研发提交投影出纯净公开树：剥离 `AGENTS.md` 受管块与 `.rtree/`，审计 `publish_policy`（`deny_paths` / `allow_paths`）和公开树 404 断链，生成带 `Rtree-Source` Trailer 的公开提交。
- 发布分支由清单 `publish_branch` 决定：母库保持 `repo-publish`（映射对外 `main`）；新建仓库与开源仓库默认 `main`；接管仓沿用既有 `main`/`master` 并记入清单。
- `rtree push <remote>` 只推 `<publish_branch>:<remote_branch>` 与指定版本 Tag，绝不使用 `--tags`。列入 `rtree.privateBackupRemote` 的私有备份远端接受完整研发历史；其他远端一律按公开远端审计。
- 严禁把研发历史合入发布线；短期分支从 `rtree-workflow` 切出，`feat/*`、`fix/*`、`refactor/*` 及其它未合入分支统一用 `rtree branch close --mode merged|abandoned` 收尾。
- 威胁模型：本地 `pre-push` / `pre-merge-commit` 双钩子加确定性发布/推送工具，防止开发者与 AI 误将内部分支、归档 Tag 或工作流元数据推向公开远端；不再维护服务端 CI 审计子系统。

## 核心闭环

1. **Bootstrap / Adopt**：`rtree setup [path] [--lang en|zh]` 建两分支、渲染双语模板、安装跨平台双钩子并写入 `rtree.python`；接管仓可自动迁移 v2 清单，根目录混淆项通过 `--migrate-root` / `--exempt-root` 协商。
2. **Resume**：按 Skill 的事件矩阵续接；无法定位原任务时，从 [STATE.md](<STATE.md>) 恢复。
3. **Execute**：主代理拆树、按写入边界派工；调度关闭时直接执行并同步详档。
4. **Validate**：`rtree validate [path]` 核对状态交叉检查、ADR 索引、断链、根目录卫生、钩子与发布分支隔离。
5. **Publish**：运行 `rtree publish [path] --dry-run --json`，核对公开树路径清单、违规、文件数、`pending_commits`、`message_warnings`；取得审批后 `rtree publish [path] -m MSG [--version V]`。
6. **Push**：经审批后 `rtree push [path] <remote> --version V`。
7. **Close & Distribute**：`rtree branch close` 收尾分支；`rtree install-skills` 向宿主分发 Skill；`rtree state fold` 折叠过期已完成阶段。

## 开发环境、调试入口与工程规范

- 环境与依赖：Python >= 3.10，仅标准库，无第三方运行时依赖；本地 editable 安装 `python -m pip install -e . --no-build-isolation --no-deps`，提供 `rtree`、`rtree-workflow`、`rtree-mcp` 三个入口。
- 验证命令：全量测试 `python -m pytest -q -p no:cacheprovider`（<30 秒）；母库校验 `rtree validate . --json`；发布预演 `rtree publish . --dry-run --json`；stdio MCP 服务 `rtree mcp`（客户端示例见 [mcp-config.example.json](<../mcp-config.example.json>)）。
- 调试入口：`rtree inspect . --json` 查看状态、Git、清单与钩子；`python -m rtree_workflow <command>` 与 `rtree <command>` 等价；可选代码图谱集成见 [docs/integrations/codegraph.md](<../docs/integrations/codegraph.md>)。
- 代码风格：Python 严格遵循 PEP 8，公开接口写明类型标注与 docstring；CLI 文本、MCP 描述与 Skill 正文面向外部使用英文；Windows 下所有无输入子进程显式传 `stdin=subprocess.DEVNULL`。
- 测试分层：`tests/test_models_and_policy.py`、`tests/test_markdown_and_fold.py` 覆盖纯逻辑；`tests/test_git_publish_and_push.py`、`tests/test_policy_gate_hooks.py`、`tests/test_branch_close.py`、`tests/test_setup_validate_and_migration.py`、`tests/test_skill_installer.py`、`tests/test_cli_and_mcp.py` 覆盖集成链路；`tests/test_templates_and_docs.py` 覆盖模板、Skill 与公开文档死链。

## 内部资产与运行态边界

- 内部调研、内部维护说明、内部 Issue 等非公开资产必须且只能放在 [.scratch/](<.scratch/>)；经敏感信息检查的纯文本可跟踪入 `rtree-workflow`。正式状态、ADR、术语与规范仍走各自规范路径。
- 诊断、沙箱、缓存等运行态只放 `.rtree/.scratch/.tmp/`、隔离 worktree 或仓库外，收尾清理。根 `.scratch/`、`.state-files/`、`.decisions-files/`、`.misc/`、`.tmp/` 等混淆入口和未登记运行态残留均为 error。
- 历史决策的演进关系以 [DECISION.md](<DECISION.md>) 索引与各 ADR 状态行为准；早期阶段详档保留原文，其引用的 v3 已删除路径以纯文本记录，不再作为有效链接。
