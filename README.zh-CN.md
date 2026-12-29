<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/hero-banner-zh-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="docs/assets/hero-banner-zh-light.svg">
  <img src="docs/assets/hero-banner-zh-dark.svg" alt="rtree-workflow 项目目录结构海报：完整展开的 .rtree 文件架构与项目代码清晰分离" width="100%">
</picture>

<div align="center">
<p>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-334155?style=flat-square" alt="MIT License"></a>
  <img src="https://img.shields.io/badge/Python-3.10+-2563EB?style=flat-square" alt="Python 3.10+">
  <img src="https://img.shields.io/badge/Runtime_Deps-0-059669?style=flat-square" alt="零运行时依赖">
  <img src="https://img.shields.io/badge/CLI--First-Optional_MCP-6366F1?style=flat-square" alt="CLI 优先 · 可选 MCP">
</p>

<p>
  <a href="README.md">English</a> &nbsp;|&nbsp; <strong>中文文档</strong>
</p>

<p>
  <a href="#同一项目多会话并行">多会话并行</a> &middot;
  <a href="#重要决策留痕不翻旧账">决策留痕</a> &middot;
  <a href="#发到公开仓库不留垃圾">干净发布</a> &middot;
  <a href="#快速开始">快速开始</a> &middot;
  <a href="#日常怎么用">日常怎么用</a> &middot;
  <a href="#命令速查">命令速查</a>
</p>

</div>

---

## 同一项目多会话并行

同一个项目同时开多个会话：先看同一张进度表分工，各自只读自己那份任务，老记录直接跳过。

<p align="center">
  <img src="docs/assets/collab-demo-zh.gif" alt="多个会话共用一张进度表，各自只读自己的任务文件" width="100%">
</p>

## 重要决策留痕不翻旧账

为什么选 A 不选 B、分岔前基线在哪个提交、满足什么条件才回退，都记进 ADR。新会话改方向前先查 `DECISION.md`，不重复踩坑；真要推翻也只做归档替代，不删历史。

<p align="center">
  <img src="docs/assets/adr-demo-zh.gif" alt="会话 1 写入 ADR-0001 与基线提交，新会话先查 DECISION.md，触发条件后新增 ADR-0002 并归档替代" width="100%">
</p>

## 发到公开仓库不留垃圾

开发笔记和规则只留在本地分支；发公开版本时，一条命令自动过滤，只把干净代码留到远端 main。

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/publish-compare-zh-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="docs/assets/publish-compare-zh-light.svg">
  <img alt="发布前后对比：左侧包含开发笔记和规则，右侧远端 main 只剩干净代码" src="docs/assets/publish-compare-zh-light.svg" width="100%">
</picture>

## 快速开始

把下面这一句话粘贴给仓库里的 Claude Code、Cursor、Codex、Gemini CLI 或其他终端代理：

```text
请阅读 https://raw.githubusercontent.com/SShiRkiT/rtree-workflow/main/docs/install.md 并帮我为当前仓库配置 rtree-workflow。
```

> [!TIP]
> [docs/install.md](docs/install.md) 会先检查 Python 3.10+ 和 Git，只给当前代理装 Skill 而不会默认用 `--target all`，写文件前会先让你确认 `--lang en|zh`。全程不会自动 `git push`。

<details>
<summary><b>手动安装 CLI 与 5 步初始化</b></summary>

```sh
# 安装（仅依赖 Python 3.10+ 与 Git，零运行时依赖）
uv tool install git+https://github.com/SShiRkiT/rtree-workflow.git
# 备选：pipx install ... | pip install ... | git clone && pip install -e .

# 1. 只给当前代理装 Skill（claude | cursor | codex | gemini）
rtree install-skills --target claude

# 2. 先预演再初始化（接管仓库会保留现有 README 与 AGENTS 原文）
rtree setup . --lang zh --dry-run
rtree setup . --lang zh

# 3. 校验结构并提交到研发分支
rtree validate
git add . && git commit -m "chore: adopt rtree-workflow"

# 4. 预演并在 main 上生成过滤后的发布提交
rtree publish --dry-run
rtree publish -m "feat: initial clean release"

# 5. 只用显式 refspec 推送公开分支（不执行 --tags）
rtree push origin
```

