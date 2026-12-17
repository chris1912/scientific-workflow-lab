"""Generate auditable knowledge and companion skill snapshots."""

from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

from domain_evidence import ID, record_for
from domain_inputs import file_hash
from domain_workflow import MODULES
from research_records import read_json, safe

SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
RECORD_FIELDS = ("record_id", "canonical_work_id", "version_id", "title", "authors", "year", "doi", "arxiv_id",
                 "pmid", "pmcid", "venue", "source_type", "publication_status", "peer_review_status", "layers",
                 "metadata_verification_status", "related_versions", "duplicate_candidates", "version_label", "related_identifiers")
EVIDENCE_FIELDS = ("evidence_id", "record_id", "version_id", "source_id", "source_sha256", "source_hash",
                   "page", "locator", "source_locator", "section", "figure_id", "table_id", "equation_id",
                   "row", "column", "claim", "claim_id", "structured_value", "unit", "quantities",
                   "metric_definition", "method_name", "comparison_method", "dataset", "experimental_condition",
                   "data_split", "sample_size", "statistic_type", "uncertainty", "applicability", "evidence_level")
CARD_FIELDS = ("card_id", "record_id", "version_id", "discipline", "planned_level", "reading_level", "reading_scope",
               "unread_scope", "sections", "discipline_fields", "evidence_ids", "areas", "routes", "methods",
               "datasets", "platforms", "baselines", "metrics", "protocols", "limitations", "applications")


def write_json(path, payload):
    path.write_text(json.dumps(payload, sort_keys=True, ensure_ascii=False, allow_nan=False, indent=2) + "\n", encoding="utf-8")


def fields(row, allowed):
    return {key: row[key] for key in allowed if key in row}


def public_url(value):
    if not isinstance(value, str):
        return None
    try:
        parsed = urlsplit(value)
    except ValueError:
        return None
    if parsed.scheme == "https" and parsed.hostname and not (parsed.username or parsed.password or parsed.query):
        return value
    return None


def headings(value):
    return " ".join(str(value).split())


def display_record(row):
    return headings(row.get("title") or row.get("doi") or row.get("arxiv_id") or "题名待核验")


