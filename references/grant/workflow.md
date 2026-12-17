---
name: grant-proposal-deep-research
description: Build a guide-first deep-research workflow for scientific grant proposal reference drafts and finish with a human-readable HTML conclusion set. Use when the user asks to write a grant/research proposal from a project guide, generate proposal directions, create a proposal reference draft, perform deep proposal research, or says "启动科研申请书深研工作流".
---

# Grant Proposal Deep Research

Codex annotation: Created by Codex on 2026-07-06 for the `scientific-workflow-lab` project.

Codex annotation: Updated by Codex on 2026-07-19 to add the mandatory final important-conclusion HTML delivery gate.

Codex annotation: Updated by Codex on 2026-07-19 to add optional parallel Grok literature discovery, merged core-paper delivery, and priority-paper full-text acquisition/deep reading.

## Start Manual

Read the [teaching manual](../../SCIENTIFIC_WORKFLOW_START_HERE.html) and [integration notes](../integrations.md). Paths to templates are relative to this document. Run scripts from the skill root. For unavailable external tools use the documented fallback and record any resulting coverage gaps.

## Trigger

Use this skill when the user wants a scientific proposal workflow, especially when they provide a project guide, funding call, research direction, background, purpose, keywords, or ask for a complete proposal reference draft.

Do not force this full workflow for simple polishing, single-paper reading, ordinary web search, or local edits to one already-written section. Use a lighter tool and explain why.

When you auto-detect this skill, tell the user first:

```text
我判断这个任务适合进入科研申请书深研工作流。
我会先按 scientific-workflow-lab 使用手册确认路线，再按 guide-first 深研流程推进。
```

## Operating Model

V1 is agent-first and deep-research-first. The goal is not a submission-ready file, but a high-quality reference draft that can inspire, challenge, and accelerate human judgment.

If the user provides only a guide, infer candidate research directions from the guide. If the user also provides research background, purpose, keywords, or existing materials, use them to narrow the direction.

Always label inferred content, weak evidence, and items needing human confirmation. Do not invent budgets, institutional commitments, ethics approvals, personal CVs, or submission facts.

## Workflow

1. Create a run folder under `grant-workspace/runs/<run_id>/`.
2. Parse the guide and inputs into `guide_decomposition.md` using `templates/guide_decomposition.md`.
3. Generate 3 candidate directions and score them in `candidate_directions.md` using the priority: guide fit, scientific-question clarity, literature gap and innovation potential, feasibility, proposal writability.
4. Build `search_strategy.md`, then use broad search before convergence.
5. Preflight the optional Grok route and write `literature_route_status.json`; start a blind Codex route and, only when all prerequisites pass, an independent Grok route using the same bounded brief.
6. Let Codex create `codex_candidate_literature_pool.csv` and `codex_core_papers.md`; let Grok create its route-specific pool and core list inside the audited Grok run directory without reading Codex results.
7. Normalize, validate, deduplicate, compare, and re-screen both routes. Create canonical `candidate_literature_pool.csv`, `MERGED_CORE_PAPERS.md`, compatibility `core_papers.md`, and `literature_comparison_metrics.json`. For Codex-only fallback, produce the same canonical artifacts and record the reason.
8. Select at least 20 merged core papers unless the guide is unusually narrow and the reason is recorded. Generate `html/core_papers.html` from the merged list using the screenshot-like evidence/constraint/status table contract below.
9. Rank 3–8 most relevant papers in `priority_papers.md`, automatically attempt lawful OA-first full-text retrieval, save successful PDFs under `fulltext/priority/`, and record all attempts in `fulltext_acquisition.csv`.
10. For every downloaded priority PDF, parse and read the complete available text, then write one detailed report under `deep_reads/`. For failures, create `FULLTEXT_MANUAL_ACTION_REQUIRED.md` with explicit user actions and requested filenames.
11. Create at least 60 evidence cards in `evidence_cards.jsonl`, using full-text page/section evidence when available and clearly weaker labels otherwise.
12. Produce `field_map_summary.md` with litstudy-style topic, trend, source, author, institution, and gap notes.
13. Produce `claim_verification.md` and `risks_and_counterevidence.md` when possible; these are recommended but not hard gates.
14. Draft one complete reference proposal for the best direction using `final_reference_draft.md`.
15. Draft two short concept cards for unselected directions using `concept_card.md`.
16. Copy `templates/html_delivery_checklist.md` into the run, select the important conclusion artifacts, and generate one HTML entry page plus standalone pages including the core-paper list and priority-paper deep-read status.
17. Verify the HTML set before final delivery and link the entry page in the final user-facing response.

## Tool Routing

