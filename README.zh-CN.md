<div align="center">

<h1>rtree-workflow</h1>

<p><strong>让 AI 研发井井有条，让公开仓库一尘不染。</strong></p>

<p>结构化 <code>.rtree/</code> 记忆树、渐进式上下文路由与确定性 Git 纯净发布门禁。<br>CLI 优先，除 Python 3.10+ 与 Git 外零运行时依赖。</p>

<p>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-334155?style=flat-square" alt="MIT License"></a>
  <img src="https://img.shields.io/badge/Python-3.10+-2563EB?style=flat-square" alt="Python 3.10+">
  <img src="https://img.shields.io/badge/Design-CLI--First-059669?style=flat-square" alt="CLI-First">
  <img src="https://img.shields.io/badge/MCP-Optional-6366F1?style=flat-square" alt="Optional MCP">
  <img src="https://img.shields.io/badge/Safety-Git--Native-D97706?style=flat-square" alt="Git-Native">
</p>

<p>
  <a href="README.md">English</a> &nbsp;|&nbsp; <strong>中文文档</strong>
</p>

<p>
  <a href="#为什么需要它">为什么</a> &middot;
  <a href="#快速开始">快速开始</a> &middot;
  <a href="#双轨架构">架构</a> &middot;
  <a href="#核心能力">核心能力</a> &middot;
  <a href="#日常协作">日常协作</a> &middot;
  <a href="#命令速查">命令速查</a>
</p>

</div>

---

## 为什么需要它

<table width="100%">
  <tr>
    <th width="50%" align="left">没有 rtree-workflow</th>
    <th width="50%" align="left">使用 rtree-workflow</th>
  </tr>
  <tr>
    <td valign="top">
      <p><b>上下文丢失与 Token 膨胀</b><br>AI 跨会话忘记进度，或者每次都把整堆计划文档与历史记录全量塞进上下文。</p>
      <p><b>公开仓库被过程文件污染</b><br>内部任务清单、调研草稿和临时日志混在 <code>main</code> 分支里随代码一起公开。</p>
      <p><b>误合并、误推送私有历史</b><br>一次随手的 merge 或 <code>git push --tags</code> 就可能泄露内部指令、分支和归档标签。</p>
      <p><b>多工具协作规则碎片化</b><br>不同编辑器与终端 Agent 各用一套提示词，缺乏统一约束和自动校验。</p>
    </td>
    <td valign="top">
      <p><b>单入口渐进式记忆</b><br><code>.rtree/STATE.md</code>（&le; 120 行）统一承接进度，<code>Do NOT load</code> 严格按需加载。</p>
      <p><b>双分支零污染发布</b><br><code>rtree-workflow</code> 保留完整研发上下文；<code>main</code> 只承载净化后的公开产品代码。</p>
      <p><b>确定性 Git 安全护栏</b><br>跨平台 <code>pre-push</code> / <code>pre-merge-commit</code> 双钩子与显式 refspec 推送提前拦截泄露。</p>
      <p><b>一套规范通吃多宿主</b><br>同一个 Skill 一键装入 Claude Code、Cursor、Codex、Gemini CLI 或任意自定义目录。</p>
    </td>
  </tr>
</table>

<br>

## 快速开始

在你的项目仓库里，直接把下面这句话发给 Claude Code、Cursor、Codex、Gemini CLI 或任意能执行终端命令的 AI Agent：

```text
请阅读 https://raw.githubusercontent.com/SShiRkiT/rtree-workflow/main/docs/install.md 并帮我为当前仓库配置 rtree-workflow。
```

> [!TIP]
> 安装指令书（[docs/install.md](docs/install.md)）明确要求 Agent：**第一步先检查 Python 3.10+ 与 Git**（缺失会先询问你）、**只为你当前正在使用的单个 Agent 安装 Skill**，并在写入前**向你确认工作流文档语言**（`en` 或 `zh`）。全程绝不自动执行 push。

<details>
<summary><b>手动安装与 3 分钟 CLI 快速上手</b></summary>

<br>

从 GitHub 直接安装 CLI（依赖 Python &ge; 3.10 与 Git）：

