# rtree-workflow

**rtree-workflow** 是一套专为 AI Agent 树状编排（R-Tree Orchestration）和 Git 项目设计的研发工作流。它让团队用阶段、可验收的叶子任务和决策记录跨会话协作，同时让客户主线保持干净，让 Agent 按需加载上下文。

## 核心特性

1. **B/C 端客户仓库零污染**：只在独立 `workflow` 分支跟踪工作流元数据及其历史，启用 `pre-merge-commit` 和 `pre-push` 硬拦截，防止元数据进入客户主线或客户远端。本地钩子不是权限边界；共享项目还应配置远端分支保护与服务端路径校验。详见 [Git 隔离说明](<.rtree/OVERVIEW.md#git-客户主线隔离>)。
2. **根目录极简**：客户查产品说明，研发与 Agent 查 [OVERVIEW.md](<.rtree/OVERVIEW.md>)；根目录只保留一个 Agent 入口，工作流元数据集中在 [.rtree/](<.rtree/>)，项目本体无需迁移。
3. **渐进式上下文加载**：从 [AGENTS.md](<AGENTS.md>)（母库上限 85 行）进入 [STATE.md](<.rtree/STATE.md>)（90 行）或 [DECISION.md](<.rtree/DECISION.md>)（100 行），再按需查 [.state-files/](<.rtree/.state-files/>) 和 [.decisions-files/](<.rtree/.decisions-files/>)。临时调查和分析留在 [.scratch/](<.rtree/.scratch/>)，提炼结论后清理，不进入提交。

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
    └── .scratch/              # 本地临时区
        └── .gitkeep
```

| 文件或目录 | 作用 |
| --- | --- |
| [README.md](<README.md>) | 面向外部使用者的产品说明和快速入口。 |
| [AGENTS.md](<AGENTS.md>) | 告诉 Agent 去哪里读、如何分工，以及必须遵守哪些约束。母库目标不超过 85 行。 |
| [OVERVIEW.md](<.rtree/OVERVIEW.md>) | 面向研发的架构、Git 隔离规则与最小会话闭环。 |
| [CONTEXT.md](<.rtree/CONTEXT.md>) | 对齐团队和 Agent 的领域用语。 |
| [STATE.md](<.rtree/STATE.md>) 与 [.state-files/](<.rtree/.state-files/>) | 先看当前状态，再按任务查范围、进度与证据。母库状态页不超过 90 行。 |
| [DECISION.md](<.rtree/DECISION.md>) 与 [.decisions-files/](<.rtree/.decisions-files/>) | 先查已定方向，再看理由、取舍与回退基线。 |
| [.scratch/](<.rtree/.scratch/>) | 临时草稿、诊断输出与中间分析；只允许跟踪占位文件。 |

## 快速预览

1. 按 [AGENTS.md](<AGENTS.md>) → [STATE.md](<.rtree/STATE.md>) 走一遍会话恢复；若需解释某项架构选择，再由 [DECISION.md](<.rtree/DECISION.md>) 打开对应 ADR。
2. 将工作流用于产品项目时，从 [templates/](<templates/>) 选择模板，按 [Git 隔离说明](<.rtree/OVERVIEW.md#git-客户主线隔离>) 配置 `workflow` 分支和两个钩子。目标项目的 [Agent 入口模板](<templates/root/AGENTS.md.tpl>) 保留上下文路由、Git 隔离规则、工程命令和会话收尾门禁；R-Tree 核心协作规则由 DSH Agent 预设统一承载，不在模板中重复。一键初始化 CLI 尚未开发，需待 M01 通过用户验收。

本仓库是规范母库，公开跟踪入口和 [.rtree/](<.rtree/>) 作为活体样板。目标客户仓库仅在独立 `workflow` 分支跟踪工作流元数据，不照搬母库的 Git 跟踪策略。
