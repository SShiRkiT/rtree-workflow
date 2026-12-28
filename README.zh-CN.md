# rtree-workflow

[English](README.md) · [MIT 开源协议](LICENSE)

**把 AI 的规划、状态树与架构决策留在研发分支自由生长；把绝对干净的代码树交付给对外 `main`。**

`rtree-workflow`（v3 版本，CLI 优先，除 Python 3.10+ 外无第三方运行依赖）一方面为 AI Coding Agent 提供结构化的 `.rtree/` 记忆库（研发进度、领域术语、任务树、架构决策 ADR），另一方面用确定性的本地 Git 门禁防止工作流元数据被误推送到公开仓库。

```text
  开发者 + AI Coding Agent                            公开远端（GitHub 等）
  ┌───────────────────────────────────────────┐       ┌──────────────────────────┐
  │ 分支：rtree-workflow（默认所在分支）       │       │ 分支：main               │
  │                                           │       │                          │
  │  .rtree/  进度 · 任务详档 · ADR · 术语表  │       │  src/ · tests/ · docs/   │
  │  AGENTS.md（含受管 <!-- rtree-begin -->   │       │  LICENSE · README.md     │
  │           ... <!-- rtree-end --> 片段）   │       │  AGENTS.md（仅当用户在   │
  │  src/ · tests/ · docs/                    │       │  受管块外写有内容时保留）│
  └───────────────────┬───────────────────────┘       └────────────▲─────────────┘
                      │                                            │
                      │ 1. rtree validate (校验)                     │
                      │ 2. git commit (提交研发与状态)               │
                      │ 3. rtree publish --dry-run (预览公开树)      │
                      │ 4. rtree publish -m "feat: ..."              │
                      │    (纯净发布, 自动附 Rtree-Source)           │
                      │    剥离 .rtree/ 与受管块、检查策略和死链，   │
                      │    在 main 上生成干净提交                    │
                      │ 5. rtree push origin（显式分支引用，         │
                      └──────────────────────────────────────────────┘
                                           绝不使用 --tags）

  本地双钩子兜底（由 `rtree setup` 自动安装）：
    pre-push           拦截向未登记的公开远端推送 .rtree/、带受管块的 AGENTS.md、
                       内部归档标签及 deny_paths 中的路径
    pre-merge-commit   拦截把 rtree-workflow（或含 .rtree/ 的暂存内容）合入 main
```

## 用 AI Agent 一键安装

在你的项目仓库目录里，把下面这段提示词直接粘贴给 Claude Code、Cursor、Codex、Gemini CLI 或任意具备终端能力的 AI Agent：

```text
You are setting up rtree-workflow in this repository. Follow these steps carefully:

1. Install the CLI (requires Python >= 3.10 and Git):
   - Prefer `uv tool install rtree-workflow`, otherwise `pip install rtree-workflow`
     (use `pipx install rtree-workflow` if pip is externally managed).
   - Verify with `rtree --help`.
2. Install the rtree-workflow skill for your host agent:
   - Run `rtree install-skills --target all` (or `--target claude|cursor|codex|gemini`
     for your specific host; use `--project .` if skills should live in this repo,
     or `--dir <skills_root>` for a custom host directory).
   - Read the installed `rtree-workflow` SKILL.md and follow it from now on.
3. Initialize or adopt the repo with rtree:
   - Run `rtree setup . --lang en` (use `--lang zh` if this project's docs are Chinese).
   - First run `rtree setup . --dry-run` if you want to preview file changes.
   - If it exits with code 2 or reports `needs_decision: true` for existing root
     directories (.scratch, .state-files, .decisions-files, .misc, .tmp), ASK ME
     whether to `migrate` each one into `.rtree/<name>` or `exempt` it in place, then
     rerun with `--migrate-root <name>` or `--exempt-root <name>` (repeat per name).
4. Understand the codebase and fill in the workflow files (never overwrite my text):
   - In `AGENTS.md`, only edit inside the `<!-- rtree-begin -->` ... `<!-- rtree-end -->`
     block: read package.json / pyproject.toml / Cargo.toml / Makefile / CI configs
     and replace the `TBD` build, test, and lint commands with verified commands.
     Keep `AGENTS.md` <= 85 lines and keep its `Do NOT load` section.
   - Fill `.rtree/OVERVIEW.md` (module map & boundaries) and `.rtree/CONTEXT.md`
     (domain terms). Keep `DECISION.md` and its ADR files consistent.
   - Record the real current work in `.rtree/STATE.md` (<= 120 lines) and matching
     stage/leaf specs under `.rtree/.state-files/`, using ONLY explicit status
     markers `[x]` (done), `[>]` (in progress), `[ ]` (todo), `[-]` (cancelled).
     The status in `STATE.md` and in each detail file must match.
5. Verify and commit:
   - Run `rtree validate` and fix every reported error until it passes.
   - Ensure public docs such as `README.md` do NOT contain Markdown links to `.rtree/`
     or to the rtree-managed block of `AGENTS.md`.
   - Make sure you are on branch `rtree-workflow`, then run `git add -A` and commit
     the setup changes (`chore: adopt rtree-workflow`).
   - Do NOT push anything to remotes without asking me first.
```

