"""Validate and assemble domain views over run-scoped research records."""

from __future__ import annotations

from collections import Counter
from itertools import combinations, product

from domain_evidence import keyed, page_map, record_for, semantic_state, validate_cards, validate_evidence
from domain_inputs import HASH, read_rows
from literature_identity import digest, text_key
from research_records import read_json

MODULES = {
    "domain_overview": "领域范围与覆盖", "paradigms": "研究范式", "methods_and_models": "方法与模型",
    "datasets_metrics": "数据与指标", "experimental_protocols": "实验协议", "benchmark_results": "基线与结果",
    "research_gaps": "待验证的研究空白", "idea_playbook": "构思和查新", "writing_style": "写作与论证",
    "reviewer_lens": "评审视角", "corpus_stats": "样本覆盖", "frontier": "前沿信号",
    "evidence_conflicts": "互相冲突或不宜合并的证据",
}

DISCIPLINES = {
    "ai-ml": ["task", "data_split", "baseline", "training_setup", "metrics", "compute"],
    "systems-software": ["architecture", "workload", "baseline", "hardware", "latency", "artifact"],
    "physics-math": ["model", "equations", "boundary_conditions", "assumptions", "proof_or_validation"],
    "electromechanical-control": ["model", "coordinate_frame", "boundary_conditions", "hardware", "calibration", "identifiability"],
    "robotics-sensing": ["coordinate_frame", "sensor", "ground_truth", "calibration", "latency", "generalization"],
    "biomedical-devices": ["population", "reference_standard", "protocol", "endpoint", "uncertainty", "ethics_status"],
    "experimental-science": ["hypothesis", "sample", "control", "protocol", "measurement", "statistics"],
}

FIELDS = ("areas", "routes", "methods", "datasets", "platforms", "baselines", "metrics", "protocols",
          "limitations", "applications", "problem_types", "experiment_types")


def load_project(root, name):
    plan = read_json(root, name)
    if not isinstance(plan, dict) or not isinstance(plan.get("domain"), dict):
        raise ValueError("INVALID_DOMAIN_PLAN")
    for field in ("id", "title", "version", "scope"):
        if not isinstance(plan["domain"].get(field), str) or not plan["domain"][field].strip():
            raise ValueError("DOMAIN_FIELD_REQUIRED:" + field)
    corpus = read_json(root, plan["records"])
    records = keyed(corpus["records"], "record_id")
    if not records:
        raise ValueError("DOMAIN_CORPUS_EMPTY")
    for row in records.values():
        if not isinstance(row.get("canonical_work_id"), str) or not isinstance(row.get("version_id"), str):
            raise ValueError("DOMAIN_CORPUS_REQUIRES_IDENTITY_MIGRATION")
    aliases = corpus.get("legacy_aliases", {})
    collections = {
        "sources": "id", "cards": "card_id", "evidence": "evidence_id", "claims": "claim_id",
    }
    project = {key: keyed(_input(root, plan, key), id_key) for key, id_key in collections.items()}
    project["pages"] = page_map(_input(root, plan, "pages"))
    project.update(plan=plan, corpus=corpus, records=records, aliases=aliases)
    return project


def _input(root, plan, key):
    val = plan.get(key, [])
    return read_rows(root, val, key) if isinstance(val, str) else val


def controlled_terms(project):
    taxonomy = project["plan"].get("taxonomy", {})
    if not isinstance(taxonomy, dict):
        raise ValueError("INVALID_TAXONOMY")
    alias_map = {}
    ids = set()
    for term in taxonomy.get("terms", []):
        if not isinstance(term, dict) or not all(term.get(k) for k in ("id", "name", "field", "definition")):
            raise ValueError("TERM_FIELDS_REQUIRED")
        if term["field"] not in FIELDS or term["id"] in ids:
            raise ValueError("UNKNOWN_FIELD_OR_DUPLICATE_TERM_ID")
        ids.add(term["id"])
        aliases = term.get("aliases", [])
        distinct = term.get("distinct_from", [])
        if not isinstance(aliases, list) or not isinstance(distinct, list):
            raise ValueError("INVALID_TERM_ALIASES")
        keys = {text_key(value) for value in [term["name"], *aliases] if text_key(value)}
        if keys & {text_key(value) for value in distinct}:
            raise ValueError("SYNONYM_CONFLICTS_WITH_DISTINCT_TERM")
        for key in keys:
            pair = (term["field"], key)
            if pair in alias_map and alias_map[pair] != term["name"]:
                raise ValueError("AMBIGUOUS_TERM_ALIAS")
            alias_map[pair] = term["name"]
    return taxonomy, alias_map


