<!-- rtree-begin -->
# {{PROJECT_NAME}} · AI Agent 入口

本文件是目标仓库中 AI Coding Agent 的受管入口；面向客户的产品说明见 `README.md`。公开发布时会自动剥离 rtree-begin 到 rtree-end 标记之间的受管块，标记之外的用户自有正文原样保留、不受行数限制。

主代理推进任务前必须主动加载 `rtree-workflow` Skill（未安装时仅为当前宿主运行 `rtree install-skills --target <claude|cursor|codex|gemini>`），并遵循其持续同步与收尾核验门禁。

## 1. 渐进式上下文路由

任务启动、恢复或切换前先读当前进度，其余按任务需要逐层打开；每次从 [.rtree/STATE.md](.rtree/STATE.md) 进入。

| 何时读取 | 入口 |
| --- | --- |
| 任务启动、恢复或切换前 | [.rtree/STATE.md](.rtree/STATE.md) |
| 同任务续接或跨会话交接 | 按 `rtree-workflow` Skill 判断最小补读范围；先运行 `git status` 核对现场，无法定位任务时从 [STATE.md](.rtree/STATE.md) 恢复。 |
| 首次接手或任务跨模块 | [.rtree/OVERVIEW.md](.rtree/OVERVIEW.md) |
| 术语或实体边界有歧义 | [.rtree/CONTEXT.md](.rtree/CONTEXT.md) |
| 方向或边界取舍前 | [.rtree/DECISION.md](.rtree/DECISION.md) 与相关 ADR |
| 阶段任务树与功能详档 | 按需读 [.rtree/.state-files/](.rtree/.state-files/) |
| 选型和决策动机 | 按需读 [.rtree/.decisions-files/](.rtree/.decisions-files/) |
| 内部调研、内部维护说明、内部 Issue 等非公开资产 | 只放 [.rtree/.scratch/](.rtree/.scratch/)；正式状态和 ADR 仍走各自规范路径。 |

### Do NOT load

- 默认不要加载 `.rtree/.state-files/` 全部历史，只打开当前阶段与正在处理的功能详档。
- 不要加载 `.rtree/.decisions-files/` 中无关的 ADR，只读当前任务引用或方向变更需要的决策。
- 除非任务明确涉及，不要加载 `.rtree/.scratch/` 草稿与日志。
- 除追溯历史外，不要加载 `STATE.md` / `DECISION.md` 中已归档或被取代的旧阶段与历史决策。

## 2. Git 分支与纯净发布

- `rtree-workflow` 为全量研发主线，跟踪项目本体、本 `AGENTS.md` 与 `.rtree/`。纯净发布分支（新仓默认 `main`，接管仓复用原 `main`/`master` 并记入 `publish_branch`）只含公开产品树并映射公开远端。
- `feat/*`、`fix/*`、`refactor/*` 从 `rtree-workflow` 切出；并行期只更新各自的 `.rtree/.state-files/` 详档，由合回 `rtree-workflow` 后的统筹环节同步 `STATE.md`。
- 严禁将 `rtree-workflow` 合入发布分支或对外 `main`。用户审查并确认发版后先运行 `rtree publish --dry-run --json` 预演；除非本仓 `.rtree/.manifest.json` 已开启 `publish_auto_push: true` 且预演 0 违规，否则停下请求二次确认后再执行 `rtree publish` 与 `rtree push <remote>`。永远不要执行 `git push --tags` 或 `--force`。
- 分支收尾统一使用 `rtree branch close`：合回后用 `--mode merged`；废弃先用 `--mode abandoned --reason "..." --dry-run` 预览，确认后加 `--yes` 执行，并在详档将状态标为 `[-]` 与原因。
- 保持本地 `pre-push`、`pre-merge-commit` 钩子启用；钩子用于防误操作，真正的边界仍由远端分支与 Tag 保护承担。
- 运行态缓存只放 `.rtree/.scratch/.tmp/` 或仓库外，并在收尾时清理。

## 3. 常用工程命令

读完项目构建文件后，把下列 `TBD` 替换为经证实的命令，禁止凭猜测填写。

| 用途 | 命令 |
| --- | --- |
| 构建 | `TBD` |
| 测试 | `TBD` |
| 代码检查 | `TBD` |
| 工作流校验 | `rtree validate` |
| 反向审计与修剪排查 | `rtree audit` |
| 纯净发布预演 / 发布 | `rtree publish --dry-run` / `rtree publish -m "<subject>" -m "- <change>"` |
| 安全推送（先征得用户同意） | `rtree push <remote>` |
| 分支收尾 | `rtree branch close <branch> --mode merged` 或 `--mode abandoned --reason "..."` |

## 4. 持续同步与提交门禁（Definition of Done）

遵循 `rtree-workflow` Skill：仅在状态转折（开工、阻塞、完成、取消）时更新 `.state-files/` 详档，提交前运行 `rtree validate`，里程碑完成或修完非平凡坑点后运行 `rtree audit`。软行数建议：本受管块 `<=85`、`STATE.md` `<=120`、`DECISION.md` `<=100`（仅告警，非硬错误）。合回 `rtree-workflow` 或跨会话交接时同步 `STATE.md`；一行琐碎修复无需硬改 `.rtree/`。85 行建议仅约束受管块，标记外的用户自有正文不受限制。
<!-- rtree-end -->