```sh
# 推荐
uv tool install git+https://github.com/SShiRkiT/rtree-workflow.git

# 备选
pipx install git+https://github.com/SShiRkiT/rtree-workflow.git
pip install git+https://github.com/SShiRkiT/rtree-workflow.git

# 源码开发模式
git clone https://github.com/SShiRkiT/rtree-workflow.git && cd rtree-workflow && pip install -e .
```

在项目仓库内完成最小 5 步闭环：

```sh
# 1. 只为当前使用的单个 Agent 安装 Skill（claude | cursor | codex | gemini）
rtree install-skills --target claude

# 2. 初始化 rtree-workflow（建议先预演再执行）
rtree setup . --lang zh --dry-run
rtree setup . --lang zh

# 3. 校验工作流文档与结构，然后在 rtree-workflow 分支提交
rtree validate
git add . && git commit -m "chore: adopt rtree-workflow"

# 4. 预演并在 main 生成干净的公开提交
rtree publish --dry-run
rtree publish -m "feat: initial clean release"

# 5. 仅推送干净的发布分支（绝不使用 --tags）
rtree push origin
```

</details>

<br>

## 双轨架构

所有内部记忆与协作规则只留在 `rtree-workflow` 研发主线；唯有经过 `rtree publish` 净化门禁检验的代码树，才会进入公开分支（新仓库默认为 `main`，接管已有仓库时保留原有默认分支并记入 `publish_branch`）。

```mermaid
flowchart LR
  subgraph Dev["本地研发轨"]
    F["feat/* fix/* refactor/*"]
    T["rtree-workflow 主线 (.rtree/, AGENTS.md, src/)"]
    F -->|"合回并收尾"| T
  end

  subgraph Gate["净化与安全门禁"]
    P["rtree publish (剥离 .rtree/、受管块、deny_paths、检死链)"]
    H["本地双钩子 (pre-push, pre-merge-commit)"]
    P -.->|"Rtree-Source: oid"| M
  end

  subgraph Pub["公开发布轨"]
    M["main / publish_branch (纯公开代码树)"]
    U["rtree push (显式 refspec，永不 --tags)"]
    R["公开远端"]
    M --> U --> R
  end

  B["私有备份远端 (rtree.privateBackupRemote)"]

  T --> P
  T -.->|"拦截直接合并"| H
  T -.->|"备份完整研发历史"| B
  H -.->|"守卫公开推送"| R
```

<br>

## 核心能力

<table width="100%">
  <tr>
    <td width="50%" valign="top">
      <h4>1. 渐进式上下文与 <code>Do NOT load</code></h4>
      <p>每次会话统一从 <code>.rtree/STATE.md</code>（&le; 120 行）进入，按需下钻 <code>OVERVIEW.md</code>、<code>CONTEXT.md</code>、<code>DECISION.md</code>、<code>.state-files/</code>、<code>.decisions-files/</code> 与 <code>.scratch/</code>，拒绝全量灌入历史文档，配合 <code>rtree state fold</code> 自动归并已完成阶段。</p>
    </td>
    <td width="50%" valign="top">
      <h4>2. 零污染纯净发布</h4>
      <p><code>rtree publish</code> 在 <code>main</code> 生成带 <code>Rtree-Source: &lt;oid&gt;</code> 溯源的干净提交，并按片段剥离 <code>AGENTS.md</code> 受管块：纯受管块文件自动省略，外围含项目自定义说明时仅保留净化后的公开文本。</p>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <h4>3. 内置安全护栏</h4>
      <p><code>rtree setup</code> 自动安装跨平台 <code>pre-push</code> 与 <code>pre-merge-commit</code> 钩子，防止误合并或误推内部资产；放弃未合并分支必须经过 <code>--dry-run</code> 预演令牌确认，原子写入附注归档标签后删除分支，且全程绝不自动 push。</p>
    </td>
    <td width="50%" valign="top">
      <h4>4. CLI 优先，适配任意 Agent</h4>
      <p>唯一权威规范（<a href="skills/rtree-workflow/SKILL.md">SKILL.md</a>）可按需装入 Claude Code、Cursor、Codex、Gemini CLI、项目目录或自定义目录；若宿主偏好结构化工具调用，还可按需启用 4 工具可选 MCP Server。</p>
    </td>
  </tr>
</table>

<br>

## 日常协作