## 3 分钟手动快速入门

### 1. 安装

```sh
pip install rtree-workflow
# 或者使用 uv：
uv tool install rtree-workflow
# 或者在本地源码目录开发安装：
pip install -e .
```

要求 Python >= 3.10。安装后会提供 `rtree` 主命令（以及兼容别名 `rtree-workflow` 和 MCP 专用入口 `rtree-mcp`）。

### 2. 初始化新项目或接管已有仓库

```sh
cd /path/to/your/project
rtree setup .                  # 默认生成英文 .rtree/ 与 AGENTS.md 模板
# 中文项目使用：
rtree setup . --lang zh
```

`rtree setup` 会做什么：

- **只维护两条常驻分支：** `rtree-workflow`（研发主线，跟踪 `.rtree/` 与 `AGENTS.md`）和发布分支（新仓默认 `main`，接管旧仓直接复用已有的 `main` 或 `master` 并记入 `publish_branch`）。工作区干净时会自动切换到 `rtree-workflow`。
- **绝不覆盖你的原有文档与规则：** 已存在的 `.rtree/` 文件以及 `AGENTS.md` 中位于 `<!-- rtree-begin -->` / `<!-- rtree-end -->` 之外的内容全部原样保留，也不会搬动 `CLAUDE.md`、`.cursorrules`、`GEMINI.md` 等外部规则文件。
- **安装跨平台双钩子**（`pre-push` 与 `pre-merge-commit`，标准 POSIX `sh` 脚本，兼容 macOS、Linux、Windows Git Bash 及 `venv`/`pipx`/`uv` 环境），并把当前 Python 解释器路径写入 `git config --local rtree.python`。不想装钩子可加 `--no-hooks`（会记录在清单中并被校验器认可）。
- **接下来交给 AI 补齐内容：** 让 AI 阅读项目构建配置，填实 `AGENTS.md` 中的 `TBD` 命令并补充 `.rtree/` 各文件，最后运行 `rtree validate` 验证。

### 3. 日常研发与纯净发布循环

在 `rtree-workflow` 分支上执行（短期 `feat/*`、`fix/*` 分支从它切出、验收合回后再收尾）：

```sh
rtree validate                       # 硬错误门禁 + 温和非阻断提醒
git add -A && git commit -m "feat: ..."   # 把代码改动与同步的 .rtree/ 更新一起提交

rtree publish --dry-run              # 预览公开树路径清单、增删改、违规项与死链
rtree publish -m "feat: clean public release"   # 在 main 生成纯净提交（正文自动附 Rtree-Source 追溯行）
# 如需在发布时打版本标签：
# rtree publish -m "feat: v1.2.0 release" --version v1.2.0

rtree push origin --dry-run          # 预览实际推送的引用范围
rtree push origin                    # 只推送 <publish_branch>:<remote_branch>（以及指定的版本标签）
# 推送指定版本标签：
# rtree push origin --version v1.2.0
```

