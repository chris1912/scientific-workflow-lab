# 检索策略与关键词扩展表

Codex annotation: Template created by Codex on 2026-07-06.

Codex annotation: Updated by Codex on 2026-07-19 for optional blind Codex–Grok dual-route retrieval.

## 检索目标

- 当前阶段：
- 主候选方向：
- 需要验证的关键问题：
- 检索截止日期：

## 双路能力预检

| 检查项 | 结果 | 证据/版本 | 对本次路线的影响 |
| --- | --- | --- | --- |
| Codex 文献路线 | available/unavailable |  |  |
| `grok-orchestrator` skill | available/unavailable |  |  |
| `grok` CLI | available/unavailable |  |  |
| Grok live discovery/auth/model | pass/fail/not-run |  |  |
| 最终模式 | `codex_grok_parallel` / `codex_only` / `codex_only_after_grok_failure` |  |  |
| 降级原因 |  |  |  |

将结构化结果同步写入 `literature_route_status.json`。Grok 条件不足时直接继续 Codex-only，不阻塞检索。

## 同一任务简报

Codex 与 Grok 必须使用相同的研究对象、问题、查询族、日期截止、纳排标准、主题门槛、证据等级、目标数量和输出字段。两条路线完成前互不读取对方候选池或核心清单。

## 检索轮次

| 轮次 | 目的 | 工具/来源 | 预期产物 |
| --- | --- | --- | --- |
| 1 | 指南关键词宽检索 | Codex + paper-search-mcp；可用时并行 Grok | 路线独立候选池 |
| 2 | 候选方向扩展检索 | Codex/Grok 独立扩展；litstudy 辅助 | 路线独立核心清单与方向证据 |
| 3 | DOI/题名/版本核验与引文追溯 | Crossref/OpenAlex/出版社/机构仓储 | 可追溯元数据与全文状态 |
| 4 | 双路合并与反向核验 | Codex 后验验收；paper-qa | `MERGED_CORE_PAPERS.md`、反证与风险 |

## 关键词扩展

| 类型 | 中文词 | 英文词 | 用途 | 备注 |
| --- | --- | --- | --- | --- |
| 指南原词 |  |  |  |  |
| 同义词 |  |  |  |  |
| 上位概念 |  |  |  |  |
| 邻近方向 |  |  |  |  |
| 跨学科扩展 |  |  |  |  |
| 排除词 |  |  |  |  |

## 推荐查询

| 查询编号 | 查询语句 | 来源 | 目标数量 | 备注 |
| --- | --- | --- | ---: | --- |
| Q1 |  |  |  |  |

## 收敛规则

- 候选文献池目标：
- 核心文献筛选标准：
- 何时扩展关键词：
- 何时停止检索：

## 双路合并规则

- DOI、题名、年份、HTML 实体和标点如何规范化：
- 预印本/会议/期刊版本如何处理：
- route-only 论文重新筛选标准：
- 核心并集为何不能机械全收：
- `MERGED_CORE_PAPERS.md` 的最终责任人：Codex 后验验收。

## 来源分布检查

记录不同数据库、期刊/会议、年份、学派、国家/地区或应用场景的覆盖情况。