直接用自然语言指挥 AI 即可，底层会映射到严格校验的 `rtree` 命令：

| 协作场景 | 你可以直接这样和 AI 说 | 对应底层命令 |
| --- | --- | --- |
| 接手或恢复任务 | 「先读 `.rtree/STATE.md`，告诉我当前进行中和下一步的任务。」 | `rtree inspect` |
| 推进功能开发 | 「从 `rtree-workflow` 切分支推进，事件发生即更新详档，提交前跑校验。」 | `rtree validate` |
| 放弃实验分支 | 「把该任务标为 `[-]` 并记录原因，先预演拿确认令牌，等我同意后再删分支。」 | `rtree branch close --mode abandoned` |
| 发布干净版本 | 「先预演干净公开树，检查有没有违规文件或死链，再等我确认发布。」 | `rtree publish --dry-run` |
| 推送公开远端 | 「用常规提交信息发布到 `main`，然后只把 `main` 推到 `origin`。」 | `rtree publish` + `rtree push origin` |

<br>

## 命令速查

| 命令 | 用途 |
| --- | --- |
| `rtree inspect [path] [--json]` | 检查仓库分支布局、工作流状态与就绪情况 |
| `rtree setup [path] [--lang en\|zh] [--dry-run] [--no-hooks] [--no-git] [--publish-branch NAME] [--migrate-root NAME] [--exempt-root NAME] [--json]` | 初始化或接管仓库，生成 `.rtree/` 模板并安装本地双钩子 |
| `rtree validate [path] [--json]` | 校验 `.rtree/` 结构、行数预算、发布策略与公开文档链接 |
| `rtree publish [path] [-m MSG] [--version V] [--source REF] [--upstream-commit REF] [--strategy ff_only\|allow_clean_merge] [--allow-dirty] [--dry-run] [--json]` | 在发布分支生成带 `Rtree-Source` 溯源的净化提交 |
| `rtree push [path] <remote> [--version V] [--remote-branch NAME] [--dry-run] [--json]` | 使用显式 refspec 仅推送干净发布分支（及可选版本标签） |
| `rtree branch close [path] --branch NAME --mode merged\|abandoned [--reason TEXT] [--superseded-by ADR] [--keep-tag] [--dry-run] [--confirmed] [--confirm-token TOKEN] [--json]` | 安全收尾已合并分支，或归档并删除废弃分支 |
| `rtree state fold [path] [--keep-recent N] [--dry-run] [--json]` | 归并 `STATE.md` 中连续已完成的阶段以控制行数预算 |
| `rtree install-skills [--target claude\|cursor\|codex\|gemini\|all] [--project PATH] [--dir PATH] [--dry-run] [--json]` | 将内置 `rtree-workflow` Skill 安装到 Agent 宿主目录 |
| `rtree mcp` *(别名：`rtree-mcp`)* | 启动可选的 4 工具 stdio MCP 服务 |

**退出码：** `0` = 成功（含无需人工决策的成功 `--dry-run` 预演）&middot; `1` = 失败/校验未通过 &middot; `2` = 需要人工决策或确认（CLI 语法错也会返回 `2`，自动化请以 `--json` 中的 `needs_decision` / `needs_confirmation` 为准）。

<details>
<summary><b>可选 4 工具 MCP Server</b></summary>

<br>

默认通过 CLI 即可完成全部工作。如果客户端更偏好结构化 MCP 工具，可参考 [mcp-config.example.json](mcp-config.example.json) 配置；每个工具都必须显式传 `path`：

| MCP 工具 | 用途 |
| --- | --- |
| `rtree_inspect(path)` | 检查仓库与工作流状态 |
| `rtree_validate(path)` | 校验 `.rtree/` 结构与公开树规则 |
| `rtree_publish(path, message?, source?, version?, upstream_commit?, strategy?, allow_dirty?, dry_run?)` | 预演或创建净化发布提交 |
| `rtree_close_branch(path, branch, mode, reason?, superseded_by?, keep_tag?, dry_run?, confirmed?, confirm_token?)` | 收尾已合并或已废弃分支 |

> [!NOTE]
> `push` 故意**不**暴露为 MCP 工具，绝不让 Agent 静默自动推送远端。

</details>

