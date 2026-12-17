# 领域数据合同与命令

需要 Python 3.10+ 和支持硬链接的本地文件系统。Python 3.12 起可识别 Windows junction，Windows 推荐使用 3.12+。PDF 提取按实有环境使用 PyMuPDF 或 pypdf；导入、机械验收和导出本身使用标准库。所有数据路径相对已有科研 run 根，无符号链接。JSON/JSONL 使用 UTF-8。可复用现有候选 CSV、规范 JSON、来源清单、页提取和证据 JSONL；旧证据缺少正式的版本/原页绑定时按未完成处理。领域包为新派生产物。

```powershell
# 从 scientific-workflow-lab 项目根运行，替换示例 run 目录和输入名。
$python = (Get-Command python).Source
$cli = '.\scripts\domain_builder.py'
$run = '.\grant-workspace\runs\my-run'
$taskArgs = @('-B', $cli, $run, 'import', '--inputs', 'candidate_literature_pool.csv',
              '--output', 'domain/records.json', '--dry-run')
& $python @taskArgs
$taskExit = $LASTEXITCODE
```

其余操作用相同的前三个参数 `-B <脚本> <run>` 加下面的子命令和参数。导入预览确认后去掉 `--dry-run`；已有计划的 `domain.id` 要与生成 Skill 的目录名一致。

```text
extract-pages --input sources/paper.pdf --source-id SRC-1 --output corpus/paper.jsonl
audit --input domain/plan.json --output domain/v1-audit.json
stats --input domain/plan.json --output domain/v1-stats.json
export --input domain/plan.json --output domain/v1/knowledge
build-skill --input domain/plan.json --output domain/v1/my-domain
check-skill --input domain/v1/my-domain
sync --input domain/plan-v2.json --previous domain/v1-audit.json --output domain/v2-delta.json
install --input domain/v1/my-domain --output isolated/my-domain --dry-run
rollback --input domain/v1/my-domain
```

同一输出路径只有相同内容才能复用；更新改用新路径。使用 `normalize/deduplicate` 可调用相同导入与身份规则。使用 `schema-validate/card-validate/evidence-validate/qa-report` 获得聚合或分项报告。状态检查 ERROR 返回 2，FAIL 返回 3，PARTIAL 需读取报告。install 只验证或复制到 run 内指定目录；rollback 只验证并返回选中的旧快照。宿主安装按用户明确授权另行操作。

## 文献、来源和页

- 数据输入选文献清单或 PDF/文档目录。DOI、URL、arXiv 清单只接入书目线索，解析身份和下载走现有宿主链。文件夹扫描中题名来自文件名，供待核记录。BibTeX 标准导出可用内置解析器。含宏或非普通结构，使用已配置解析器或转 RIS/CSL JSON。Zotero 不需要账户密钥或本地接口。
- `canonical_work_id/version_id` 从强标识及明确版本标签生成。不同 DOI 保留。相同 DOI 的 title/authors/year 等冲突保留。无强标识且字段缺失，弱记录留待核对。不同类型或版本关系可在 `version_relationships` 标记，附类型、两端 version_id、依据及审查状态。
- `legacy_aliases` 把旧编号映射到稳定记录，重复别名保留候选并要求消歧。已生成的 P 编号按各自旧 run 解释。已有结构化观察、分类、阅读与核验状态保持原始记录；迁移结果保留来源输入哈希。下一个快照可继续引用原 PDF 与页 JSONL。
- 源条目字段为 id、path、sha256、record_id、version_id、page_count，以及可选 url、license、visibility。源绑定须先核对论文身份。每条页记录复用 source_id/source_path/source_sha256/page/text，建议增加 locator_kind、printed_page、layout_text、extraction_status、表图公式复核状态。PDF 页序与文本虚拟段落明确区分。旧项目中文页索引命令依然可用。
- 直接解析支持 PDF 与 UTF-8 文本/Markdown/TeX。Office、HTML、XML、扫描与复杂公式表格保留原件，经现有解析路线提交页或节记录；Zotero 导出的本地或私有路径不直接联网访问。

## 领域计划结构

`domain` 保存 id（连字符小写）、title、version、scope。 `records` 指向导入快照。 `sources/pages/cards/evidence/claims` 可内联列表或指向兼容 JSON/JSONL。使用 `research_coverage_limits` 明确样本盲区。续作保存 `previous_audit`、`resolved_reviews`（每项 reviewer/reviewed_at/rationale）。只有有明确授权的派生范围才加 `shareable_derived_content:true` 并用 `--shareable` ，来源与文献都须明确 public。

- 卡片含 card_id、record_id、version_id、discipline、planned_level、reading_level、reading_scope、unread_scope。L2+ 填 `sections` 的 identity、research_question、contributions、method、experiment、results、limitations、reuse、writing、evidence，并附 `evidence_ids`。L4 附复现材料路径。按学科填写 `discipline_fields`，无信息用 unknown/not_applicable。见[学科模板](../assets/domain_templates/discipline-fields.json)。
- 证据含 evidence_id、record_id、version_id、source_id、source_sha256、source_locator（page、kind 与必要图表节）、原文锚点 original_quote。兼容旧项目的 locator、evidence_level、quote_or_summary，未提供的新字段保持不完整。提供 `quantities`（kind 为 scalar、range、interval 或 uncertainty，每项 values 数值文本列表、unit），或 structured_value + unit。单位为原口径，匹配完整单位、符号与数值，不自动换算。复杂表格应附 page.table_cells 的 table_id/row/column/text，与原页核查。模型或专家的语义审核用 semantic_review.status/reviewer/reviewed_at/rationale。声明记录需先读原文与命题语境。
- Claim 含 claim_id、kind（fact、interpretation、proposal、unknown）、text、evidence_ids。重要结论应是结构化 Claim，手册 notes 用于范围和方法说明。`modules` 以手册名为键，含 claim_ids 和可选 notes。范围、范式、方法、数据指标、实验协议、基线、空白、构思、写作、评审、统计、前沿、冲突分别可索引。
- taxonomy 含 version、terms（id、name、field、definition、aliases、distinct_from、依据与双语名称）以及可选 discipline_schemas。卡片受控字段 areas、routes、methods、datasets、platforms、baselines、metrics、protocols、limitations、applications、problem_types、experiment_types。按文献版本计分母，每版本同标签只计一次。
- 导出包含原始文献公开入口、版本和哈希、手册、质量报告及文件完整性清单。原始全文、页文本、精确引文与本地源路径留在授权运行记录。直接回查通过原项目或公开入口，重取文件时确认版本及哈希。已更正与撤稿的旧结论保留历史版本，当前版本记录待复核依赖。
