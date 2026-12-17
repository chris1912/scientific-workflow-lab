"""Mechanical source checks. The semantic decision always needs an attributable reviewer."""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

from domain_inputs import HASH, file_hash, normalized_quote
from research_records import safe

ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,99}")
STATES = {"PASS", "FAIL", "PARTIAL", "UNVERIFIED", "BLOCKED", "NOT_APPLICABLE"}
NUMBER = r"[+-]?(?:\d+(?:\.\d+)?|\.\d+)(?:[eE][+-]?\d+)?"
PAIR = {"range": r"(?:\s*(?:–|—|-|\bto\b|至)\s*)", "uncertainty": r"\s*±\s*", "interval": r"\s*[,，;]\s*"}
UNITS = {"µ": "μ", "º": "°", "％": "%"}
SECTIONS = ("identity", "research_question", "contributions", "method", "experiment", "results",
            "limitations", "reuse", "writing", "evidence")
TEXT_FIELDS = ("section", "table_id", "figure_id", "equation_id")


def keyed(rows, key):
    result = {}
    if not isinstance(rows, list):
        raise ValueError("INVALID_RECORD_LIST")
    for row in rows:
        val = row.get(key) if isinstance(row, dict) else None
        if not isinstance(val, str) or not ID.fullmatch(val) or val in result:
            raise ValueError("INVALID_OR_DUPLICATE_ID:" + key)
        result[val] = row
    return result


def quantity_text(value):
    text = normalized_quote(value).translate(str.maketrans({"−": "-", "＋": "+", **UNITS}))
    supers = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻", "0123456789+-")
    text = re.sub(r"\s*(?:×|\*)\s*10([⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻]+)", lambda m: "e" + m[1].translate(supers), text)
    return re.sub(r"\s*(?:×|\*)\s*10\s*\^\s*([+-]?\d+)", r"e\1", text)


def match_quantity(raw, context):
    if not isinstance(raw, dict):
        return False
    kind = raw.get("kind", "scalar")
    values = raw.get("values")
    unit = quantity_text(str(raw.get("unit") or ""))
    if not isinstance(values, list) or kind not in {"scalar", *PAIR} or len(values) != (1 if kind == "scalar" else 2):
        return False
    value_text = [quantity_text(str(value)) for value in values]
    if any(not re.fullmatch(NUMBER, value) for value in value_text):
        return False
    try:
        expected = [Decimal(value) for value in value_text]
    except InvalidOperation:
        return False
    if kind in {"range", "interval"} and expected[0] > expected[1] or kind == "uncertainty" and expected[1] < 0:
        return False
    # Do not let a partial match consume a longer unit or an adjacent exponent.
    unit_pattern = r"\s*" + re.escape(unit) + r"(?![A-Za-z0-9_/^²³])" if unit else r"(?!\s*(?:[%°μ]|[A-Za-z]{1,5}\b))"
    number_pattern = r"(" + NUMBER + r")(?!\d|[.,]\d|[eE][+-]?\d)"
    pattern = r"(?<![A-Za-z0-9_.+-])" + number_pattern
    if kind in PAIR:
        pattern += "(?:" + unit_pattern + ")?" if unit and kind != "interval" else ""
        pattern += PAIR[kind] + number_pattern
    if kind == "interval":
        pattern = r"[\[(]\s*" + pattern + r"\s*[\])]"
    pattern += unit_pattern
    context = quantity_text(context)
    for match in re.finditer(pattern, context):
        if kind == "scalar" and match.end() < len(context):
            after = context[match.end():].lstrip()
            if after.startswith(("±", "%", "–", "—")):
                continue
        if [Decimal(value) for value in match.groups()] == expected:
            return True
    return False


def quote_present(quote, body):
    if not quote:
        return False
    left = r"(?<![A-Za-z0-9_])" if quote[0].isascii() and quote[0].isalnum() else ""
    right = r"(?![A-Za-z0-9_])" if quote[-1].isascii() and quote[-1].isalnum() else ""
    if quote[0].isdigit():
        left = r"(?<![A-Za-z0-9_.+−–—-])"
    for match in re.finditer(left + re.escape(quote) + right, body):
        if quote[0].isdigit() and re.search(r"(?:[−+-]|\d\s*[–—])\s*$", body[:match.start()]):
            continue
        return True
    return False


def numeric_items(item):
    numbers = item.get("quantities", [])
    if not isinstance(numbers, list):
        raise ValueError("INVALID_QUANTITY_LIST")
    if item.get("structured_value") is not None and not numbers:
        val = item["structured_value"]
        values = val if isinstance(val, list) else [val]
        kind = item.get("quantity_kind") or ("range" if isinstance(val, list) else "scalar")
        return [{"kind": kind, "values": values, "unit": item.get("unit")}]
    return numbers


