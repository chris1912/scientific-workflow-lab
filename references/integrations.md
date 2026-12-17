# 工具与可选集成

<!-- Codex，2026-12-17：公开分发版的资源定位和使用范围。 -->

在技能根目录运行示例。先用 `python scripts/research_records.py probe` 查看本机模块，再根据任务调用可用工具。探测只反映模块或命令能否找到。需要联网、账户、外部模型或向第三方传送材料时，按实际授权范围执行。

## 随包工具

| 入口 | 使用方式 |
| --- | --- |
| [领域构建](../scripts/domain_builder.py) | `python scripts/domain_builder.py RUN import --inputs papers.csv --output domain/records.json --dry-run`。把 RUN 换成已有研究目录，详见[字段合同](domain-contracts.md)。 |
| [书目与证据](../scripts/research_records.py) | 命令顺序为 `python scripts/research_records.py normalize RUN --inputs papers.csv --output normalized.json`。另有 stats、index、query、gate、html。 |
| [全文获取](../scripts/lab_fulltext.py) | `python scripts/lab_fulltext.py grant-workspace/selected.csv --output grant-workspace/runs/batch-01`。输出必须是技能根目录内尚未存在的目录。 |
| [PDF 验收](../scripts/pdf_validation.py) | 获取脚本自动调用。结构与首页题名匹配通过后，仍需检查文章版本、作者和内容。 |

### 全文输入

创建 UTF-8 CSV，首行为 `route,identifier,title,doi`，每批 1–20 行。标题含逗号时按 CSV 标准加双引号。OSTI 可用数字 ID、官方记录链接或 DOI。OpenReview 需公开 note ID 或论坛链接及准确题名。PLOS 使用已映射期刊的 DOI。确认目标与来源后再运行。受限或不匹配的记录进入人工清单。原始请求记录、路径和下载材料仅供项目内部使用。

### 数据衔接

- 以[候选表](grant/templates/candidate_literature_pool.csv)记录检索来源和筛选决定。脚本合并候选后，按题名和版本复核冲突。
- 对照[页级与卡片字段](domain-contracts.md)补齐 source_id、source_sha256、locator 和来源版本。基金模板里的自由文本证据卡要先完成字段映射，才可用于机械检查。
- 统计只解释当前样本。命令输出的 PASS 只覆盖相应机械条件。证据的语义审查需注明审查者、依据和时间，人工确认单独记录。
- HTML 模板中的标记、相对链接和计数需要按实际 run 填充。结论页与权威源保持对应，公开分享前检查本地路径和资料许可。

## 可选工具

| 任务 | 已安装时可用 | 缺少该工具时 |
| --- | --- | --- |
| 发现、查新 | paper-search-mcp、GPT Researcher | 用获准检索工具查原始来源，记录检索式、日期、纳排和不可访问项 |
| 独立第二路线 | grok-orchestrator | 记录 codex_only 及原因，按单路线完成筛选 |
| PDF 与语料问答 | MinerU、paper-qa | 用已安装的 PDF 解析器或宿主阅读工具，保留页码和未覆盖部分。SQLite FTS5 可做词汇检索 |
| 文献计量 | litstudy | 用 stats 做样本计数，合作网络需要真实作者及关系数据 |
| 研究设计与模拟评审 | academic-research-suite | 逐项核对问题、假设、基线、对照、统计、数据泄漏及反证。每个问题给出原文位置、影响和最小修订建议 |
| 起草与润色 | research-writing-skill、academic-writing-assistant、Vale | 先确定章节目标和证据，再改段落。保留数字、单位、语气强度与局限。没有 Vale 时标注人工或模型文风复核 |
| 审稿回复 | 已配置的学术写作助手 | 按审稿意见原序列出已改事项、实际章节、仍缺证据及收窄的结论。模拟评审须说明性质 |

## Research OS 交接

另有兼容 Research OS 和 `lab_bridge.py` 时，按目标项目编号导出到新的 JSONL，保留来源资产、页、片段和原句。导回时只创建可定位的待审候选。按已安装版本的说明使用 export、parse、search 和 import。用户明确确认原始来源后，才能将选中的论文加入相应项目。缺少桥接程序时交付待审文件，并记录尚未完成的操作。