默认安全保护：

- 工作区有未提交改动时默认拒绝发布（防止漏发），确需跳过须显式传 `--allow-dirty`。
- 发布时完整剥离 `.rtree/`，并剔除 `AGENTS.md` 中的 `<!-- rtree-begin -->`...`<!-- rtree-end -->` 受管片段。
- 命中路径策略、存在公开 Markdown 死链（指向被剥离路径、被拒绝路径或缺失文件）都会直接阻断发布。
- 永远不把 `rtree-workflow` 合入 `main`；`rtree push` 永远不会执行 `--tags`。

## 全量 CLI 命令速查表

运行 `rtree --help` 或 `rtree <子命令> --help` 查看帮助。所有命令均支持 `--json`（放在全局或子命令后均可）输出纯 JSON；`rtree-workflow` 是 `rtree` 的兼容别名。`[path]` 省略时默认当前目录。

**退出码约定：** `0` 成功，`1` 失败（如校验硬错误、发布被拦），`2` 需要用户决策或确认（`setup` 的 `needs_decision`、`branch close` 的 `needs_confirmation`）。

| 命令 | 作用 | 主要参数 |
| --- | --- | --- |
| `rtree inspect [path]` | 只读体检：目录/Git 状态、分支、清单状态（`missing`/`v2_legacy`/`v3`）、钩子状态、根目录冲突项。 | `--json` |
| `rtree setup [path]` | 初始化新仓、接管旧仓、刷新钩子，或将 v2 仓无损迁移到 v3。幂等、非破坏。 | `--lang en\|zh`、`--dry-run`、`--no-hooks`、`--no-git`、`--publish-branch NAME`、`--converge-publish-branch`、`--migrate-root NAME`、`--exempt-root NAME` |
| `rtree validate [path]` | 硬错误：必备文件缺失、行数超限（`AGENTS.md` <= 85、`STATE.md` <= 120、`DECISION.md` <= 100）、断链与未替换占位符、显式 `[x]`/`[>]`/`[-]`/`[ ]` 状态与 ADR 交叉核对、大小写文件名冲突、根目录卫生、分支隔离与钩子完整性。温和提醒：未提交改动、改了代码未同步 `.rtree/`、焦点区残留已完成项、可折叠旧阶段。 | `--json` |
| `rtree publish [path]` | 无需切换分支，在 `publish_branch` 上生成干净发布提交。 | `-m, --message MSG`（正式发布必填）、`--version VER`、`--source REF`、`--upstream-commit REF`、`--strategy ff_only\|allow_clean_merge`、`--allow-dirty`、`--dry-run` |
| `rtree push [path] <remote>` | 只推送 `refs/heads/<publish_branch>:refs/heads/<remote_branch>` 以及可选的指定版本标签，绝不使用 `--tags`。 | `--version VER`、`--remote-branch NAME`、`--dry-run` |
| `rtree branch close [path]` | 关闭分支（保护 `rtree-workflow`、`publish_branch`、`main`、`master`）。`--mode merged` 验证分支尖端已合入研发主线后删除分支（加 `--keep-tag` 打 `archive/<branch>` 标签）；`--mode abandoned` 需要 `--reason`，先在 `refs/tags/archive/abandoned/<branch>/<tip_oid>` 创建附注标签留底再原子删除分支。 | `--branch NAME`、`--mode merged\|abandoned`、`--reason TEXT`、`--superseded-by REF`、`--keep-tag`、`--dry-run`、`--confirmed`、`--confirm-token TOKEN` |
| `rtree state fold [path]` | 将距最新至少 `keep_recent` 期的连续 5 个已完成 `[x]` 阶段归并为一行摘要，保留所有阶段链接，不跨越未完成或已取消阶段。 | `--keep-recent N`（默认 2）、`--dry-run` |
| `rtree install-skills` | 把内置 `rtree-workflow` Skill 安装到各主流 AI 宿主目录，按 SHA-256 幂等比对。 | `--target claude\|cursor\|codex\|gemini\|all`（可重复）、`--project PATH`、`--dir PATH`、`--dry-run` |
| `rtree mcp` | 启动本地 stdio MCP 服务（等同于 `rtree-mcp` 或 `python -m rtree_workflow mcp`）。 | — |

