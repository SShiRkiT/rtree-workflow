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
  <img src="https://img.shields.io/badge/Pure_CLI-v4.0.0-6366F1?style=flat-square" alt="纯 CLI v4.0.0">
</p>

<p>
  <a href="README.md">English</a> &nbsp;|&nbsp; <strong>中文文档</strong>
</p>

<p>
  <a href="#重要决策留痕不翻旧账">决策留痕</a> &middot;
  <a href="#同一项目多会话并行">多会话并行</a> &middot;
  <a href="#发到公开仓库不留垃圾">干净发布</a> &middot;
  <a href="#快速开始">快速开始</a> &middot;
  <a href="#日常怎么用">日常怎么用</a> &middot;
  <a href="#命令速查">命令速查</a>
</p>

</div>

---

## 重要决策留痕不翻旧账

为什么选 A 不选 B、分岔前基线在哪个提交、满足什么条件才回退，都记进 ADR。新会话改方向前先查 `DECISION.md`，不重复踩坑；真要推翻也只做归档替代，不删历史。

<p align="center">
  <img src="docs/assets/adr-demo-zh.gif" alt="会话 1 写入 ADR-0001 与基线提交，新会话先查 DECISION.md，触发条件后新增 ADR-0002 并归档替代" width="100%">
</p>

## 同一项目多会话并行

同一个项目同时开多个会话：先看同一张进度表分工，各自只读自己那份任务，老记录直接跳过。

<p align="center">
  <img src="docs/assets/collab-demo-zh.gif" alt="多个会话共用一张进度表，各自只读自己的任务文件" width="100%">
</p>

## 发到公开仓库不留垃圾

开发笔记和规则只留在本地分支；发公开版本时，一条命令自动过滤，只把干净代码留到 `origin/main`。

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
> [docs/install.md](docs/install.md) 会先检查 Python 3.10+ 和 Git，只为当前正在使用的代理安装单个 Skill，并在写文件前请你确认 `--lang en|zh`。全程不会自动 `git push`。

<details>
<summary><b>手动安装 CLI 与 5 步初始化</b></summary>

```sh
# 安装（仅依赖 Python 3.10+ 与 Git，零运行时依赖，单一 rtree 入口）
uv tool install git+https://github.com/SShiRkiT/rtree-workflow.git
# 备选：pipx install ... | pip install ... | git clone && pip install -e .

# 1. 只给当前代理安装 Skill（claude | cursor | codex | gemini）
rtree install-skills --target claude

# 2. 先预演再初始化（接管仓库会保留 AGENTS.md 受管块之外的原文）
rtree setup . --lang zh --dry-run
rtree setup . --lang zh

# 3. 校验结构并提交到研发分支
rtree validate
git add . && git commit -m "chore: adopt rtree-workflow"

# 4. 预演并在发布分支上生成纯净投影提交
rtree publish --dry-run
rtree publish -m "feat: initial clean release"

# 5. 只推发布分支（永不执行 --force 或 --tags）
rtree push origin
```

</details>

## 日常怎么用

装好后平时几乎无感：不用背命令，也不用手动敲终端，直接跟代理对话就行。

<p align="center">
  <img src="docs/assets/cli-demo-zh.gif" alt="日常对话驱动演示：首次应用 rtree 规范写入 AGENTS.md 后，后续所有会话自动按 .rtree/ 架构推进开发、维护状态并预演发布" width="100%">
</p>

- **一次应用写入入口**：初始化创建 `.rtree/`，向 `AGENTS.md` 注入受管块（保留块外既有正文），并安装可扩的 `pre-push` 与 `pre-merge-commit` 双钩子。
- **后续所有会话自动遵循**：`AGENTS.md` 持续保留规范入口，此后每个新会话都会自动按 `.rtree/` 接手进度、按需读取并同步状态与决策记录。
- **定期反审修剪漂移**：配合 Skill 的 4 步反向修剪 SOP 运行 `rtree audit`，精准找出行数超标、孤立 ADR、断链、陈旧状态、踩坑提交与被修订的旧决策。
- **收尾与纯净发版**：聊到收尾或发布时，代理自动跑校验、清理分支、预演纯净投影（外部 PR 可用 `--merge-pr`），经你确认后再安全推送。

## 命令速查

以下 8 个叶命令平时由代理在后台调用，需要时也可在终端直接运行。

| 命令 | 用来干嘛 |
| --- | --- |
| `rtree inspect` | 只读检查仓库分支、清单与配置 |
| `rtree setup` | 初始化新仓或接管已有仓库 |
| `rtree validate` | 硬阻断结构错误，软告警行数与漂移 |
| `rtree audit` | 确定性采集证据，配合 4 步反向修剪 |
| `rtree publish` | 投影纯净公开提交（支持 `--merge-pr`） |
| `rtree push` | 只推发布分支与指定版本 Tag |
| `rtree branch close` | 删已合并分支，或附注归档已放弃分支 |
| `rtree install-skills` | 为单个代理安装权威 `SKILL.md` |

<details>
<summary><b>完整命令参数与退出码</b></summary>