</details>

## 日常怎么用

装好后平时几乎无感：不用背命令，也不用手动敲终端，直接跟代理对话就行。

<p align="center">
  <img src="docs/assets/cli-demo-zh.gif" alt="日常对话驱动演示：首次应用 rtree 规范写入 AGENTS.md 后，后续所有会话自动按 .rtree/ 架构推进开发、维护状态并预演发布" width="100%">
</p>

- **一次应用写入入口**：首次接入时让代理为项目应用一次 rtree 规范，初始化会在仓库根目录的 `AGENTS.md` 中写入 rtree 规范相关内容并建好 `.rtree/`。
- **后续所有会话自动遵循**：rtree 规范应用完成后，`AGENTS.md` 会持续保留规范入口；此后**所有处于本项目的会话**都会自动读取并按 `.rtree/` 架构接手进度、推进开发、同步状态和决策记录，后面不用再提，正常聊天提需求即可。
- **收尾与发版**：聊到收尾或发布时，代理自动在后台补齐 `.rtree/` 记录、跑校验、清理已合并分支并先预演发布清单，只把关键确认留给你点头。

## 命令速查

以下命令平时由代理自动调用，无需手动记忆；需要时也可在终端直接运行。

| 命令 | 用来干嘛 |
| --- | --- |
| `rtree setup` | 给仓库装好 `.rtree/` 和防误推钩子 |
| `rtree inspect` | 看当前进度、分支和任务状态 |
| `rtree validate` | 提交前查行数、链接有没有超标 |
| `rtree state fold` | 把做完的旧阶段折叠成一行 |
| `rtree branch close` | 删已合并分支，或打标签归档放弃的分支 |
| `rtree publish` | 过滤掉 `.rtree/`，生成干净发布提交 |
| `rtree push` | 只推公开分支，不误推开发历史 |
| `rtree install-skills` | 给当前代理装 `SKILL.md` |
| `rtree mcp` | 启动可选 MCP 服务（4 个工具） |

<details>
<summary><b>完整命令参数与退出码</b></summary>

| 命令 | 完整参数 |
| --- | --- |
| `setup` | `rtree setup [path] [--lang en\|zh] [--dry-run] [--no-hooks] [--no-git] [--publish-branch NAME] [--migrate-root NAME] [--exempt-root NAME] [--json]` |
| `inspect` | `rtree inspect [path] [--json]` |
| `validate` | `rtree validate [path] [--json]` |
| `state fold` | `rtree state fold [path] [--keep-recent N] [--dry-run] [--json]` |
| `branch close` | `rtree branch close [path] --branch NAME --mode merged\|abandoned [--reason TEXT] [--superseded-by ADR] [--keep-tag] [--dry-run] [--confirmed] [--confirm-token TOKEN] [--json]` |
| `publish` | `rtree publish [path] [-m MSG] [--version V] [--source REF] [--upstream-commit REF] [--strategy ff_only\|allow_clean_merge] [--allow-dirty] [--dry-run] [--json]` |
| `push` | `rtree push [path] <remote> [--version V] [--remote-branch NAME] [--dry-run] [--json]` |
| `install-skills` | `rtree install-skills [--target claude\|cursor\|codex\|gemini\|all] [--project PATH] [--dir PATH] [--dry-run] [--json]` |
| `mcp` | `rtree mcp` *（别名：`rtree-mcp`）* |

退出码：

- `0`：成功（含无需人工决策的 `--dry-run`）。
- `1`：失败或检查未通过。
- `2`：需要人工决策或确认（CLI 语法错误也返回 `2`，自动化脚本请读取 `--json` 中的 `needs_decision` 或 `needs_confirmation`）。

</details>

<details>
<summary><b>进阶规则：过滤排除、私有备份与分支处理</b></summary>

**`AGENTS.md` 过滤与其他内部路径**