### 可选附加：4 工具 MCP 服务

MCP 只是**可选附加入口**。CLI 加 `rtree-workflow` Skill 才是主力使用方式，完全不依赖 MCP。只有客户端不方便执行终端命令时才建议配置 MCP。

四个工具的 `path` 参数全部必填（必须传目标项目根目录的绝对路径，绝不默认取常驻服务的工作目录）：

| MCP 工具 | 对应 CLI | 参数 |
| --- | --- | --- |
| `rtree_inspect` | `rtree inspect` | `path` |
| `rtree_validate` | `rtree validate` | `path` |
| `rtree_publish` | `rtree publish` | 必填 `path`；可选 `message`、`source`、`version`、`upstream_commit`、`strategy`、`allow_dirty`、`dry_run`（当 `dry_run=false` 时 `message` 必填） |
| `rtree_close_branch` | `rtree branch close` | 必填 `path`、`branch`、`mode`（`"merged"` 或 `"abandoned"`）；可选 `reason`、`superseded_by`、`keep_tag`、`dry_run`、`confirmed`、`confirm_token` |

`setup`、`push`、`state fold` 和 `install-skills` 刻意只放在 CLI（MCP 绝不自动向远端推送代码）。

客户端配置参考 [mcp-config.example.json](mcp-config.example.json)：

```json
{
  "mcpServers": {
    "rtree-workflow": {
      "command": "rtree-mcp"
    }
  }
}
```

也可以写成 `"command": "rtree", "args": ["mcp"]` 或 `"command": "python", "args": ["-m", "rtree_workflow", "mcp"]`。修改配置后请重启客户端使其生效。

## 配置指南

项目清单文件为 `.rtree/.manifest.json`（位于 `rtree-workflow` 分支）。修改清单后请在 `rtree-workflow` 上提交，让本地钩子和 `rtree publish` 读到同一份策略。

### 1. 排除内部文件不进入公开仓库：`publish_policy.deny_paths`

`publish_policy.deny_paths` 默认为 `[]`（除 `.rtree/` 和 `AGENTS.md` 受管片段外，不额外排除任何目录）。当数组为空时，`rtree setup` 和 `rtree publish --dry-run` 会在 `tips` 里给出一条温和提醒，提示你可以按需配置——这不是报错。

如果你在研发线跟踪内部草稿、内部设计稿或内部维护文档，不想让它们出现在对外开源仓库，可以配置：

```json
{
  "publish_policy": {
    "deny_paths": [
      "docs/internal/**",
      "notes/drafts/**"
    ]
  }
}
```

- 这些路径在 `rtree-workflow` 研发分支上正常存在和提交，但 `rtree publish` 和 `rtree push` 会拒绝任何包含这些路径的公开提交或推送，同时 `rtree publish` 也会拦截公开文档里指向它们的相对链接。
- 可选字段 `publish_policy.allow_paths` 设置后相当于白名单。路径策略只管文件路径，公开文档正文本身仍应避免写入敏感信息。

### 2. `AGENTS.md` 片段级剥离（`<!-- rtree-begin -->` / `<!-- rtree-end -->`）

- 执行 `rtree setup` 时，工作流引导段落会被包在 `<!-- rtree-begin -->` 与 `<!-- rtree-end -->` 之间。你在这两个标记**之外**写的任何内容，`setup` 和 `publish` 都不会改动或删除。
- 执行 `rtree publish` 时：
  - **纯受管块（典型新仓）：** 剔除受管块后只剩空白字符，`AGENTS.md` 会被整文件省略，公开树完全不含该文件。
  - **混合内容（老仓已有公开贡献者说明）：** 只剔除受管块，公开树保留净化后属于你的 `AGENTS.md` 内容。