def export(root, path, project, report, *, skill, shareable):
    domain = report["domain"]
    slug = domain["id"]
    if not SLUG.fullmatch(slug) or len(slug) > 64:
        raise ValueError("INVALID_SKILL_SLUG")
    if report["mechanical_status"] == "FAIL":
        raise ValueError("DOMAIN_AUDIT_FAILED")
    if shareable and (project["plan"].get("shareable_derived_content") is not True or
                      any(source.get("visibility") != "public" for source in project["sources"].values()) or
                      any(row.get("visibility") != "public" for row in project["records"].values())):
        raise ValueError("SHAREABLE_EXPORT_REQUIRES_PUBLIC_INPUTS_AND_DERIVED_AUTHORIZATION")
    target = safe(root, path)
    target.parent.mkdir(parents=True, exist_ok=True)
    if skill and target.name != slug:
        raise ValueError("SKILL_DESTINATION_MUST_MATCH_SLUG")
    with tempfile.TemporaryDirectory(dir=target.parent, prefix=".domain-build-") as temporary:
        stage = Path(temporary) / slug
        refs, data = stage / "references", stage / "data"
        refs.mkdir(parents=True)
        data.mkdir()
        compiled = project["plan"].get("modules", {})
        claims = project["claims"]
        rows = project["records"]
        stats = report["stats"]
        index = []
        for key, title in MODULES.items():
            module = compiled.get(key, {})
            claim_ids = report["dependency_graph"]["modules"].get(key, [])
            body = [f"# {title}", ""]
            if key == "corpus_stats":
                body.extend([f"样本范围为 {stats['scope']}。分母 {stats['denominator']}，排除 {len(stats['excluded_record_ids'])} 条。", "",
                             f"实际年份范围为 {stats['observed_year_range']}。每个文献版本按同标签计一次。", "",
                             "[完整统计、交叉表和缺失字段](../data/statistics.json)", ""])
            elif not module:
                body.extend(["当前语料对此没有可交付的覆盖。", ""])
            else:
                notes = module.get("notes")
                if notes:
                    body.extend(["## 范围或使用说明", "", str(notes), ""])
                for claim_id in claim_ids:
                    claim = claims[claim_id]
                    status = report["claim_checks"][claim_id]
                    refs_for_claim = report["dependency_graph"]["claims"][claim_id]
                    links = "、".join(f"[{eid}](evidence.md#{eid.casefold()})" for eid in refs_for_claim)
                    body.extend([f"### {claim_id} · {status}", "", str(claim["text"]), "",
                                 f"证据 {links}" if links else "当前无关联原始证据。", ""])
            (refs / (key + ".md")).write_text("\n".join(body) + "\n", encoding="utf-8")
            index.append(f"- [{title}](references/{key}.md)")

        source_views = {}
        for sid, source in project["sources"].items():
            projected = fields(source, ("id", "sha256", "record_id", "version_id", "page_count", "format", "license", "visibility", "identity_status", "verified_at", "version_label"))
            source_record = record_for(source.get("record_id"), rows, project["aliases"])
            if source_record:
                projected["record_id"] = source_record["record_id"]
            projected["url"] = public_url(source.get("url") or source.get("source_url"))
            source_views[sid] = projected
        evidence_views, evidence_index = [], ["# 原文回查", "",
            "证据状态以 QA 为准。原始文件和页文本应从已授权的原项目或原始公开入口取用。核对来源 SHA-256、版本和位置。", ""]
        for eid, item in sorted(project["evidence"].items()):
            linked = record_for(item.get("record_id"), rows, project["aliases"])
            source = source_views.get(item.get("source_id"), {})
            review = report["evidence_checks"][eid]
            view = fields(item, EVIDENCE_FIELDS)
            if linked:
                view["record_id"] = linked["record_id"]
            evidence_views.append(view)
            evidence_index.extend([f"## {eid}", "", f"- 文献版本 `{item.get('version_id', '待核验')}`",
                                   f"- 原始来源 SHA-256 `{source.get('sha256', '待核验')}`",
                                   f"- 位置 {headings(item.get('source_locator') or item.get('locator') or item.get('page') or '待核验')}",
                                   f"- 机械检查 {review['status']}，语义审查 {review['semantic_review']}", ""])
            if item.get("semantic_review", {}).get("reviewed_at"):
                evidence_index.extend([f"- 语义审查记录日期 {headings(item['semantic_review']['reviewed_at'])}", ""])
            if linked:
                citation = [display_record(linked)]
                for value in (linked.get("year"), linked.get("venue"), linked.get("doi"), linked.get("arxiv_id")):
                    if value:
                        citation.append(headings(value))
                evidence_index.extend(["- 书目 " + " · ".join(citation), ""])
            if source.get("url"):
                evidence_index.extend([f"[原始来源]({source['url']})", ""])
        (refs / "evidence.md").write_text("\n".join(evidence_index), encoding="utf-8")
        write_json(data / "evidence.json", evidence_views)
        write_json(data / "sources.json", list(source_views.values()))
        write_json(data / "records.json", [fields(row, RECORD_FIELDS) for row in rows.values()])
        write_json(data / "claims.json", [fields(claim, ("claim_id", "kind", "text", "evidence_ids")) for claim in claims.values()])
        write_json(data / "statistics.json", stats)
        write_json(data / "taxonomy.json", project["plan"].get("taxonomy", {}))
        cards = list(project["cards"].values())
        card_views = []
        for card in cards:
            projected = fields(card, CARD_FIELDS)
            record = record_for(card.get("record_id"), rows, project["aliases"])
            if record:
                projected["record_id"] = record["record_id"]
            card_views.append(projected)
        write_json(data / "cards.json", card_views)
        card_page = ["# 论文卡片", "", "卡片与统计为证据记录的派生视图。", ""]
        for card in cards:
            record = record_for(card.get("record_id"), rows, project["aliases"])
            card_page.extend([f"## {card['card_id']} · {card['reading_level']} · {display_record(record or {})}", "",
                              f"实际阅读范围：{card.get('reading_scope', '待确认')}", ""])
            for key, val in card.get("sections", {}).items():
                card_page.extend([f"### {headings(key)}", "", str(val), ""])
        (refs / "paper_cards.md").write_text("\n".join(card_page), encoding="utf-8")
        write_json(data / "quality.json", report)
        title = headings(domain["title"])
        intro = "\n".join([f"# {title}", "", f"版本 {headings(domain['version'])}。范围 {headings(domain['scope'])}。", "",
                            *index, "- [论文卡片](references/paper_cards.md)", "- [回查原始证据](references/evidence.md)",
                            "- [机械核验、语义审查及依赖](data/quality.json)", ""])
        if report["research_coverage_limits"]:
            intro += "\n## 已知覆盖边界\n\n" + "\n".join("- " + headings(limit) for limit in report["research_coverage_limits"]) + "\n"
        (stage / "README.md").write_text(intro, encoding="utf-8")
        if skill:
            # JSON string syntax is a safe double-quoted YAML subset.
            description = f"使用 {title[:160]} 领域知识作科研问答、查新、实验设计、论文写作、模拟评审和证据核查。"
            description = description.replace("<", "").replace(">", "")
            template = Path(__file__).resolve().parents[1] / "assets" / "domain_templates" / "skill-body.md"
            body = template.read_text(encoding="utf-8")
            (stage / "SKILL.md").write_text(
                "---\nname: " + slug + "\ndescription: " + json.dumps(description, ensure_ascii=False) + "\n---\n\n" + intro + body,
                encoding="utf-8")
        files = {file.relative_to(stage).as_posix(): file_hash(file) for file in sorted(stage.rglob("*")) if file.is_file()}
        write_json(stage / "knowledge_manifest.json", {"schema_version": 1, "domain": domain, "files": files,
            "kind": "skill" if skill else "knowledge", "compatible_workflow": "scientific-workflow-lab (domain schema v1)",
            "visibility": "shareable_derivatives" if shareable else "private", "origin_state": report["mechanical_status"],
            "coverage_gaps": report["coverage_gaps"], "research_coverage_limits": report["research_coverage_limits"],
            "source_versions": report["corpus_fingerprints"],
            "source_material_included": False, "file_hash_method": "SHA-256 of exact file bytes",
            "component_hash_method": "SHA-256 of UTF-8 JSON with sorted object keys; stamps are computed from run records"})
        check_export(stage)
        publish(stage, target)
    return {"status": "EXPORTED", "path": path, "files": len(files), "mechanical_status": report["mechanical_status"]}


