# rtree-workflow 决策索引

这里登记已经拍板的架构方向。查原因、约束和回退基线时打开对应 ADR；当前进度见 [STATE.md](<STATE.md>)。索引不超过 100 行。

| 编号 | 状态 | 选定 | 放弃 |
| --- | --- | --- | --- |
| [ADR-0001](<.decisions-files/0001-git-client-zero-pollution-strategy.md>)：Git 客户主线隔离与工作流历史 | 已被 ADR-0005 取代（Superseded） | 仅在独立 `rtree-workflow` 分支跟踪工作流元数据，启用 `pre-merge-commit` 与 `pre-push` 硬拦截，并核查远端保护。 | 将工作流元数据直接提交进 `main` 等客户主线；其余备选见 ADR。 |
| [ADR-0002](<.decisions-files/0002-directory-naming-and-audience-split.md>)：目录收口与说明文档受众分离 | 已接受 | [README.md](<../README.md>) 面向客户，[OVERVIEW.md](<OVERVIEW.md>) 面向研发；[.state-files/](<.state-files/>) 与 [.decisions-files/](<.decisions-files/>) 成对命名，`file-repo.` 平铺根目录。 | 多个隐藏目录散落根目录；用 `.项目本体/` 包裹产品文件。 |
| [ADR-0003](<.decisions-files/0003-layered-canvas-navigation-design.md>)：单页宽屏五分区画布 | 已废弃（Deprecated） | 单页宽屏 5 分区自由拖拽画布；仅用默认图层、顶部横幅和留白通道，移除多页与锁定背板造成的卡死、拖拽障碍。 | 专题页与点击跳转、锁定区域背板，以及密集紧凑单页。 |
| [ADR-0004](<.decisions-files/0004-m02-mcp-hybrid-architecture.md>)：M02 混合初始化架构 | 已接受（Accepted）；由 ADR-0013 修订 | Python 确定性核心、本地 stdio MCP 与薄 Skill；既有项目先确认提案再接管，按模板指纹安全升级。 | 纯 Skill、纯外部 CLI、单黑盒 MCP、DSH 专属插件优先。 |
| [ADR-0005](<.decisions-files/0005-v2-branch-and-publish-model.md>)：v2 Git 分支与纯净发布架构 | 已采纳 / 已落地（Accepted & Implemented）；由 ADR-0013 修订 | `rtree-workflow` 全量研发，`repo-publish` 过滤发布；以归档 Tag 和版本基线 Tag 保留研发时间线。 | v1 纯净 `main` 加独立快照；全量 `main`、发布线和快照线三常驻。 |
| [ADR-0006](<.decisions-files/0006-continuous-sync-gates-and-diff-check.md>)：持续同步门禁、校验增强与差异诊断 | 已被 ADR-0013 取代（Superseded） | 同步门禁内聚入口模板；增强 `rtree_validate` 状态/ADR 双向核对；新增只读 `rtree_sync_check`；MCP `initialize.instructions` 与全部工具描述符严格 `<150 tokens`。 | 仅依赖 Persona 弱提示；缺少主代理受限工具下的只读诊断；放宽描述符长度。 |
| [ADR-0007](<.decisions-files/0007-publication-policy-and-hygiene.md>)：非公开资产、工作区卫生与纯净发布策略 | 已接受（Accepted），M05 已落地；由 ADR-0013 修订 | 非公开资产收口 `.rtree/.scratch/`，采用项目路径策略、完整树发布预演和可信远端审计。 | 仅过滤工作流元数据，或依赖本地钩子和路径命中判断正文是否公开。 |
| [ADR-0008](<.decisions-files/0008-public-history-baseline.md>)：公开历史基线 | 已接受，M06 已实现并通过定向与全量验收 | 固定旧公开尖端 OID，保留已有历史，按路径策略审计新发布和基线后的公开历史。 | 每次升级移动历史边界，或放宽工作流元数据禁令。 |
| [ADR-0009](<.decisions-files/0009-abandoned-branch-archive.md>)：未合并废弃分支归档 | 已接受（Accepted），M07 已落地；由 ADR-0013 修订 | 预览并确认计划后，以私有附注 Tag 和原子引用事务保留废弃尖端。 | 直接删除仍有未合入提交的分支，或将废弃分支并入研发主线。 |
| [ADR-0010](<.decisions-files/0010-context-lifecycle-and-continuity.md>)：研发上下文生命周期与跨会话续接 | 已接受（Accepted），M11 已落实到母库规范、模板与契约测试 | 压缩不自动等于任务重启；按事件矩阵取最小动作与失效范围，摘要只留执行位置与证据索引，持久事实写回 `.rtree/` 详档与 ADR。 | 200K 出站保护；压缩经济性统计；改 Python 引擎与 MCP 接口；常驻状态文件；强制 YAML 校验；把摘要当事实库。 |
| [ADR-0011](<.decisions-files/0011-codegraph-mcp-integration.md>)：CodeGraph MCP 标准接入 | 已被 ADR-0013 取代（Superseded） | 在 rtree 规范与 MCP 示例中提供 CodeGraph 接入；默认只暴露 explore，索引不进入纯净发布，不改 Python MCP 实现。 | 将图谱数据库纳入共享资产，或把 CodeGraph 实现嵌入 Python MCP 服务。 |
| [ADR-0012](<.decisions-files/0012-custom-publish-message.md>)：自定义纯净发布提交消息与预演线索 | 已接受（Accepted）；由 ADR-0013 修订 | 正式发布必填语义化 `message`；预演可省并返回 `pending_commits` 与 `message_warnings`；自动附 `Rtree-Source` Trailer；字节预算保持 `<150`，标点正则上限微调至 `180`。 | 沿用默认占位标题；引擎自动拼接内部提交消息；删减 Schema 类型凑计数；卫生检查硬拦截。 |
| [ADR-0013](<.decisions-files/0013-v3-architecture-and-oss-rebuild.md>)：v3.0.0 架构精简、CLI 优先与开源通用化重构 | 已采纳并落地（Accepted & Implemented）；取代 ADR-0006、ADR-0011，修订 ADR-0004/0005/0007/0009/0012 | CLI 优先 + 4 工具自解释英文 MCP；两分支极简发布与一键 `rtree push`；本地防手滑跨平台钩子（删企业 CI）；反转根目录卫生与迁移/豁免协商；`AGENTS.md` 块级剥离与公开树 404 门禁；彻底去 DSH/CodeGraph 捆绑、单一英文 Skill 与多宿主安装器、MIT 协议与双语模板。 | 拆无 Git Lite 档位；彻底删除 MCP；MCP `path` 默认 `cwd`；保留企业 CI 审计；继续正则猜语言命令；M14 直接顺手改本机其余 9 个 v2 仓库。 |

方向变更时新增 ADR；若替代已有方向，在此标注替代关系，并保留原决策以供追溯。基线只引用已核验的 Git 提交。
