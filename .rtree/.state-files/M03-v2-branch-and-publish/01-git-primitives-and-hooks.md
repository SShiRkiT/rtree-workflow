# M03 / 01：Git 原语与双钩子

**状态：** `[x]` 已完成（代码与单测已验收通过）。\
**任务标识：** `01-git-primitives-and-hooks`。\
**决策依据：** [ADR-0005](<../../.decisions-files/0005-v2-branch-and-publish-model.md>)；完成标准以 [M03 阶段验收](<_stage.md>) 为准。

## 任务与边界

- **1A 模型与 Git 原语：** 在 [Git 操作模块](<../../../src/rtree_workflow/git_ops.py>)实现 `init_v2_repo`、`publish_clean_tree` 和 `archive_branch`，支撑新建、接管、纯净发布与验收后归档。
- **1B 双钩子升级：** 更新 [pre-merge-commit](<../../../templates/git/hooks/pre-merge-commit>) 与 [pre-push](<../../../templates/git/hooks/pre-push>)，保护发布历史与客户远端。

## 接口契约

| 原语或钩子 | 契约 |
| --- | --- |
| `init_v2_repo` | 新建项目建立从空根提交起步的 `rtree-workflow` 和纯净 `repo-publish`，不创建本地 `main`；接管项目以原 `main` 提交建立研发分支，发布分支指向该提交，保留共同祖先及原 `main`。基线含工作流元数据时停下核实。 |
| `publish_clean_tree` | 基于指定研发来源提交使用临时索引构造纯净树，剔除根 `AGENTS.md` 与整棵 `.rtree/`，以发布线既有提交为父提交追加发布提交；提交信息记录来源完整哈希，工作区与实际索引保持不变。不得合并研发历史或以研发提交为发布父提交。 |
| `archive_branch` | 工作分支经明确验收并合回研发主线后，在合并提交创建 `archive/<branch>` Tag，归档成功后才删除分支；归档失败时保留分支。 |
| `pre-merge-commit` | 保留客户主线隔离，阻止研发历史直接合入 `repo-publish`。 |
| `pre-push` | 检查待推送分支、所有 Tag 及附注 Tag 解引用后的提交，检查推送引入的历史。远端目标为 `main`、`master`、`release*`，或远端属于对外或客户远端时，含工作流元数据的提交一律拦截；其他目的地仅对明确配置的私有备份远端的 `rtree-workflow` 及 `archive/*`、`release-base/*` 时间线 Tag 放行含元数据的推送。 |

## 交付与核验

| 交付 | 状态 | 验收结果与证据 |
| --- | --- | --- |
| 1A 初始化与接管 | `[x]` 已完成 | `init_v2_repo` 已落地；[v2 Git 单测](<../../../tests/test_git_v2.py>) 验证新建双分支拓扑（无本地 `main`）、接管保留原 `main` 与共同祖先，以及污染基线停下核实。 |
| 1A 纯净发布 | `[x]` 已完成 | `publish_clean_tree` 已落地；验证发布树和全部祖先提交树不含根 `AGENTS.md` 与 `.rtree/`，记录来源完整哈希且不改工作区和实际索引，覆盖连续发布、上游纯净合并及失败一致性。 |
| 1A 归档与版本追溯 | `[x]` 已完成 | `archive_branch` 已落地；验证合回后打 `archive/<branch>` Tag 并原子删分支、失败保留分支，以及 `vX.Y.Z`、`release-base/vX.Y.Z` 与热修追溯链。 |
| 1B 双钩子 | `[x]` 已完成 | v2 双钩子模板已落地；[v2 钩子单测](<../../../tests/test_hooks_v2.py>) 验证阻止研发历史合入 `repo-publish`、保护目标与对外远端拦截、轻量/附注 Tag 解引用及 `rtree.privateBackupRemote` 私有备份白名单不可覆盖硬拦截。 |
