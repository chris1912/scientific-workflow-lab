# Final Important-Conclusion HTML Delivery

Codex annotation: Template created by Codex on 2026-07-19 for `grant-proposal-deep-research`.

## Delivery scope

- Run ID:
- Entry page: `IMPORTANT_CONCLUSIONS_START_HERE.html`
- HTML directory: `html/`
- Authoritative source format: Markdown and structured evidence artifacts
- HTML purpose: human reading and decision support, not a replacement for source artifacts

## Selected conclusion artifacts

| Reading order | Source artifact | HTML output | Why it matters to the reader | Included |
|---:|---|---|---|---|
| 1 | completion report or executive conclusion | `html/final_workflow_report.html` | States the final direction, completion boundary, and immediate actions | yes/no |
| 2 | `drafts/final_reference_draft.md` | `html/main_research_plan.html` | Presents the complete recommended research plan | yes/no |
| 3 | `candidate_directions.md` | `html/candidate_directions.html` | Explains the direction comparison and selection | yes/no |
| 4 | `MERGED_CORE_PAPERS.md` | `html/core_papers.html` | Lists merged core papers, verified constraints, evidence levels, and full-text actions | required after literature discovery |
| 5 | `priority_papers.md`, `fulltext_acquisition.csv`, and `deep_reads/` | `html/priority_papers_deep_read.html` | Shows priority ranking, retrieval status, and full-text deep-read conclusions | required after literature discovery |
| 6 | `claim_verification.md` | `html/claim_verification.html` | Separates supported, conditional, and unsafe claims | yes/no |
| 7 | `risks_and_counterevidence.md` | `html/risks_and_counterevidence.html` | Shows counterevidence, stop conditions, and route switches | yes/no |
| 8 | concept cards or another decision-critical conclusion | `html/<descriptive-name>.html` | Preserves a meaningful alternative without exceeding the page limit | yes/no |

## Required entry-page content

- [ ] Collection title and run context
- [ ] Recommended main conclusion
- [ ] Most important evidence limitation
- [ ] Recommended reading order
- [ ] Short purpose statement for every linked page
- [ ] Link to every selected HTML page
- [ ] Link to `SCIENTIFIC_WORKFLOW_START_HERE.html`

## Page requirements

- [ ] UTF-8 declaration
- [ ] Responsive local-reading layout
- [ ] Print-friendly CSS
- [ ] Cross-document navigation
- [ ] Per-page heading navigation for long documents
- [ ] Readable table overflow behavior
- [ ] Link to the authoritative source artifact
- [ ] Visible evidence boundary or remaining-risk statement
- [ ] No network dependency required for basic reading

## Literature-page requirements

- [ ] `html/core_papers.html` contains every record in `MERGED_CORE_PAPERS.md`
- [ ] Each core-paper row shows verified information, direct project constraint, evidence level, DOI/publisher link, and full-text action
- [ ] OA/full-text and local-file links are present when available
- [ ] Core-paper page offers explicit Codex batch-download and manual-download choices without starting bulk download automatically
- [ ] `priority_papers.md` ranks 3–8 papers, or documents why fewer than 3 exist
- [ ] Every priority paper has an acquisition record in `fulltext_acquisition.csv`
- [ ] Every successfully downloaded priority paper has a completed report under `deep_reads/`
- [ ] Every unresolved priority paper appears prominently in `FULLTEXT_MANUAL_ACTION_REQUIRED.md`
- [ ] `html/priority_papers_deep_read.html` distinguishes downloaded/read, abstract-only, and manual-action-required states

## Verification

- [ ] Entry page exists
- [ ] Every selected page exists
- [ ] Entry page links to every selected page
- [ ] All local links resolve
- [ ] No Unicode replacement character (`U+FFFD`) appears
- [ ] Browser console reports zero errors when browser checking is available
- [ ] Desktop layout inspected
- [ ] Narrow-screen layout inspected or recorded as skipped
- [ ] Final user-facing response contains a clickable absolute link to the entry page

## Exceptions and remaining risks

- HTML exception explicitly requested by user:
- Browser or printing checks skipped:
- Scientific evidence limitations that must remain visible:
- Other notes:
