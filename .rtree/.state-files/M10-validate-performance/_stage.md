# M10：校验性能优化

状态：`[x]` 三项已合回 `d16c77f`，定向复验通过，阻塞解除。

- 优化前 `ef5c1f2`：29.796105 秒，1212 个进程，887 次 ls-tree。
- `[x]` [历史查询](<01-history.md>)
- `[x]` [归档批处理](<02-archives.md>)
- `[x]` [审计复用](<03-reuse.md>)

## 同目标终验（2026-12-17）

原样本 HEAD `633a22481f725a55381b58c2b15312ec5db237fe`，4 项变更，1201 字节。现为 `9cd2085108a1bcf4b7b78b1083e2632ca2a1634f`，Git 状态 0 项，故用 git archive 临时解出旧版对照一次，已清理。

| engine.rtree_validate(diff=True)，cProfile + Popen | 秒 | 进程 | ls-tree |
| --- | ---: | ---: | ---: |
| ef5c1f2 | 30.144108 | 1219 | 894 |
| d16c77f | 2.596132 | 83 | 6 |

独立 stdio MCP 初始化成功，默认 2.477536 秒，diff=true 2.334090 秒，均 isError=false、ok=true，进程退出 0。两版引擎与 MCP diff 的规范 JSON 均为 902 字节，SHA256 `55fda128db901e23cf7a20a78a10024ad7762bd8fb005bc39a06d8928b937cd7`。

静态检查未验：`ruff check src/ --no-cache` 与 `mypy src/ --strict --cache-dir=/dev/null` 均 command not found（127）。

全量初跑：`PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python -B -m pytest -q -p no:cacheprovider --capture=sys </dev/null` 退出 1：442 通过，1 跳过，3 失败（828.19 秒）。`tests/test_cumulative_line_endings.py:191` 的 true/input/false 均因 STATE.md:38 指向缺失阶段详档。夹具按 git ls-files 复制，未跟踪的 `_stage.md` 未进入克隆。

定向复验：阶段详档纳入跟踪后，`PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python -B -m pytest -q -p no:cacheprovider --capture=sys tests/test_cumulative_line_endings.py </dev/null` 退出 0，4 通过（22.04 秒），覆盖全部初跑失败参数。未重跑全套。

## v2.3.2 发版记录（2026-12-17）

状态：**本地已发布**。沿用 M10 的校验性能优化，包版本由 `2.3.1` 升至 `2.3.2`，未扩展实现范围，未重跑 M10 测试。

- 审批前真实 MCP `rtree_publish(dry_run=true)` 核对通过；用户明确批准该预演后，仅执行一次同参数 `rtree_publish(dry_run=false)`，返回 `ok=true`。实际发布提交 `6df40fa4384e87e7665a9489a71ac78b5550d5da`，唯一父提交 `bb5c5da94f4bf63ce50329c5415d6fad56dc9134`，树 `f9fba35647a71955d9324088b3adf88fccdf2c6b`；67 个公开路径，新增 3、修改 4、删除 0，零违规。
- 本地 `repo-publish` 与轻量标签 `v2.3.2` 指向实际发布提交；轻量标签 `release-base/v2.3.2` 指向研发基线 `10c7ec1761e1c261c35b5b3711b7717de9998042`。发布后仅更新本次两份状态记录，不改变已获批来源和基线标签。远端状态以远端实际引用为准，未核验前不记作已推送。
