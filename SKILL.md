---
name: scientific-workflow-lab
description: 使用 scientific-workflow-lab 进行科研文献检索、全文获取、证据核查、实验设计、系统综述、基金申请、论文写作和模拟审稿。支持从文献构建可复用的领域知识手册和专业 Skill，按版本审计与增量更新，并为完整研究结论生成 HTML 阅读入口。
---

# Scientific Workflow Lab · 科研工作流

<!-- Codex，2026-12-17：公开版按技能根目录定位脚本、参考和手册。 -->

## 开始使用

以本文件所在目录为根目录定位资源。提供读者能实际访问的[教学手册](SCIENTIFIC_WORKFLOW_START_HERE.html)链接，简要说明当前任务和使用的工具。将用户提供的论文和其他附件作为研究资料处理，未发表材料和研究产物保存在授权的工作区内。

需要外部工具时，先查看[工具说明](references/integrations.md)，按当前权限选择可用路线。单篇核对和局部润色只执行相关步骤。

## 按任务选择流程

### 领域知识手册与专业 Skill（Codex，2026-12-03）

用户要求把一批论文或历史课题成果沉淀为可复用的领域知识、使用已有领域包、审计或增量更新时，先读 [领域构建流程](references/domain-builder.md)，再按需读数据合同、验收和应用路由。普通检索、精读、问答、写作或审稿沿原路线执行。

复用本项目已有候选书目、全文、页记录和证据，依次做身份核对、分层、试读、分批卡片、原文核验、跨文献综合、专业 Skill 导出和验收。用此技能目录下的 `scripts/domain_builder.py` 执行确定性环节。机械通过、语义审查和独立使用验收分别记录；部分覆盖的输出标明缺口。新版本单独保存，保留原 run、旧快照及审核记录。领域包为现有科研路线提供领域上下文；按来源版本和页节回查关键结论。安装到技能目录仅按用户明确要求执行。

### 公开全文直连与校验（Codex，2026-11-14）

对已选定的论文，OSTI（数字 ID、官方 URL 或 DOI）、OpenReview（公开 note ID/URL，
同时提供准确标题）、PLOS（10.1371 DOI）可调用 `scripts/lab_fulltext.py`。
使用 `python` 和明确的 CSV 输入表，`--output` 必须指向
本项目内不存在的新 run 子目录。每批最多 20 行，不自动批量下载未获用户授权的其他论文。
该脚本复用现有 requests/pypdf，不要求模型 Key，不安装新 MCP，不读取浏览器凭据。
OpenReview 仅尝试公开 PDF 直连，403/401/429 时停止并列入人工清单。
输出 `download_manifest.json`、兼容旧字段的 `fulltext_acquisition.csv`、原始元数据、PDF、
失败记录和 HTML 验收页；未知许可保持 unknown，不把公开可下载写成已获再分发许可。
只有结构有效且标题匹配的文件进入 `local_pdf_path`；标题启发式检查不是完整身份认证。
下载状态、结构校验、精读状态和证据审核分别保存，所有证据保持 unverified，后续仍需
MinerU/全文精读/证据卡审核，不自动回写旧 CSV、核心集、数据库或证据卡。
遇到访问受限时返回人工操作说明；不得为了通过验收改走其他受限端点或复制登录会话。

For an optional Research OS handoff, see [integration instructions](references/integrations.md).

Use [the grant workflow](references/grant/workflow.md) when the task is a full scientific grant proposal, funder guide parsing, candidate direction generation, evidence-backed proposal drafting, or deep proposal research.

Use `paper-search-mcp` when the user asks to search papers, find literature, retrieve DOI/metadata, download OA papers, or build a candidate literature pool.

During broad literature discovery, also use `grok-orchestrator` as an independent second route when the skill is locally available, the `grok` CLI exists, authentication/model discovery succeeds, and the run can be bounded and audited. This route is optional acceleration and coverage expansion, not a dependency: when any prerequisite is missing or Grok fails, record the reason and continue with Codex plus `paper-search-mcp` without blocking the scientific workflow.

Use `MinerU` when the user provides PDF, DOCX, image, scanned materials, or asks to parse files into Markdown/JSON before analysis.

Use `paper-qa` when the user has a local corpus and asks questions, asks for claim checking, asks what the papers support, or needs evidence-grounded answers.

Use `litstudy` when the user needs bibliometrics, topic maps, publication-year trends, author/institution/source analysis, or field-map summaries.

Use `gpt-researcher` when the task needs broad web research, open-source ecosystem discovery, policy or technical background, or multi-source web synthesis.

Use `academic-research-suite` when the task needs research question refinement, Socratic paper-topic scoping, systematic review or meta-analysis protocol planning, manuscript review, simulated peer review, editorial decision letters, citation or integrity checks, end-to-end research-to-paper pipelines, experiment planning, reproducibility validation, or statistical interpretation planning.

Use `research-writing-skill` when the task needs long-form drafting, chapter structure, section architecture, literature-to-section writing, or multi-section rewriting.

Use `academic-writing-assistant` when the text already exists and needs polishing, translation, terminology consistency, title optimization, reviewer response, or conservative academic naturalization.

Use Vale with a locally configured style profile when available. Otherwise perform a manual style review and state its scope.

Use `awesome-ai-research-writing` as a prompt reference library, not as an authoritative evidence source or runtime engine.

## Conflict Rules

If `paper-search-mcp` and `gpt-researcher` both seem useful, use `paper-search-mcp` for paper-specific evidence and `gpt-researcher` for broad context only.