def record_for(value, records, aliases):
    if value in records:
        return records[value]
    candidates = aliases.get(value, [])
    return records[candidates[0]] if len(candidates) == 1 else None


def page_map(rows):
    result = {}
    for row in rows:
        key = (row.get("source_id"), row.get("page"))
        if not isinstance(key[0], str) or not ID.fullmatch(key[0]) or type(key[1]) is not int or key[1] < 1 or key in result:
            raise ValueError("INVALID_OR_DUPLICATE_PAGE")
        if not isinstance(row.get("text"), str):
            raise ValueError("INVALID_PAGE_TEXT")
        result[key] = row
    return result


def semantic_state(item):
    review = item.get("semantic_review", {})
    if not isinstance(review, dict):
        return "UNVERIFIED"
    state = review.get("status")
    if state not in STATES or state == "PASS" and not all(
        isinstance(review.get(key), str) and review[key].strip() for key in ("reviewer", "reviewed_at", "rationale")
    ):
        return "UNVERIFIED"
    return state


def validate_evidence(root, evidence, records, aliases, sources, pages):
    checked = {}
    hashes = {}
    for key, item in evidence.items():
        failures, limits = [], []
        src = sources.get(item.get("source_id"))
        record = record_for(item.get("record_id"), records, aliases)
        sha = item.get("source_sha256") or item.get("source_hash")
        locator = item.get("source_locator") or item.get("locator") or {}
        if isinstance(locator, str):
            parsed = re.search(r"(?:\b(?:pdf\s*)?(?:page|p\.)\s*|第\s*)(\d+)", locator, re.I)
            locator = {"page": int(parsed[1]) if parsed else None}
        if not isinstance(locator, dict):
            locator = {}
        pnum = item.get("page", locator.get("page"))
        quote = item.get("original_quote") or (item.get("quote_or_summary") if item.get("evidence_level") == "quote" else None)
        if not record:
            (failures if item.get("record_id") else limits).append("RECORD_REFERENCE_UNRESOLVED")
        elif not item.get("version_id"):
            limits.append("EVIDENCE_VERSION_UNDECLARED")
        elif item["version_id"] != record["version_id"]:
            failures.append("RECORD_VERSION_MISMATCH")
        elif record.get("publication_status") in {"retracted", "corrected"}:
            # New corrected evidence can be accepted after explicit source/version review.
            if record["publication_status"] == "retracted":
                failures.append("RETRACTED_SOURCE")
            elif not item.get("correction_verified"):
                limits.append("CORRECTED_SOURCE_REQUIRES_REVIEW")
        if not isinstance(sha, str) or not HASH.fullmatch(sha):
            (failures if sha else limits).append("INVALID_OR_MISSING_EVIDENCE_HASH")
        if not src:
            (failures if item.get("source_id") and sources else limits).append("SOURCE_REFERENCE_UNRESOLVED")
        elif src.get("sha256") != sha:
            failures.append("EVIDENCE_SOURCE_HASH_MISMATCH")
        else:
            if src.get("identity_status") not in {"verified", "matched", "matched_title_authors_source", "PASS"}:
                limits.append("SOURCE_IDENTITY_REVIEW_UNDECLARED")
            if not src.get("record_id") or not src.get("version_id"):
                limits.append("SOURCE_RECORD_BINDING_UNDECLARED")
            elif not record or record_for(src["record_id"], records, aliases) is not record or src["version_id"] != record["version_id"]:
                failures.append("SOURCE_RECORD_BINDING_MISMATCH")
            source_path = src.get("path")
            if source_path:
                if source_path not in hashes:
                    try:
                        hashes[source_path] = file_hash(safe(root, source_path, True))
                    except FileNotFoundError:
                        hashes[source_path] = None
                if not hashes[source_path]:
                    limits.append("ORIGINAL_FILE_UNAVAILABLE")
                elif hashes[source_path] != sha:
                    failures.append("ORIGINAL_BYTES_CHANGED")
            else:
                limits.append("ORIGINAL_FILE_UNAVAILABLE")
        if pnum is not None and (type(pnum) is not int or pnum < 1):
            failures.append("INVALID_LOCATOR_PAGE")
            pnum = None
        page = pages.get((item.get("source_id"), pnum))
        context = ""
        if page is None:
            relevant_pages = [index for sid, index in pages if sid == item.get("source_id")]
            if pnum and relevant_pages and src and src.get("page_count") and pnum > src["page_count"]:
                failures.append("LOCATOR_OUTSIDE_DOCUMENT")
            else:
                limits.append("LOCATED_PAGE_UNAVAILABLE")
        else:
            if page.get("source_sha256") != sha or not src or page.get("source_path") != src.get("path"):
                failures.append("PAGE_SOURCE_BINDING_MISMATCH")
            if src and src.get("page_count") and pnum > src["page_count"]:
                failures.append("LOCATOR_OUTSIDE_DOCUMENT")
            kind = locator.get("kind")
            if kind and page.get("locator_kind") and kind != page["locator_kind"]:
                failures.append("LOCATOR_KIND_MISMATCH")
            body = [normalized_quote(page["text"])]
            if isinstance(page.get("layout_text"), str):
                body.append(normalized_quote(page["layout_text"]))
            if not any(body):
                limits.append("LOCATED_PAGE_UNREADABLE")
            elif isinstance(quote, str) and quote.strip():
                context = normalized_quote(quote)
                if not any(quote_present(context, variant) for variant in body):
                    # Partial machine extraction can omit genuine content.
                    target = limits if page.get("extraction_status") in {"partial", "unreadable"} else failures
                    target.append("QUOTE_NOT_FOUND_AT_LOCATOR")
                    context = ""
            else:
                limits.append("NO_VERBATIM_LOCATOR_ANCHOR")
            for field in TEXT_FIELDS:
                label = item.get(field) or locator.get(field)
                if label and not any(re.search(r"(?<!\w)" + re.escape(normalized_quote(str(label))) + r"(?!\w)", variant, re.I) for variant in body):
                    limits.append("LABEL_REQUIRES_LAYOUT_REVIEW:" + field)
            if any(item.get(key) or locator.get(key) for key in ("row", "column")):
                table = item.get("table_id") or locator.get("table_id")
                row = item.get("row") or locator.get("row")
                column = item.get("column") or locator.get("column")
                anchors = [cell for cell in page.get("table_cells", [])
                           if (cell.get("table_id"), cell.get("row"), cell.get("column")) == (table, row, column)]
                if not table or not row or not column or len(anchors) != 1 or not context or context not in normalized_quote(anchors[0].get("text", "")):
                    limits.append("TABLE_ROW_COLUMN_REQUIRES_REVIEW")
        numbers = numeric_items(item)
        if numbers and not context:
            limits.append("QUANTITY_LOCATOR_UNAVAILABLE")
        elif any(not match_quantity(number, context) for number in numbers):
            failures.append("VALUE_SIGN_RANGE_OR_UNIT_MISMATCH")
        state = "FAIL" if failures else "BLOCKED" if not src or not page or "ORIGINAL_FILE_UNAVAILABLE" in limits else "PARTIAL" if limits else "PASS"
        checked[key] = {"status": state, "errors": failures, "limits": limits, "semantic_review": semantic_state(item)}
    return checked


