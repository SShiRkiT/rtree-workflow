# rtree-workflow

**rtree-workflow** 是一套专为 AI Agent 树状编排（R-Tree Orchestration）和 Git 项目设计的确定性研发工作流引擎。它让团队用阶段、可验收的叶子任务和决策记录跨会话协作，通过双常驻分支与纯净发布树隔离工作流元数据与对外交付，并让 Agent 按需加载上下文。

## 核心特性

1. **v2 双常驻分支与纯净发布**：以 `rtree-workflow` 作为全量研发主线（跟踪项目本体、根 `AGENTS.md` 与 `.rtree/`），以 `repo-publish` 作为面向 B/C 端的纯净发布分支（映射远端 `main`）。通过 `rtree_publish` 免切分支从研发提交或授权热修源过滤生成纯净发布树与纯净提交历史（禁止直接合入研发历史），并成对打 `vX.Y.Z` 与 `release-base/vX.Y.Z` 保留完整追溯链。
2. **双钩子防误推防线**：启用 `pre-merge-commit` 阻止研发历史直接合入 `repo-publish`；启用 `pre-push` 校验待推送分支、所有轻量与附注 Tag 解引用提交及引入历史，拦截向 `main`/`master`/`release*` 或对外/客户远端推送含工作流元数据的提交与时间线 Tag。本地钩子不替代远端分支保护。
3. **非公开资产与运行态收口**。内部调研、内部维护说明、内部 Issue 等非公开资产必须且只能放 [.rtree/.scratch/](<.rtree/.scratch/>)。正式状态和 ADR 等仍走各自规范路径。
4. **渐进式上下文加载**：从 [AGENTS.md](<AGENTS.md>)（母库上限 85 行）进入 [STATE.md](<.rtree/STATE.md>)（90 行）或 [DECISION.md](<.rtree/DECISION.md>)（100 行），再按需查 [.state-files/](<.rtree/.state-files/>) 和 [.decisions-files/](<.rtree/.decisions-files/>)。

## 标准目录结构

```text
<Git 项目根目录>/
├── README.md                  # 产品说明
├── AGENTS.md                  # Agent 入口地图
├── <项目本体原有文件和目录>      # file-repo.，平铺根目录
└── .rtree/
    ├── OVERVIEW.md            # 研发全景与工作流规范
    ├── CONTEXT.md             # 领域术语
    ├── STATE.md               # 当前状态与任务热索引
    ├── DECISION.md            # 架构决策热索引
    ├── .state-files/          # 阶段与任务详档
    │   └── MNN-<阶段>/
    │       ├── _stage.md      # 阶段说明
    │       └── NN-<任务>.md   # 任务范围、进度与验收证据
    ├── .decisions-files/      # 决策详档
    │   └── NNNN-<决策>.md
    └── .scratch/              # 调研草稿与本地临时区
        ├── .gitignore         # 忽略 .tmp/、*.log、*.dump、*.zip、*.env
        └── .gitkeep
```

| 文件或目录 | 作用 |
| --- | --- |
| [README.md](<README.md>) | 面向外部使用者的产品说明和快速入口。 |
| [AGENTS.md](<AGENTS.md>) | 告诉 Agent 去哪里读、Git 分支与发布门禁，以及常用工程命令。母库上限 85 行。 |
| [OVERVIEW.md](<.rtree/OVERVIEW.md>) | 面向研发的架构与最小会话闭环。 |
| [CONTEXT.md](<.rtree/CONTEXT.md>) | 对齐团队和 Agent 的领域用语。 |
| [STATE.md](<.rtree/STATE.md>) 与 [.state-files/](<.rtree/.state-files/>) | 先看当前状态，再按任务查范围、进度与证据。母库状态页上限 90 行。 |
| [DECISION.md](<.rtree/DECISION.md>) 与 [.decisions-files/](<.rtree/.decisions-files/>) | 先查已定方向，再看理由、取舍与回退基线。母库决策页上限 100 行。 |
| [.scratch/](<.rtree/.scratch/>) | 非公开资产的唯一存放位置。纯文本经敏感信息检查后可跟踪，临时输出放 `.tmp/`。 |

## CLI 与 MCP 工具

安装包后提供 `rtree-workflow` CLI 与本地 stdio MCP 服务（`python -m rtree_workflow mcp` 或 `rtree-mcp`）：

| CLI 子命令 | 对应 MCP 工具 | 职责 |
| --- | --- | --- |
| `inspect` | `rtree_inspect` | 只读探测目标目录三态、既有规则与双常驻分支状态。 |
| `plan` | `rtree_plan` | 只读预览 v2 初始化或接管提案，生成指纹与迁移清单。 |
| `apply` | `rtree_apply` | 按已确认提案创建双常驻分支、安装钩子、迁移规则并渲染骨架。 |
| `validate` | `rtree_validate` | 只读校验工作区卫生、分支拓扑、发布策略、钩子、模板指纹和文档门禁。 |
| `upgrade` | `rtree_upgrade` | 预览或升级受管钩子、清单与模板资产，可选迁移根入口。 |
| `snapshot` | `rtree_snapshot` | 兼容入口：免切分支或按当前研发分支提交元数据快照（不作发布用途）。 |
| `publish` | `rtree_publish` | 免切分支从研发主线或授权热修源生成 `repo-publish` 纯净提交与成对版本 Tag。 |
| `archive-branch` | `rtree_archive_branch` | 经人工确认后，在合回提交打 `archive/<branch>` Tag 并原子删除本地短期分支。 |
| `mcp` | — | 启动只使用标准输入输出的本地 MCP 服务。 |