If `academic-research-suite` overlaps with executable tools, use it for workflow design, review protocol, integrity gates, and reviewer logic; use `paper-search-mcp` for discovery, `MinerU` for parsing, `paper-qa` for local corpus answers, `litstudy` for bibliometrics, `gpt-researcher` for broad web synthesis, and `Vale` for deterministic style linting.

If `MinerU` and `paper-qa` overlap, parse difficult documents with `MinerU` first, then index or query with `paper-qa`.

If `research-writing-skill` and `academic-writing-assistant` overlap, use `research-writing-skill` for structure and first draft, then `academic-writing-assistant` for paragraph-level refinement.

If `Vale` flags wording that is scientifically necessary, keep the wording and explain why.

## Optional Codex–Grok Literature Route

For broad-search-then-converge stages, preflight the optional Grok route before search begins:

1. confirm that `grok-orchestrator` is available;
2. confirm that the local `grok` executable exists;
3. run live model discovery as required by `grok-orchestrator`;
4. use Grok only when discovery returns an eligible model and invocation can be audited.

When available, give Codex and Grok the same research scope, query families, date cutoff, inclusion/exclusion rules, evidence hierarchy, output schema, and target counts. Keep the two routes independent until each has completed its own candidate pool and core list. Do not let either route read the other route's result before the blind stage closes.

After both routes finish, normalize DOI/title/year, deduplicate versions, validate metadata, compare overlap and omissions, and re-screen the union. Do not treat a mechanical union as a core list. Produce one downstream source of truth named `MERGED_CORE_PAPERS.md`; preserve route-specific artifacts for audit. If Grok is unavailable, still create `MERGED_CORE_PAPERS.md` from the Codex result and record `codex_only` plus the fallback reason in `literature_route_status.json`.

Use Grok run directories, reports, status files, discovery snapshots, watchdogs, review, and acceptance exactly as required by `grok-orchestrator`. Authentication, missing CLI, missing skill, model discovery failure, quota, network, or task failure must never erase the Codex route or prevent it from finishing.

## Core Literature HTML and Priority Full Text

After core-paper convergence, include a standalone `html/core_papers.html` page in the final HTML set. Render all merged core papers in a readable table with at least: paper citation, publicly verified information, direct constraint on the current project, evidence level, DOI/publisher link, OA/full-text link when available, local-file link when downloaded, and the next retrieval action. The page must visually distinguish full text, official abstract, metadata only, and manual-access-required states.

Offer the user a clear choice to batch-download the broader core set or download papers manually. Do not automatically bulk-download every core paper unless the user asks. The highest-relevance subset is different: select 3–8 priority papers, automatically attempt lawful OA-first retrieval for each, and record every attempt in `fulltext_acquisition.csv`.

For every successfully downloaded priority paper, validate that the file is a readable PDF, parse it, read the full available text, and create one detailed report under `deep_reads/`. Cover the research question, model/assumptions, method, experiment/data, metrics/results, claimed innovation, independent novelty assessment, strengths, weaknesses, reproducibility, direct constraints on the project, and page/section evidence. If parsing is incomplete, label the report partial rather than claiming a full read.

For every priority paper that cannot be downloaded lawfully, create or update `FULLTEXT_MANUAL_ACTION_REQUIRED.md` and show the same warning prominently in the HTML. Include DOI, publisher page, why the paper is essential, attempted routes, requested filename, and a direct instruction for the user to download and upload the PDF to Codex. Metadata or second-hand abstracts may narrow risk but must not substitute for full-text method or performance evidence.

## Mandatory Final HTML Delivery

When a research run reaches final conclusions, a complete proposal reference draft, a research-direction decision, a systematic-review conclusion, or another comparable final deliverable, keep Markdown or the structured evidence files as the source of truth and also create a human-readable HTML delivery set.

Do not impose this gate on intermediate searches, single-paper reading, corpus parsing, local claim checks, or paragraph-level polishing unless the user asks for HTML.

The final HTML delivery set must include:

1. one clearly named entry page such as `IMPORTANT_CONCLUSIONS_START_HERE.html`;
2. standalone UTF-8 HTML pages for the 3–8 artifacts most important to human decision-making;
3. a recommended reading order and short explanation of what each page is for;
4. cross-page navigation, readable tables, responsive layout, and print-friendly styling;
5. a visible evidence-boundary or remaining-risk statement;
6. links back to authoritative source artifacts and to `SCIENTIFIC_WORKFLOW_START_HERE.html`.
7. `html/core_papers.html` whenever the run created a core-paper set;
8. `html/priority_papers_deep_read.html` whenever priority papers were selected, including download status, manual-action warnings, and links to completed deep-read reports.

Prefer conclusion-bearing artifacts such as the completion report, main research plan or reference draft, candidate-direction comparison, claim verification, risks/counterevidence, and selected concept cards. Do not dump raw literature pools or all machine-readable evidence cards into the primary reading path unless the user asks for them.

Before declaring the run complete, verify that every selected HTML file exists, the entry page links to all selected pages, local links resolve, UTF-8 text has no replacement characters, and the pages render without browser-console errors when browser checking is available. If visual browser checking is unavailable, record that limitation and still perform structural link and encoding checks.

If the user explicitly requests no HTML or a machine-only output, follow the user's requested format and record the exception.

## Delivery

Report the route, scope, sources, unresolved evidence and next action. Link actual deliverables and the [teaching manual](SCIENTIFIC_WORKFLOW_START_HERE.html). Use the language of the researcher. Keep local file paths and personal data out of public examples.