def tags(row, field):
    value = row.get(field, [])
    if not isinstance(value, list) or any(not isinstance(item, str) or not item.strip() for item in value):
        raise ValueError("INVALID_CONTROLLED_TAGS:" + field)
    return value


def statistics(project, reviewed_cards):
    taxonomy, aliases = controlled_terms(project)
    records = project["records"]
    cards = project["cards"]
    per_record = {field: {} for field in FIELDS}
    invalid_cards = [key for key, report in reviewed_cards.items() if report["status"] == "FAIL"]
    excluded_records = {key for key, row in records.items()
                        if "excluded" in row.get("layers", []) or row.get("publication_status") == "retracted"}
    selected = {key: row for key, row in records.items() if key not in excluded_records}
    for key, card in cards.items():
        if key in invalid_cards:
            continue
        record = record_for(card.get("record_id"), records, project["aliases"])
        if not record or record["record_id"] not in selected:
            continue
        for field in FIELDS:
            canonical = [aliases.get((field, text_key(val)), val.strip()) for val in tags(card, field)]
            per_record[field].setdefault(record["record_id"], set()).update(canonical)
    counts = {}
    missing = {}
    for field in ("year", "venue", "source_type", "publication_status", "peer_review_status", "layers", *FIELDS):
        observed = Counter()
        empty = 0
        for key, row in selected.items():
            values = per_record[field].get(key, set()) if field in per_record else row.get(field)
            if not values or values == "unknown":
                empty += 1
                continue
            observed.update({str(value) for value in values} if isinstance(values, (list, set)) else [str(values)])
        counts[field] = dict(sorted(observed.items()))
        missing[field] = empty

    def matrix(pairs):
        result = Counter(pairs)
        return [{"a": a, "b": b, "count": count} for (a, b), count in sorted(result.items())]

    methods = per_record["methods"]
    areas = per_record["areas"]
    years = [int(row["year"]) for row in selected.values() if str(row.get("year")).isdecimal()]
    return {"scope": project["plan"]["domain"]["scope"], "denominator": len(selected), "excluded_record_ids": sorted(excluded_records),
            "excluded_invalid_cards": invalid_cards, "counts": counts, "missing": missing,
            "observed_year_range": [min(years), max(years)] if years else None,
            "version_policy": "each included version counts once; same tag once per version",
            "taxonomy_version": taxonomy.get("version"), "coverage": "observed corpus only",
            "method_combinations": matrix(pair for group in methods.values() for pair in combinations(sorted(group), 2)),
            "method_applications": matrix(pair for key in selected for pair in product(methods.get(key, set()), per_record["applications"].get(key, set()))),
            "area_year": matrix((area, str(selected[key]["year"])) for key, labels in areas.items() if selected[key].get("year") for area in labels),
            "route_year": matrix((route, str(selected[key]["year"])) for key, labels in per_record["routes"].items()
                                 if selected[key].get("year") for route in labels)}