发布时默认只清掉 `AGENTS.md` 里 `<!-- rtree-begin -->` 到 `<!-- rtree-end -->` 之间的内容；整文件空白就省略，有项目正文就原样保留。想整份隐藏 `AGENTS.md` 或其他内部路径，在 `.rtree/.manifest.json` 的 `publish_policy.deny_paths`（默认 `[]`）里加 glob，发布投影时会自动剔除：

```json
{
  "publish_policy": {
    "deny_paths": ["docs/internal/**"]
  }
}
```

**私有备份远端**

`pre-push` 默认拦截发往公开远端的内部引用。想备份完整 `rtree-workflow` 历史，在本地克隆登记一次私有远端（`rtree push <remote>` 只推 `<publish_branch>:<remote_branch>` 和可选 `--version` 标签）：

```sh
git config --local --add rtree.privateBackupRemote backup
git push backup rtree-workflow
```

**根目录同名冲突与放弃分支两步确认**

根目录已有 `.scratch`、`.state-files`、`.decisions-files`、`.misc` 或 `.tmp` 时，`rtree setup` 会停下并返回退出码 `2`（`needs_decision: true`），让你选 `--migrate-root` 或 `--exempt-root`：

```sh
rtree setup . --lang zh --migrate-root .tmp     # 迁入 .rtree/.tmp
rtree setup . --lang zh --exempt-root .scratch  # 保留在仓库根目录
```

放弃未合并分支时，先在 `rtree-workflow` 提交 `[-]` 和原因，再 `--dry-run` 取令牌，配 `--confirmed --confirm-token <token>` 执行（写入 `refs/tags/archive/abandoned/<branch>/<tip_oid>` 并删分支；期间主线有新提交则令牌失效）：

```sh
rtree branch close --branch feat/old --mode abandoned --reason "改用更简单的方案" --dry-run
rtree branch close --branch feat/old --mode abandoned --reason "改用更简单的方案" --confirmed --confirm-token <token>
```

</details>

<details>
<summary><b>可选工具：MCP 服务、Skill 目录与代码图谱</b></summary>

**MCP 服务**（[mcp-config.example.json](mcp-config.example.json)）：每个工具都要显式传 `path`；`push` 故意不开放给 MCP，避免未经确认自动推送。

| MCP 工具 | 用途 |
| --- | --- |
| `rtree_inspect(path)` | 检查仓库与工作流状态 |
| `rtree_validate(path)` | 检查 `.rtree/` 结构与公开树规则 |
| `rtree_publish(path, message?, source?, version?, upstream_commit?, strategy?, allow_dirty?, dry_run?)` | 预演或创建过滤后的发布提交 |
| `rtree_close_branch(path, branch, mode, reason?, superseded_by?, keep_tag?, dry_run?, confirmed?, confirm_token?)` | 清理已合并或已放弃分支 |

**Skill 目录**（源文件：[skills/rtree-workflow/SKILL.md](skills/rtree-workflow/SKILL.md)）：

| `--target` | 全局目录 | 指定 `--project PATH` 时 |
| --- | --- | --- |
| `claude` | `~/.claude/skills/rtree-workflow/SKILL.md` | `<PATH>/.claude/skills/rtree-workflow/SKILL.md` |
| `cursor` | `~/.cursor/skills/rtree-workflow/SKILL.md` | `<PATH>/.cursor/skills/rtree-workflow/SKILL.md` |
| `codex` | `~/.agents/skills/rtree-workflow/SKILL.md` | `<PATH>/.agents/skills/rtree-workflow/SKILL.md` |
| `gemini` | `~/.gemini/skills/rtree-workflow/SKILL.md` | `<PATH>/.gemini/skills/rtree-workflow/SKILL.md` |
| `--dir <path>` | `<path>/rtree-workflow/SKILL.md` | 自定义 skills 目录 |

**代码图谱**：详见 [代码图谱集成指南](docs/integrations/codegraph.md)，按需配合外部符号索引 MCP 使用（默认不捆绑、不依赖）。

</details>

---

<div align="center">
  <p>基于 <a href="LICENSE">MIT 开源协议</a> 发布。</p>
  <p><sub>CLI 优先 &middot; Python 3.10+ &middot; 零运行时依赖</sub></p>
</div>