## 快速开始

1. 本地安装：`python -m pip install -e .`，或参考 [MCP 配置示例](<mcp-config.example.json>) 与 [rtree-init Skill](<skills/rtree-init/SKILL.md>) 接入客户端。
2. 对目标项目执行 `rtree-workflow inspect <path>` → `plan <path>` → `apply <path> --confirmed --expected-fingerprint <fp>` → `validate <path>`，完成 v2 双常驻分支初始化或既有仓库接管（模板见 [templates/](<templates/>)）。
3. 日常研发在从 `rtree-workflow` 切出的短期分支推进，合回确认后用 `archive-branch` 归档；对外交付使用 `publish` 生成纯净发布提交，禁止直接向客户远端执行 `git push --tags`。

## 已接管项目升级与发布预演

用同一个目标仓库绝对路径替换下列 `path`。先更新客户端连接的 rtree-workflow 服务，再处理项目。

1. 调 `rtree_validate(path)` 记录升级前问题。校验只报告问题，旧版钩子、清单或入口可能需要升级。
2. 调 `rtree_upgrade(path, dry_run=true, upgrade_root_agents=true)`，审阅将安装或刷新的双钩子、清单与根入口变更，取得维护者确认。存量规则冲突交给维护者处理。
3. 用 `rtree_upgrade(path, dry_run=false, upgrade_root_agents=true)` 应用预览。由这一步安装或刷新 `pre-merge-commit` 与 `pre-push`，核对返回结果。
4. 在目标项目的 `.rtree/.manifest.json` 配置项目策略，保留其他清单字段。`template_version` 为 `2.1.0`，`git_model` 为 `v2`。`publish_policy.deny_paths` 必填，默认示例 `docs/zh/**` 可按项目替换。`allow_paths` 可省略，配置后只有命中允许列表且未被拒绝规则拦截的路径才能通过审计。用 `workspace_hygiene.forbidden_root_entries` 补充禁用根条目，并在 `workspace_hygiene.registered_root_entries` 登记项目确需的根条目。根 `.scratch/`、`.state-files/`、`.decisions-files/` 等内置硬禁目录始终报错，未登记的运行态残留也报错。诊断、沙箱和缓存只放 `.rtree/.scratch/.tmp/`、隔离 worktree 或仓库外，任务结束时清理。
5. 再调 `rtree_validate(path)`，通过后将核准的项目变更提交到研发来源。每次发布前调 `rtree_publish(path, dry_run=true)`，按实际发版需要传入现有的 `source`、`version` 或上游参数。核对来源提交、完整发布树路径清单、违规、文件数、增删改、父提交以及拟发布 Tag。审阅允许路径内的正文，路径策略无法判定任意文本是否私密。
6. 依据当次预演取得正式发布审批后，以相同参数改用 `dry_run=false`。输入、来源或发布基线变化时重新预演与审批。显式推送对外分支和经批准的版本 Tag。

本地钩子用于防误操作。公开远端启用分支和 Tag 保护，使用 PR 之外的可信策略和固定版本审计器，将结果设为 required checks。配置示例见 `examples/ci/`。

若 `main` 或版本 Tag 已误发，暂停推进公开引用，记录受影响的提交，由有权限的维护者决定回滚、下架或撤销凭据。删除路径或回滚只清理当前树，删除 Tag 只移除引用，历史对象和已传播副本仍可能存在。涉及历史的处置须单独批准，禁止擅自改写历史或强推。

### 旧公开历史阻塞修复发布

1. 更新 rtree-workflow 和正在运行的 MCP 服务。若项目已使用模板 `2.1.0`，但旧 `repo-publish` 历史含后来被项目策略禁止的路径，也需要再次调用 `rtree_upgrade(path, dry_run=true, upgrade_root_agents=true)`。
2. 若预览提出 `publish_policy.history_baseline`，把返回的完整提交 OID 与已核实的旧公开尖端比对。确认后以相同参数改用 `dry_run=false`，核对受管钩子与清单，把已批准的清单提交到 `rtree-workflow`。基线固定，后续升级不得随着公开分支移动。
3. 在研发来源中清理违例路径并提交。若校验只提示旧公开尖端待修，执行新的 `rtree_publish(path, version="vX.Y.Z", dry_run=true)`，审核树和历史门禁。批准后生成新的修复发布，再复验 `rtree_validate(path)` 和 `rtree_sync_check(path)`。公开候选树、新增公开历史及基线后已删除的违规仍受项目路径策略约束。工作流元数据禁令始终覆盖完整公开历史。
4. 推送前更新受信 CI 的审计器版本和 PR 之外的策略 JSON，将同一固定 OID 写入 `publish_policy.history_baseline` 并核对 required checks。经批准后显式推送修复后的 `repo-publish:main` 和新版本 Tag。保留原有历史与已有 Tag。

本仓库是规范母库，自身遵循 v2 双常驻分支。`rtree-workflow` 保存全量研发与工作流元数据并作为私有备份，`repo-publish` 通过纯净分支对外交付并映射远端 `main`。