def audit(root, project):
    records, aliases, sources = (project[field] for field in ("records", "aliases", "sources"))
    evidence, cards, claims = (project[field] for field in ("evidence", "cards", "claims"))
    taxonomy, _ = controlled_terms(project)
    schemas = dict(DISCIPLINES)
    custom = taxonomy.get("discipline_schemas", {})
    if not isinstance(custom, dict):
        raise ValueError("INVALID_DISCIPLINE_SCHEMAS")
    for key, fields in custom.items():
        if not isinstance(fields, list) or not fields or any(not isinstance(f, str) or not f for f in fields):
            raise ValueError("INVALID_DISCIPLINE_FIELDS")
        schemas[key] = sorted(set(schemas.get(key, [])) | set(fields))
    broken = []
    for key, source in sources.items():
        if not isinstance(source.get("sha256"), str) or not HASH.fullmatch(source["sha256"]):
            broken.append({"id": key, "code": "SOURCE_HASH_UNDECLARED_OR_INVALID"})
        if source.get("page_count") is not None and (type(source["page_count"]) is not int or source["page_count"] < 1):
            broken.append({"id": key, "code": "SOURCE_PAGE_COUNT_INVALID"})
    version_ids = {row["version_id"] for row in records.values()}
    version_links = project["plan"].get("version_relationships", [])
    if not isinstance(version_links, list):
        raise ValueError("INVALID_VERSION_RELATIONSHIPS")
    for link in version_links:
        if not isinstance(link, dict) or not all(isinstance(link.get(field), str) and link[field].strip()
                                                 for field in ("from_version_id", "to_version_id", "relationship", "basis")):
            raise ValueError("INVALID_VERSION_RELATIONSHIP")
        left, right = link["from_version_id"], link["to_version_id"]
        if left == right or not {left, right} <= version_ids:
            broken.append({"id": left, "code": "VERSION_RELATIONSHIP_INVALID"})
    checked = validate_evidence(root, evidence, records, aliases, sources, project["pages"])
    card_reports = validate_cards(cards, records, aliases, evidence, schemas)
    source_versions = {}
    for source in sources.values():
        row = record_for(source.get("record_id"), records, aliases)
        if row and row["version_id"] == source.get("version_id"):
            source_versions.setdefault(row["record_id"], []).append(source.get("sha256"))
    modules = project["plan"].get("modules", {})
    if not isinstance(modules, dict) or set(modules) - set(MODULES):
        raise ValueError("UNKNOWN_MODULE")
    graph = {"cards": {}, "evidence": {}, "claims": {}, "modules": {}}
    claim_reports = {}
    for relation, items in (("cards", cards), ("evidence", evidence)):
        for key, row in items.items():
            record = record_for(row.get("record_id"), records, aliases)
            graph[relation][key] = {"record_id": record["record_id"] if record else None,
                                    "version_id": row.get("version_id"), "source_id": row.get("source_id"),
                                    "evidence_ids": sorted(row.get("evidence_ids") or [])}
    for key, row in claims.items():
        refs = row.get("evidence_ids", [])
        kind = row.get("kind")
        if (not isinstance(refs, list) or any(not isinstance(ref, str) for ref in refs) or kind not in {"fact", "interpretation", "proposal", "unknown"}
                or not isinstance(row.get("text"), str) or not row["text"].strip()):
            raise ValueError("INVALID_CLAIM")
        graph["claims"][key] = sorted(set(refs))
        if set(refs) - set(checked) or kind in {"fact", "interpretation"} and not refs:
            claim_reports[key] = "FAIL"
        elif any(checked[ref]["status"] == "FAIL" or checked[ref]["semantic_review"] == "FAIL" for ref in refs):
            claim_reports[key] = "FAIL"
        elif kind in {"proposal", "unknown"}:
            claim_reports[key] = "HYPOTHESIS_OR_GAP"
        elif (all(checked[ref]["status"] == checked[ref]["semantic_review"] == "PASS" for ref in refs)
              and (semantic_state(row) == "PASS" or all(evidence[ref].get("claim") == row["text"] for ref in refs))):
            claim_reports[key] = "REVIEWED_EVIDENCE_LINKS" if kind == "fact" else "INTERPRETATION_REQUIRES_SCOPE"
        else:
            claim_reports[key] = "UNVERIFIED"
    for key, module in modules.items():
        if not isinstance(module, dict) or not isinstance(module.get("claim_ids", []), list):
            raise ValueError("INVALID_MODULE")
        refs = module.get("claim_ids", [])
        if any(not isinstance(ref, str) for ref in refs) or set(refs) - set(claims):
            broken.append({"id": key, "code": "MODULE_CLAIM_REFERENCE_UNRESOLVED"})
        graph["modules"][key] = sorted(set(refs))
    conflicted_records = {row["record_id"] for row in project["corpus"].get("conflicts", [])}
    for key, row in graph["evidence"].items():
        if row["record_id"] in conflicted_records and checked[key]["status"] == "PASS":
            checked[key]["status"] = "PARTIAL"
            checked[key]["limits"].append("BIBLIOGRAPHIC_CONFLICT_REQUIRES_REVIEW")
    for key, refs in graph["claims"].items():
        if claim_reports[key] == "REVIEWED_EVIDENCE_LINKS" and any(checked[ref]["status"] != "PASS" for ref in refs):
            claim_reports[key] = "UNVERIFIED"
    failed = broken or any(item["status"] == "FAIL" for item in [*checked.values(), *card_reports.values()]) or "FAIL" in claim_reports.values()
    gaps = [key for key in MODULES if key not in modules and key != "corpus_stats"]
    coverage_limits = project["plan"].get("research_coverage_limits", [])
    if not isinstance(coverage_limits, list) or any(not isinstance(item, str) or not item.strip() for item in coverage_limits):
        raise ValueError("INVALID_RESEARCH_COVERAGE_LIMITS")
    incomplete = (not cards or not claims or not checked or gaps or conflicted_records
                  or any(item["status"] != "PASS" for item in [*checked.values(), *card_reports.values()])
                  or any(status == "UNVERIFIED" for status in claim_reports.values()))
    corpus_fingerprints = {}
    for key, row in records.items():
        row_hashes = [obs.get("source_hash") for obs in row.get("observations", [])]
        hashes = {sha for sha in [*source_versions.get(key, []), row.get("source_hash"), *row_hashes] if sha}
        corpus_fingerprints[key] = {"canonical_work_id": row["canonical_work_id"], "version_id": row["version_id"],
                                    "source_hashes": sorted(hashes), "publication_status": row.get("publication_status", "unknown"),
                                    "source_status": row.get("source_status", "unknown"), "layers": row.get("layers", []),
                                    "metadata_hash": digest([row.get(field) for field in ("title", "authors", "doi", "year", "venue", "arxiv_id",
                                                                                           "pmid", "pmcid", "source_type", "peer_review_status",
                                                                                           "metadata_verification_status")]),
                                    "conflict": key in conflicted_records}
    return {"schema_version": 1, "domain": project["plan"]["domain"], "mechanical_status": "FAIL" if failed else "PARTIAL" if incomplete else "PASS",
            "broken_references": broken, "coverage_gaps": gaps, "research_coverage_limits": coverage_limits, "card_checks": card_reports, "evidence_checks": checked,
            "claim_checks": claim_reports, "dependency_graph": graph, "corpus_fingerprints": corpus_fingerprints,
            "stats": statistics(project, card_reports), "semantic_scope": "attributed decisions only; no independent certification",
            "taxonomy_digest": digest(taxonomy), "version_relationships": version_links,
            "component_fingerprints": {key: {ident: digest(value) for ident, value in items.items()}
                                       for key, items in (("cards", cards), ("evidence", evidence), ("claims", claims), ("modules", modules))}}