| 命令 | 完整参数（均支持 `--json`） |
| --- | --- |
| `inspect` | `rtree inspect [path] [--json]` |
| `setup` | `rtree setup [path] [--lang en\|zh] [--dry-run] [--json]` |
| `validate` | `rtree validate [path] [--json]` |
| `audit` | `rtree audit [path] [--limit N] [--json]` |
| `publish` | `rtree publish [path] [--dry-run] [-m MSG ...] [-F FILE\|-] [--merge-pr REF ...] [--version vX.Y.Z] [--json]` |
| `push` | `rtree push [path] <remote> [--remote-branch BRANCH] [--version vX.Y.Z] [--json]` |
| `branch close` | `rtree branch close [path] <branch> --mode merged [--keep-tag] [--json]` / `--mode abandoned --reason "..." --dry-run` → `--yes` |
| `install-skills` | `rtree install-skills --target <claude\|cursor\|codex\|gemini>`（或 `--dir <path>`）`[--json]` |

退出码：

- `0`：正常完成（含无需确认的 `--dry-run`）。
- `1`：执行错误或硬阻断校验未通过。
- `2`：需要确认或选择目标（例如裸调 `rtree install-skills` 未指定 `--target`/`--dir`）。

</details>

<details>
<summary><b>进阶规则：过滤剔除、外部 PR、可扩钩子与分支收尾</b></summary>

**`AGENTS.md` 过滤与 `publish_policy.deny_paths`**

`rtree publish` 自动剥离 `.rtree/`、`AGENTS.md` 受管块以及 `.rtree/.manifest.json` 中 `publish_policy.deny_paths` 命中的路径，并拦截公开树 404 断链；受管块外的项目正文原样保留：

```json
{
  "publish_policy": {
    "deny_paths": ["docs/internal/**"]
  }
}
```

**多段发布说明与外部 PR 紫色 `Merged` 双路径**

支持重复 `-m` 或 `-F FILE`/`-F -`（stdin）写入多段提交说明。两条路径都能让 GitHub 外部 PR 保持紫色 `Merged`：

- **路径 A（本地先审/改/测）**：拉取 PR → 任意方式（`cherry-pick`/`squash`/`merge`）合入 `rtree-workflow` → 运行 `rtree publish --merge-pr <ref>`（重复传入可生成原生 Octopus Merge）→ `rtree push origin`。
- **路径 B（GitHub 网页直合）**：在 GitHub 点 Merge / Squash and merge → 本地 `fetch` 对齐发布分支并同步回 `rtree-workflow`。

```sh
rtree publish -m "feat: release v4.0.0" -m "变更明细" --merge-pr refs/pull/12/head --merge-pr refs/pull/15/head
```

**可扩钩子受管段与私有备份远端**

`pre-push` 与 `pre-merge-commit` 用 `# rtree-managed-begin` / `# rtree-managed-end` 包裹受管区，可在尾段自由追加自定义命令；`pre-merge-commit` 精确保护 `main`、`master`、`publish_branch` 与 `release/*`。备份完整研发历史：

```sh
git config --local --add rtree.privateBackupRemote backup
git push backup rtree-workflow
```

**已合并与已放弃分支收尾**

已合并分支用 `--mode merged [--keep-tag]`。放弃分支先 `--dry-run` 预演，再带 `--yes` 执行（创建纯文本附注 Tag `refs/tags/archive/abandoned/<branch>` 并原子删除分支）：

```sh
rtree branch close feat/old --mode abandoned --reason "改用更简单的方案" --dry-run
rtree branch close feat/old --mode abandoned --reason "改用更简单的方案" --yes
```

</details>

<details>
<summary><b>Skill 目录、精简清单与可选代码图谱</b></summary>

**单代理 Skill 目录**（源文件：[skills/rtree-workflow/SKILL.md](skills/rtree-workflow/SKILL.md)；裸调退出码 `2`）：

| `--target` | 安装路径 |
| --- | --- |
| `claude` | `~/.claude/skills/rtree-workflow/SKILL.md` |
| `cursor` | `~/.cursor/skills/rtree-workflow/SKILL.md` |
| `codex` | `~/.agents/skills/rtree-workflow/SKILL.md` |
| `gemini` | `~/.gemini/skills/rtree-workflow/SKILL.md` |
| `--dir <path>` | `<path>/rtree-workflow/SKILL.md` |

**精简 `.rtree/.manifest.json` 字段**：`template_version`（`"4.0.0"`）、`lang`、`publish_branch`、可选 `publish_remote_branch` / `publish_auto_push`、`publish_policy: {"deny_paths": []}`、`hooks_enabled` 与 `hooks_sha256`（向后容忍旧 v3 冗余字段）。

**代码图谱**：详见 [代码图谱集成指南](docs/integrations/codegraph.md)，按需配合外部符号索引 MCP 使用（默认不捆绑、不依赖）。

</details>

---

<div align="center">
  <p>基于 <a href="LICENSE">MIT 开源协议</a> 发布。</p>
  <p><sub>纯 CLI v4.0.0 &middot; Python 3.10+ &middot; 零运行时依赖</sub></p>
</div>
