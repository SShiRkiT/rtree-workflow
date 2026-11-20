# 仓库协作入口

这里是 rtree-workflow 规范母库。先读 [STATE.md](<.rtree/STATE.md>) 找到当前焦点、阻塞和下一步；只沿任务需要的路径继续阅读，不默认加载全部详档。

## 一、渐进式上下文路由

| 需要知道 | 到这里读 | 何时读 |
| --- | --- | --- |
| 当前阶段、任务、验收与阻塞 | [STATE.md](<.rtree/STATE.md>) | 每次恢复会话先读 |
| 项目全景、约束与最小流程 | [OVERVIEW.md](<.rtree/OVERVIEW.md>) | 首次接手或变更跨模块规则时 |
| 项目术语及其边界 | [CONTEXT.md](<.rtree/CONTEXT.md>) | 术语有歧义或新增领域概念时 |
| 已拍板的架构方向 | [DECISION.md](<.rtree/DECISION.md>) | 拟改方向、目录或隔离边界时 |
| 阶段范围、叶子任务与验收证据 | [.state-files/](<.rtree/.state-files/>) | 根据状态索引按需定位 |
| 决策动机、取舍、回退基线 | [.decisions-files/](<.rtree/.decisions-files/>) | 根据 ADR 索引按编号打开 |
| 临时推演、日志和中间产物 | [.scratch/](<.rtree/.scratch/>) | 有临时调查才用，不提交草稿 |
| 项目专属规范与 Skill | [`.rtree/.misc/`](.rtree/.misc/)（可选），例如 `.rtree/.misc/.skill/` | 项目专属流程触发时按需读取 |

## 二、Git 客户主线隔离

- **规范母库例外**：公开展示并跟踪本入口和 [.rtree/](<.rtree/>)，不将本仓库的提交策略直接套给客户产品项目。
- **独立 `rtree-workflow` 分支 + 双钩子硬拦截**：只在 `rtree-workflow` 跟踪 `/AGENTS.md` 与 `/.rtree/` 下的工作流元数据；启用 `pre-merge-commit` 和 `pre-push`，在钩子覆盖范围内阻止元数据合入客户主线或推送到客户远端。
- 本地钩子不是权限边界。检查暂存区、推送目的地和提交范围；团队环境同时启用远端分支保护与路径校验。若客户历史已包含工作流文件，停手核实，不擅自重写历史。