- 因为公开树可能省略 `AGENTS.md`，像 `README.md` 这样的公开文档不要把工作流说明依赖于链接 `AGENTS.md`（同时公开树也严禁链接 `.rtree/`）。普通不含受管块的用户级 `AGENTS.md` 允许存在于历史与公开树中。

### 3. 配置私有备份远端

默认情况下，`pre-push` 把所有远端都视为公开仓：直接 `git push` 研发分支 `rtree-workflow`、含 `.rtree/` 的特性分支或内部归档标签都会被拦截。如果你有一个私有远端（如私有 GitHub 仓库或团队私有服务器）用来全量备份研发历史，只需在仓库里登记一次：

```sh
git config --local --add rtree.privateBackupRemote backup
# 可重复执行登记多个远端；登记的字符串可匹配远端名或远端 URL
```

- 推送到已登记的远端名或 URL 时，`pre-push` **直接放行、跳过内容审计**，可以用普通 `git push backup rtree-workflow` 自由备份研发主线、特性分支和归档标签。
- 任何**未登记**的远端一律按公开仓严格审计。推送被拦截时，钩子报错里会直接打印这条配置命令供你核对。
- 注意：`rtree push <remote>` 始终只推送干净的 `<publish_branch>` 分支（及可选版本标签），即使目标是私有备份远端也一样。要完整镜像研发主线，请用 `git push <backup> rtree-workflow`。

### 4. 跨宿主安装 Skill（`rtree install-skills`）

唯一的标准 Skill 源文件随 wheel 包一起分发，通过 `rtree install-skills` 复制到各 AI 宿主的技能目录，不会塞进项目 `.rtree/` 造成多份漂移。

```sh
# 只预览不落盘：
rtree install-skills --target all --dry-run

# 为指定宿主安装到全局用户目录：
rtree install-skills --target claude --target cursor

# 安装到全部 4 个内置宿主（不传 --target 和 --dir 时的默认行为）：
rtree install-skills --target all

# 安装到指定项目的项目级目录：
rtree install-skills --target codex --project /path/to/project

# 安装到自定义宿主技能根目录（写入 <dir>/rtree-workflow/SKILL.md）：
rtree install-skills --dir /path/to/custom/skills

# 内置宿主与自定义目录同时安装：
rtree install-skills --target gemini --dir /path/to/custom/skills
```

| 目标宿主 | 全局安装位置 | 指定 `--project PATH` 时的位置 |
| --- | --- | --- |
| `claude` | `~/.claude/skills/rtree-workflow/SKILL.md` | `<PATH>/.claude/skills/rtree-workflow/SKILL.md` |
| `cursor` | `~/.cursor/skills/rtree-workflow/SKILL.md` | `<PATH>/.cursor/skills/rtree-workflow/SKILL.md` |
| `codex`（兼容通用 agentskills 目录的宿主） | `~/.agents/skills/rtree-workflow/SKILL.md` | `<PATH>/.agents/skills/rtree-workflow/SKILL.md` |
| `gemini` | `~/.gemini/skills/rtree-workflow/SKILL.md` | `<PATH>/.gemini/skills/rtree-workflow/SKILL.md` |

重复执行是安全的：内容一致时返回 `unchanged`，目标文件被改过则更新为标准版本（`updated`），并自动避开符号链接重定向风险。

### 5. 既有 v2 仓库平滑迁移到 v3

先把包装到最新版（`pip install -U rtree-workflow`），然后在 v2 仓库里执行 `rtree setup .`（建议在工作区干净时进行）：