def validate_cards(cards, records, aliases, evidence, schemas):
    output = {}
    for key, card in cards.items():
        errors, limits = [], []
        record = record_for(card.get("record_id"), records, aliases)
        if not record or record["version_id"] != card.get("version_id"):
            errors.append("CARD_RECORD_OR_VERSION_UNRESOLVED")
        planned = card.get("planned_level")
        level = card.get("reading_level")
        levels = ("L0", "L1", "L2", "L3", "L4")
        if level not in levels or planned not in levels:
            errors.append("READING_LEVEL_INVALID")
        elif levels.index(level) > levels.index(planned):
            limits.append("READING_DEPTH_EXCEEDS_PLAN")
        if level in {"L1", "L2", "L3", "L4"} and not card.get("reading_scope"):
            errors.append("READING_SCOPE_REQUIRED")
        if level in {"L2", "L3", "L4"}:
            sections = card.get("sections", {})
            if not isinstance(sections, dict) or any(not sections.get(name) for name in SECTIONS):
                errors.append("REQUIRED_CARD_SECTIONS_MISSING")
            refs = card.get("evidence_ids")
            if not isinstance(refs, list) or not refs or not set(refs) <= set(evidence):
                errors.append("CARD_EVIDENCE_REFERENCES_MISSING")
            elif any(record_for(evidence[ref].get("record_id"), records, aliases) is not record or
                     evidence[ref].get("version_id") != card.get("version_id") for ref in refs):
                errors.append("CARD_EVIDENCE_RECORD_OR_VERSION_MISMATCH")
        if level == "L4" and not card.get("reproduction_artifacts"):
            errors.append("L4_REPRODUCTION_ARTIFACTS_REQUIRED")
        schema = schemas.get(card.get("discipline"))
        if schema is None:
            errors.append("UNKNOWN_DISCIPLINE")
        elif level in {"L2", "L3", "L4"}:
            discipline_fields = card.get("discipline_fields", {})
            if not isinstance(discipline_fields, dict) or set(schema) - set(discipline_fields):
                errors.append("DISCIPLINE_FIELDS_UNDECLARED")
        output[key] = {"status": "FAIL" if errors else "PARTIAL" if limits else "PASS",
                       "errors": errors, "limits": limits, "reading_status_verified_by_script": False}
    return output