- Use `paper-search-mcp` for broad paper discovery, DOI lookup, metadata, and open-access PDF retrieval.
- Use `grok-orchestrator` for the independent literature route only after its skill, CLI, live discovery, and audit prerequisites pass. Grok is optional; never block or weaken the Codex route when it is unavailable.
- Use `MinerU` for parsing project guides, PDFs, DOCX files, and scanned materials into Markdown/JSON-like machine-readable text.
- Use `paper-qa` for local-corpus evidence QA and claim checking.
- Use `litstudy` for bibliometrics, topic distributions, author/institution/source patterns, and field-map summaries.
- Use `gpt-researcher` for multi-source synthesis, deep research orchestration, and report drafting.
- Use `awesome-ai-research-writing` style prompts for Chinese academic prose, logic checks, reviewer perspective, and de-AI polishing.
- When the workflow enters long-form drafting or section rewrites, read `../integrations.md` and route to `research-writing-skill`.
- When the workflow enters paragraph-level polishing, translation, terminology consistency, or reviewer-response writing, read `../integrations.md` and route to `academic-writing-assistant`.
- Before presenting a draft, follow the style review in [integration notes](../integrations.md). Use the grant-specific Vale profile when configured.

## Dual-Route Literature Discovery Protocol

The dual route exists because independent search systems follow different query expansions and citation paths. Its purpose is coverage and error discovery, not voting by paper count.

### Capability preflight and fallback

Write `literature_route_status.json` before search with these fields: `codex_route`, `grok_skill_available`, `grok_cli_available`, `grok_discovery_ok`, `grok_model`, `selected_mode`, `fallback_reason`, `started_at`, and `cutoff_date`.

Select `codex_grok_parallel` only when the Grok skill is available, `grok` resolves locally, live discovery succeeds, and an eligible model is returned. Otherwise select `codex_only`, state the precise reason, and continue immediately. Do not repeatedly retry, trigger login, or ask the user to install Grok in the middle of a scientific run unless the user explicitly requests setup.

If Grok starts but later fails, keep its original logs and status for audit, set the scientific route to `codex_only_after_grok_failure`, and continue. Merge partial Grok records only when DOI/title metadata and screening provenance can be independently validated; otherwise exclude them from the canonical pool.

### Blind same-brief execution

Build one bounded search brief from `guide_decomposition.md`, `candidate_directions.md`, and `search_strategy.md`. Give both routes the same:

- research object, scientific questions, date cutoff, and exclusions;
- query families and permitted synonym/citation expansion;
- target candidate/core counts and theme minima;
- evidence levels and full-text caution rules;
- CSV/Markdown schemas and DOI/title verification requirements.

Codex must finish and hash its own candidate/core artifacts before reading Grok results. Grok must be forbidden from reading Codex candidate, core, evidence, risk, or conclusion artifacts before its review flag. Use the dated run artifacts, discovery gate, watchdog, status/report/flag, Codex review, and acceptance rules from `grok-orchestrator`.

### Merge and acceptance

Normalize DOI strings, HTML entities, punctuation, years, titles, and preprint/conference/journal versions. Verify DOI-title agreement through authoritative metadata where possible. Calculate overlap, route-only records, union, and theme coverage, then re-screen route-only papers for relevance.

`MERGED_CORE_PAPERS.md` is the downstream authority. Do not promote every union record. Preserve papers that define the target problem, constrain novelty, provide a required method, supply counterevidence, or change experimental design. Record provenance (`both`, `codex_only`, `grok_only`) and why every route-only paper was retained or rejected. Copy or summarize the accepted merged set into `core_papers.md` only for compatibility with older downstream steps.

## Core-Paper HTML Contract

Use `templates/core_papers.md` as the source and `templates/core_papers_page.html` as the visual shell. The final `html/core_papers.html` must list every merged core paper and provide a table suitable for supervisor review.

Required columns:

1. paper citation with DOI and publisher links;
2. publicly verified information, limited to the available evidence level;
3. direct constraint on the current project or novelty claim;
4. current evidence level;
5. full-text/download action, including OA PDF, repository manuscript, local PDF, or manual-access requirement.

Use visible badges for `full_text_read`, `downloaded_pending_read`, `open_full_text`, `official_abstract`, `official_metadata`, and `manual_access_required`. Show counts for total core, OA/full-text available, locally downloaded, fully read, and manual action required. Include a copy-ready instruction that lets the user request batch OA download of the remaining core papers; do not perform that broad batch automatically without user choice.

## Priority-Paper Full-Text and Deep-Read Gate

Select 3–8 priority papers after the merged core list stabilizes. Rank them by direct system similarity, novelty threat, method transfer value, recency, evidence gap, and expected effect on the research decision. Use `templates/priority_papers.md`.

For each priority paper, automatically attempt lawful retrieval in this order:

1. already supplied/local PDF;
2. publisher open-access PDF;
3. source-native repository such as arXiv, PMC, Europe PMC, CORE, OpenAIRE, HAL, Zenodo, or an institutional/author manuscript;
4. Unpaywall when configured;
5. stop at a paywall, login, CAPTCHA, or restricted delivery and request the PDF from the user.

Use `paper-search-mcp` and its OA fallback tools when available. Use authorized sources and respect access controls. Save successful files to `fulltext/priority/` using stable priority IDs, verify PDF signatures/readability, and log source URL, DOI, access route, license/status, local path, checksum, attempt time, and failure reason in `fulltext_acquisition.csv`.

