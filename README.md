# rtree-workflow

**rtree-workflow** 是一套专为 AI Agent 树状编排（R-Tree Orchestration）和 Git 项目设计的确定性研发工作流引擎。它让团队用阶段、可验收的叶子任务和决策记录跨会话协作，通过双常驻分支与纯净发布树隔离工作流元数据与对外交付，并让 Agent 按需加载上下文。

## 核心特性

1. **v2 双常驻分支与纯净发布**：以 `rtree-workflow` 作为全量研发主线（跟踪项目本体、根 `AGENTS.md` 与 `.rtree/`），以 `repo-publish` 作为面向 B/C 端的纯净发布分支（映射远端 `main`）。通过 `rtree_publish` 免切分支从研发提交或授权热修源过滤生成纯净发布树与纯净提交历史（禁止直接合入研发历史），并成对打 `vX.Y.Z` 与 `release-base/vX.Y.Z` 保留完整追溯链。
2. **双钩子防误推防线**：启用 `pre-merge-commit` 阻止研发历史直接合入 `repo-publish`；启用 `pre-push` 校验待推送分支、所有轻量与附注 Tag 解引用提交及引入历史，拦截向 `main`/`master`/`release*` 或对外/客户远端推送含工作流元数据的提交与时间线 Tag。本地钩子不替代远端分支保护。
3. **根目录极简与可控草稿跟踪**：客户查产品说明，研发与 Agent 查 [OVERVIEW.md](<.rtree/OVERVIEW.md>)；根目录只保留一个 Agent 入口，工作流元数据集中在 [.rtree/](<.rtree/>)，项目本体无需迁移。`.rtree/.scratch/` 支持跟踪纯文本调研笔记，并通过 [.scratch/.gitignore](<templates/.rtree/.scratch/.gitignore>) 忽略 `.tmp/`、`*.log`、`*.dump`、`*.zip` 和 `*.env`。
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
| [.scratch/](<.rtree/.scratch/>) | 调研笔记与临时分析区；纯文本草稿可跟踪，大日志与敏感文件由 `.gitignore` 忽略。 |

## CLI 与 MCP 工具

安装包后提供 `rtree-workflow` CLI 与本地 stdio MCP 服务（`python -m rtree_workflow mcp` 或 `rtree-mcp`）：

| CLI 子命令 | 对应 MCP 工具 | 职责 |
| --- | --- | --- |
| `inspect` | `rtree_inspect` | 只读探测目标目录三态、既有规则与双常驻分支状态。 |
| `plan` | `rtree_plan` | 只读预览 v2 初始化或接管提案，生成指纹与迁移清单。 |
| `apply` | `rtree_apply` | 按已确认提案创建双常驻分支、安装钩子、迁移规则并渲染骨架。 |
| `validate` | `rtree_validate` | 只读校验分支拓扑、纯净发布历史、钩子、模板指纹、断链与行数门禁。 |
| `upgrade` | `rtree_upgrade` | 无损预览或升级受管钩子、`.scratch/.gitignore` 与模板指纹清单。 |
| `snapshot` | `rtree_snapshot` | 兼容入口：免切分支或按当前研发分支提交元数据快照（不作发布用途）。 |
| `publish` | `rtree_publish` | 免切分支从研发主线或授权热修源生成 `repo-publish` 纯净提交与成对版本 Tag。 |
| `archive-branch` | `rtree_archive_branch` | 经人工确认后，在合回提交打 `archive/<branch>` Tag 并原子删除本地短期分支。 |
| `mcp` | — | 启动只使用标准输入输出的本地 MCP 服务。 |

## 快速开始

1. 本地安装：`python -m pip install -e .`，或参考 [MCP 配置示例](<mcp-config.example.json>) 与 [rtree-init Skill](<skills/rtree-init/SKILL.md>) 接入客户端。
2. 对目标项目执行 `rtree-workflow inspect <path>` → `plan <path>` → `apply <path> --confirmed --expected-fingerprint <fp>` → `validate <path>`，完成 v2 双常驻分支初始化或既有仓库接管（模板见 [templates/](<templates/>)）。
3. 日常研发在从 `rtree-workflow` 切出的短期分支推进，合回确认后用 `archive-branch` 归档；对外交付使用 `publish` 生成纯净发布提交，禁止直接向客户远端执行 `git push --tags`。

本仓库是规范母库，自身遵循 v2 双常驻分支：`rtree-workflow` 保存全量研发与工作流元数据并作为私有备份，`repo-publish` 通过纯净分支对外交付并映射远端 `main`。