- **无损原地升级：** `.rtree/` 历史、任务详档、ADR、自定义 `publish_policy`（`deny_paths`、`allow_paths`、`history_baseline`）以及分支提交历史全部保留；旧的登记类冗余字段会被清理，钩子刷新为跨平台版本。
- **保留 `publish_branch`：** 原来使用 `repo-publish` 的 v2 仓库会继续保留 `publish_branch: "repo-publish"`（`rtree push` 默认会把 `repo-publish` 映射到远端 `main`，也可用 `--remote-branch` 指定）。如果希望把发布分支收敛为 `main`，且本地 `main` 已存在并能干净收敛，可加 `rtree setup . --converge-publish-branch`。
- **旧默认排除项自动清理：** 如果旧清单里的 `deny_paths` 恰好完全等于旧版默认值，setup 会自动把它清空为 `[]` 并在 `tips` 说明；你自己改过的自定义列表原样保留。
- **根目录混淆目录协商（`needs_decision`）：** v3 只防护 5 个特定根目录名：`.scratch`、`.state-files`、`.decisions-files`、`.misc`、`.tmp`；对 `node_modules`、`dist`、`.venv`、`.vscode`、`.idea`、`.claude`、`.cursor` 等正常构建与 IDE 目录一律放行。如果你的仓库根目录原本就存在这 5 个名字之一，`rtree setup` 不会写入任何文件，而是返回 `needs_decision`（非交互终端或 `--json` 模式返回退出码 `2`，普通交互终端会直接提问）。请询问使用者后逐个选择：

  ```sh
  # 迁移：把该目录无损移入 .rtree/<name>（若目标已存在则安全报错不覆盖）：
  rtree setup . --migrate-root .tmp

  # 豁免：保留在仓库根目录，写入清单 workspace_hygiene.exempt_root_entries：
  rtree setup . --exempt-root .tmp

  # 不同目录可混合选择（同名参数按需重复）：
  rtree setup . --migrate-root .state-files --exempt-root .scratch
  ```

- **历史 `AGENTS.md` 兼容：** Git 历史里原本就有的普通 `AGENTS.md` 不再阻止接管；只有 `.rtree/` 残留或含 `<!-- rtree-begin -->` 标记的 `AGENTS.md` 会被视为工作流元数据拦截。

### 6. 不可逆操作的安全确认流：关闭废弃分支

已合回研发主线的分支经过祖先校验后即可安全收尾，不需要确认令牌：

```sh
rtree branch close --branch feat/login --mode merged --dry-run
rtree branch close --branch feat/login --mode merged            # 删除分支；加 --keep-tag 则保留 archive/feat/login 标签
```

对**尚未合入**的分支执行 `--mode abandoned` 会删除分支引用（提交对象会先留在 `refs/tags/archive/abandoned/...` 附注标签上），属于不可逆分支删除操作，因此强制要求「先预览拿令牌，再凭令牌确认」。操作前请先把状态改为 `[-]` 的取消记录与原因提交到 `rtree-workflow` 的 `.rtree/` 详档中，然后：

```sh
# 第 1 步：只读预览，查看独有提交、归档标签名和 confirm_token（带 --dry-run 时退出码 0）：
rtree branch close --branch feat/old-idea --mode abandoned --reason "改用更简单的缓存方案" --dry-run

# 补充：不加 --dry-run 但也不加 --confirmed 时，返回退出码 2（needs_confirmation）和令牌，不改动任何引用。

# 第 2 步：带上第 1 步返回的完整令牌执行确认（令牌绑定分支名、分支尖端、研发主线尖端、原因与替代依据）：
rtree branch close --branch feat/old-idea --mode abandoned --reason "改用更简单的缓存方案" --confirmed --confirm-token <第1步返回的令牌>
```

如果预览之后 `rtree-workflow` 又有了新提交，旧令牌会自动失效并保留原分支，重新 `--dry-run` 获取新令牌即可。归档标签和分支默认只留在本地；内部归档标签会被 `pre-push` 和 `rtree push` 拦截，无法误推公开远端。

## 可选扩展

- [可选代码索引集成说明](docs/integrations/codegraph.md) —— 按需接入外部代码图谱 MCP 工具，并把其本地索引目录加入公开排除列表。默认安装不会捆绑启用。

## 开源协议

本项目基于 [MIT 开源协议](LICENSE) 发布。