Codex，2026-11-14：OSTI/OpenReview/PLOS 可调用项目 `scripts/lab_fulltext.py`，在当前 run 下
使用新的 acquisition 子目录保存 PDF、官方元数据、校验和兼容 CSV。保留 priority_id，并将该
子目录相对当前 run 的路径用于后续引用；明确复核后再汇总到主获取表，不覆盖旧记录。
OpenReview 使用公开 PDF 入口。遇到登录、访问限制或限流时记录状态并请求人工补充。
仅检查前两页的标题/DOI线索，不自动标记全文已读或证据已审核；下载成功后继续完整精读。

Every successfully downloaded priority paper must receive a complete-text analysis using `templates/deep_read_report.md`. Read all extractable sections, tables, figure captions, limitations, and supplements available in the file. Cite page, section, table, or figure locations for concrete claims. A report is `full_text_read` only when coverage is complete enough to evaluate methods and results; otherwise mark `partial_text_read` and explain the missing pages or extraction failures.

Aggregate priority status into `html/priority_papers_deep_read.html`. Put unresolved items at the top in a high-contrast warning box and link `FULLTEXT_MANUAL_ACTION_REQUIRED.md`. The workflow may continue with available papers, but it may not make absolute novelty or detailed performance claims about unresolved priority papers.

## Final HTML Delivery Gate

The Markdown files remain authoritative because they are easier to audit, revise, diff, and trace to evidence. The final HTML set exists so supervisors, collaborators, and decision-makers can read the conclusions without navigating raw project files.

Select 3–8 conclusion-bearing artifacts. When literature discovery ran, reserve two slots for the merged core-paper page and the priority-paper deep-read page, then choose only the most decision-critical remaining artifacts from this default list:

- workflow completion report or executive conclusion, when present;
- `drafts/final_reference_draft.md`;
- `candidate_directions.md`;
- `claim_verification.md`;
- `risks_and_counterevidence.md`;
- `MERGED_CORE_PAPERS.md` rendered as `html/core_papers.html`;
- `priority_papers.md`, full-text acquisition status, and completed deep reads rendered as `html/priority_papers_deep_read.html`;
- at most the concept cards that materially affect the direction decision and still fit the 3–8 page limit.

Generate `IMPORTANT_CONCLUSIONS_START_HERE.html` at the run root and put the standalone pages in `html/`. Use a deterministic run-local builder when practical so later Markdown revisions can regenerate the pages.

Each HTML page must be UTF-8, standalone for local reading, responsive, print-friendly, and linked to the entry page, the other selected pages, its authoritative source artifact, and the lab teaching manual. The entry page must show a recommended reading order, concise purpose for every page, the selected main conclusion, and the most important evidence limitation.

Treat this as a final hard gate after writing and Vale review. Do not mark the deep-research workflow complete until:

- the entry page and every selected HTML page exist;
- the entry page links to every selected page;
- local links resolve and no UTF-8 replacement characters appear;
- browser rendering has no console errors when browser checking is available;
- the final response gives the user a clickable absolute path to the HTML entry page.

Use `templates/html_delivery_checklist.md` to record the selected sources, generated outputs, checks, exceptions, and remaining scientific risks.

## Writing Integration

Once the workflow moves from evidence gathering into writing or revision, load `../integrations.md` and choose the correct writing layer.

Use this default:

1. no section text yet: draft with `research-writing-skill`;
2. section text exists and meaning is mostly right: refine with `academic-writing-assistant`;
3. final human-facing text: lint with `Vale`, and prefer the grant-specific config for proposal drafts.

## Hard Gates

Before writing the full reference draft, check:

- `guide_decomposition.md` has at least 5 guide keywords or direction signals.
- `candidate_directions.md` has 3 scored candidate directions.
- `candidate_literature_pool.csv` has at least 80 records for unclear directions, or at least 50 for clear directions.
- `literature_route_status.json` records dual-route availability, selected mode, and any fallback reason.
- `MERGED_CORE_PAPERS.md` has at least 20 core papers unless a narrow-guide exception is documented; `core_papers.md` remains a compatibility artifact.
- `priority_papers.md` contains 3–8 ranked papers unless fewer than 3 relevant papers exist and the exception is documented.
- every downloaded priority PDF has a matching `deep_reads/` report and every unresolved priority paper appears in `FULLTEXT_MANUAL_ACTION_REQUIRED.md`.
- `html/core_papers.html` exists and includes evidence-level plus download/full-text actions.
- `evidence_cards.jsonl` has at least 60 evidence cards.

If a hard gate fails, continue research instead of drafting. If a soft artifact is thin, still draft but explain the limitation in the confirmation checklist.

## Template Use

Use the files in `templates/` as copy-ready structures for each run artifact.

Keep artifacts Markdown-first until the content stabilizes. Word/PDF packaging is a later formatting step, not the source of truth.

After the content stabilizes, the final important conclusions must also be packaged as the HTML delivery set described above unless the user explicitly declines HTML.