def changes(old, new):
    if old["domain"]["id"] != new["domain"]["id"]:
        raise ValueError("DIFF_DOMAIN_MISMATCH")
    prior, current = old["corpus_fingerprints"], new["corpus_fingerprints"]
    old_works = {row["canonical_work_id"] for row in prior.values()}
    new_works = {row["canonical_work_id"] for row in current.values()}
    delta = {}
    for key in sorted(prior.keys() | current.keys()):
        a, b = prior.get(key), current.get(key)
        statuses = []
        if b is None:
            statuses = ["REMOVED"]
            if a["canonical_work_id"] in new_works:
                statuses.append("WORK_VERSION_SET_CHANGED")
        elif a is None:
            statuses = ["UPDATED" if b["canonical_work_id"] in old_works else "NEW"]
        else:
            verified_unavailable = b["source_status"] in {"unavailable", "blocked", "missing"}
            if verified_unavailable and b["source_status"] != a["source_status"]:
                statuses.append("SOURCE_UNAVAILABLE")
            if b["version_id"] != a["version_id"] or b["source_hashes"] != a["source_hashes"] and not verified_unavailable:
                statuses.append("UPDATED")
            if b["layers"] != a["layers"]:
                statuses.append("RECLASSIFIED")
            if b["metadata_hash"] != a["metadata_hash"] or b["publication_status"] != a["publication_status"]:
                statuses.append("METADATA_CHANGED")
        if b:
            publication = b["publication_status"]
            if publication in {"corrected", "retracted"} and (not a or a["publication_status"] != publication):
                statuses.append(publication.upper())
            if b["conflict"] and (not a or not a["conflict"] or statuses):
                statuses.append("CONFLICT")
        delta[key] = statuses or ["UNCHANGED"]

    affected = {"cards": set(), "evidence": set(), "claims": set(), "modules": set()}
    changed = {key for key, states in delta.items() if states != ["UNCHANGED"]}
    before_components = old.get("component_fingerprints", {})
    after_components = new.get("component_fingerprints", {})
    if before_components and after_components:
        for group in affected:
            a, b = before_components[group], after_components[group]
            affected[group].update(key for key in a.keys() | b.keys() if a.get(key) != b.get(key))
    for report in (old, new):
        graph = report["dependency_graph"]
        for group in ("cards", "evidence"):
            affected[group].update(key for key, relation in graph[group].items() if relation["record_id"] in changed)
    for report in (old, new):
        graph = report["dependency_graph"]
        affected["claims"].update(key for key, refs in graph["claims"].items() if set(refs) & affected["evidence"])
    for report in (old, new):
        graph = report["dependency_graph"]
        affected["modules"].update(key for key, refs in graph["modules"].items() if set(refs) & affected["claims"])
    if changed or affected["cards"] or old["taxonomy_digest"] != new["taxonomy_digest"]:
        affected["modules"].add("corpus_stats")
    if changed:
        affected["modules"].update(("domain_overview", "frontier", "research_gaps", "idea_playbook"))
    return {"from": old["domain"]["version"], "to": new["domain"]["version"], "records": delta,
            "requires_review": {key: sorted(val) for key, val in affected.items()},
            "exports_require_review": any(affected.values()), "old_version_retained": True,
            "unchanged_count": sum(states == ["UNCHANGED"] for states in delta.values())}