def publish(stage, target):
    lock = target.with_name("." + target.name + ".domain-lock")
    lock.mkdir()
    try:
        if target.exists() or target.is_symlink():
            check_export(target)
            if (target / "knowledge_manifest.json").read_bytes() != (stage / "knowledge_manifest.json").read_bytes():
                raise ValueError("EXISTING_EXPORT_DIFFERS")
        else:
            stage.rename(target)
    finally:
        lock.rmdir()


def check_export(root):
    if root.is_symlink() or not root.is_dir():
        raise ValueError("INVALID_PACKAGE_PATH")
    manifest = read_json(root, "knowledge_manifest.json")
    expected = manifest["files"]
    actual = set()
    for file in root.rglob("*"):
        relative = file.relative_to(root).as_posix()
        safe(root, relative, True)
        if file.is_file() and relative != "knowledge_manifest.json":
            actual.add(relative)
    required = {"README.md", "references/evidence.md", "references/paper_cards.md", "data/quality.json",
                "data/claims.json", "data/evidence.json", "data/taxonomy.json", "data/sources.json",
                "data/records.json", "data/statistics.json", "data/cards.json",
                *("references/" + key + ".md" for key in MODULES)}
    if manifest["kind"] == "skill":
        required.add("SKILL.md")
    if manifest["kind"] not in {"skill", "knowledge"} or set(expected) != actual or required - actual:
        raise ValueError("PACKAGE_MANIFEST_FILE_MISMATCH")
    for name in actual:
        file = safe(root, name, True)
        if file_hash(file) != expected[name]:
            raise ValueError("PACKAGE_FILE_HASH_MISMATCH")
        if name in {"README.md", "SKILL.md"}:
            for link in re.findall(r"\]\(((?:references|data)/[^)#]+)\)", file.read_text(encoding="utf-8")):
                if link not in actual:
                    raise ValueError("PACKAGE_ENTRY_REFERENCE_MISSING")
    quality = read_json(root, "data/quality.json")
    records = {row["record_id"] for row in read_json(root, "data/records.json")}
    evidence = {row["evidence_id"] for row in read_json(root, "data/evidence.json")}
    claims = {row["claim_id"] for row in read_json(root, "data/claims.json")}
    graph = quality["dependency_graph"]
    if (set(quality["corpus_fingerprints"]) != records or set(graph["evidence"]) != evidence or
        set(graph["claims"]) != claims or any(set(ids) - evidence for ids in graph["claims"].values()) or
        any(set(ids) - claims for ids in graph["modules"].values())):
        raise ValueError("PACKAGE_DEPENDENCY_REFERENCE_MISMATCH")
    if manifest["kind"] == "skill":
        text = (root / "SKILL.md").read_text(encoding="utf-8")
        entry = re.match(r"^---\nname: ([a-z0-9-]+)\ndescription: (.+)\n---\n", text)
        if not entry or not SLUG.fullmatch(entry[1]) or len(entry[1]) > 64 or entry[1] != root.name:
            raise ValueError("INVALID_EXPORTED_SKILL_METADATA")
        description = json.loads(entry[2])
        if not isinstance(description, str) or not 1 <= len(description) <= 1024 or re.search(r"[<>]", description):
            raise ValueError("INVALID_EXPORTED_SKILL_DESCRIPTION")
    return {"status": "PACKAGE_INTEGRITY_PASS", "kind": manifest["kind"], "version": manifest["domain"]["version"],
            "files": len(actual), "semantic_certification": False}


def install(root, package, target, *, dry_run):
    source = safe(root, package, True)
    manifest = check_export(source)
    destination = safe(root, target)
    if manifest["kind"] != "skill" or source.name != destination.name:
        raise ValueError("INSTALL_REQUIRES_MATCHING_SKILL_SLUG")
    if source == destination or destination.is_relative_to(source) or source.is_relative_to(destination):
        raise ValueError("INSTALL_SOURCE_DESTINATION_OVERLAP")
    if destination.exists():
        check_export(destination)
        if (destination / "knowledge_manifest.json").read_bytes() != (source / "knowledge_manifest.json").read_bytes():
            raise ValueError("INSTALL_VERSION_CONFLICT_USE_NEW_PARENT")
    if dry_run:
        return {"status": "INSTALL_DRY_RUN", "destination": target, "version": manifest["version"]}
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as staging:
        stage = Path(staging) / source.name
        shutil.copytree(source, stage, symlinks=True)
        check_export(stage)
        publish(stage, destination)
    return {"status": "COPIED_TO_REQUESTED_DIRECTORY", "destination": target, "host_load_verified": False}