<details>
<summary><b>公开树过滤与 <code>AGENTS.md</code> 片段剥离</b></summary>

<br>

受管内容位于 `AGENTS.md` 的 `<!-- rtree-begin -->` 与 `<!-- rtree-end -->` 之间：

- **仅含受管块的 `AGENTS.md`：** 剥离后只剩空白，发布时自动从公开树省略整个文件。
- **混合内容 `AGENTS.md`：** 标记之外的项目自定义说明会原样保留在发布分支中。

`.rtree/.manifest.json` 中的 `publish_policy.deny_paths` 默认为空数组 `[]`。如需让某些内部文件只留在 `rtree-workflow` 而不进入公开树，按需添加 glob：

```json
{
  "publish_policy": {
    "deny_paths": [
      "docs/internal/**"
    ]
  }
}
```

</details>

<details>
<summary><b>私有备份远端与安全推送</b></summary>

<br>

默认情况下，`pre-push` 钩子把所有远端都视作公开远端，拦截 `rtree-workflow`、`.rtree/`、受管 `AGENTS.md` 块与内部归档标签。如需向私有远端备份完整研发历史，在本地克隆注册一次即可：

```sh
git config --local --add rtree.privateBackupRemote backup
git push backup rtree-workflow
```

未注册的远端继续保持严格审计。`rtree push <remote>` 永远只推送干净的发布分支（及可选的 `--version` 标签），绝不执行 `git push --tags`。

</details>

<details>
<summary><b>多宿主 Skill 安装目标路径</b></summary>

<br>

| 目标参数 | 全局目录 | 指定 `--project PATH` 时 |
| --- | --- | --- |
| `claude` | `~/.claude/skills/rtree-workflow/SKILL.md` | `<PATH>/.claude/skills/rtree-workflow/SKILL.md` |
| `cursor` | `~/.cursor/skills/rtree-workflow/SKILL.md` | `<PATH>/.cursor/skills/rtree-workflow/SKILL.md` |
| `codex` | `~/.agents/skills/rtree-workflow/SKILL.md` | `<PATH>/.agents/skills/rtree-workflow/SKILL.md` |
| `gemini` | `~/.gemini/skills/rtree-workflow/SKILL.md` | `<PATH>/.gemini/skills/rtree-workflow/SKILL.md` |
| `--dir <path>` | `<path>/rtree-workflow/SKILL.md` | 自定义宿主 skills 根目录 |

</details>

<details>
<summary><b>根目录冲突协商与放弃分支确认流</b></summary>

<br>

**根目录冲突协商：** 若仓库根目录已存在 `.scratch`、`.state-files`、`.decisions-files`、`.misc` 或 `.tmp`，`rtree setup` 不会修改任何文件，而是返回 `needs_decision: true`（非交互或 `--json` 模式退出码 `2`），由你逐项选择迁入或豁免：

```sh
rtree setup . --lang zh --migrate-root .tmp       # 迁入 .rtree/.tmp
rtree setup . --lang zh --exempt-root .scratch    # 保留在仓库根目录
```

**放弃未合并分支：** 先将 `[-]` 取消记录与原因提交到 `rtree-workflow`，再走两步令牌确认流：

```sh
# 第 1 步：只读预演（退出码 0）→ 获取 confirm_token
rtree branch close --branch feat/old-idea --mode abandoned --reason "改用更简单的方案" --dry-run

# 第 2 步：带令牌原子执行 → 创建 refs/tags/archive/abandoned/<branch>/<tip_oid> 并删除分支
rtree branch close --branch feat/old-idea --mode abandoned --reason "改用更简单的方案" --confirmed --confirm-token <token>
```

> [!IMPORTANT]
> 若预演后 `rtree-workflow` 产生了新提交，旧令牌会自动失效并保留原分支。

</details>

### 可选扩展

- [可选代码索引集成指南](docs/integrations/codegraph.md) —— 按需配合外部符号索引 MCP 使用，并将其本地索引目录加入公开排除列表。默认安装不捆绑、不依赖。

---

<div align="center">

<p>基于 <a href="LICENSE">MIT 开源协议</a> 发布。</p>

<p><sub>CLI 优先 &middot; 零运行时依赖 &middot; 为干净的开源交付而生</sub></p>

</div>
