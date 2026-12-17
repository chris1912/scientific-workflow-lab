# 最相关论文与全文优先队列

Codex annotation: Template created by Codex on 2026-07-19 for automatic OA retrieval and full-text deep reading.

## 选择标准

从 `MERGED_CORE_PAPERS.md` 选择 3–8 篇，而不是只按引用数排序。综合考虑：

- 与当前系统、对象、观测配置或科学问题的直接相似度；
- 对创新性的威胁或约束强度；
- 方法能否直接迁移到理论、算法或实验；
- 近年竞争态势；
- 当前证据缺口是否必须靠全文消除；
- 取得全文后是否会改变方向决策。

## 优先论文表

| 优先级 | 论文 | DOI/稳定链接 | 直接相似度 | 创新约束 | 方法迁移价值 | 证据缺口 | 全文状态 | 本地路径 | 深读报告 | 下一步 |
| ---: | --- | --- | ---: | ---: | ---: | --- | --- | --- | --- | --- |
| P01 |  |  | 1–5 | 1–5 | 1–5 |  | pending |  |  | OA-first 自动获取 |

## 自动获取规则

1. 优先使用用户已提供的本地 PDF。
2. 依次尝试出版社 OA、arXiv/PMC/CORE/OpenAIRE/HAL/Zenodo/机构仓储/作者稿、配置可用时的 Unpaywall。
3. 遇到付费墙、登录、CAPTCHA 或限制访问立即停止，不绕过控制。
4. 成功 PDF 写入 `fulltext/priority/` 并记录到 `fulltext_acquisition.csv`。
5. 失败论文写入 `FULLTEXT_MANUAL_ACTION_REQUIRED.md` 并在 HTML 顶部醒目标示。

## 决策影响

- 哪些论文取得全文后可能推翻当前创新点：
- 哪些论文主要用于方法迁移：
- 哪些论文只用于背景，不应占用优先下载名额：

