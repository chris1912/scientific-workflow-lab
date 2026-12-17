"""Read-only input adapters for the existing research records and domain workflow."""

from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import tempfile
import unicodedata
from pathlib import Path

from literature_identity import group_rows
from research_records import doi_key, read_json, safe, title_key

LAYERS = {"foundational", "core", "frontier", "supporting", "standards", "patent", "industrial", "excluded"}
PUBLICATION = {"unknown", "preprint", "submitted", "accepted", "published", "corrected", "retracted"}
REVIEW = {"unknown", "unreviewed", "peer_reviewed"}
HASH = re.compile(r"[a-f0-9]{64}")


def file_hash(path):
    with path.open("rb") as stream:
        sha = hashlib.sha256()
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            sha.update(block)
        return sha.hexdigest()


def save(root, name, data, *, jsonl=False):
    """Publish a complete file by hard link, retaining prior snapshots."""
    path = safe(root, name)
    path.parent.mkdir(parents=True, exist_ok=True)
    if jsonl:
        text = "".join(json.dumps(row, ensure_ascii=False, allow_nan=False, sort_keys=True) + "\n" for row in data)
    else:
        text = json.dumps(data, ensure_ascii=False, allow_nan=False, sort_keys=True, indent=2) + "\n"
    temp = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
            temp = Path(stream.name)
            stream.write(text.encode("utf-8"))
            stream.flush()
            os.fsync(stream.fileno())
        # Codex，2026-12-03：Windows 上关闭句柄后再创建硬链接并清理临时文件。
        try:
            os.link(temp, path)
        except FileExistsError:
            if path.is_symlink() or path.read_bytes() != text.encode("utf-8"):
                raise ValueError("EXISTING_OUTPUT_DIFFERS") from None
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)
    return path


def read_rows(root, name, key):
    if safe(root, name, True).suffix.lower() == ".jsonl":
        rows = [json.loads(line) for line in safe(root, name, True).read_text(encoding="utf-8-sig").splitlines() if line.strip()]
    else:
        rows = read_json(root, name)
        if isinstance(rows, dict):
            rows = rows[key]
    if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
        raise ValueError("EXPECTED_LIST_OF_RECORDS")
    return rows


def parse_ris(text):
    fields = {"TI": "title", "T1": "title", "DO": "doi", "PY": "year", "Y1": "year",
              "JO": "venue", "JF": "venue", "T2": "venue", "UR": "url", "AB": "abstract",
              "TY": "source_type", "ID": "record_id", "AU": "authors", "A1": "authors"}
    result, row, last = [], None, None
    for line in text.splitlines():
        match = re.match(r"^([A-Z0-9]{2})\s{1,2}-\s*(.*)$", line)
        if not match:
            if line.strip() and row is not None and last:
                if last == "authors":
                    row[last][-1] += " " + line.strip()
                else:
                    row[last] += " " + line.strip()
            continue
        tag, value = match.groups()
        last = None
        if tag == "TY":
            if row is not None:
                raise ValueError("RIS_MISSING_ER")
            row = {}
        if row is None:
            continue
        if tag == "ER":
            result.append(row)
            row = None
        elif tag in fields:
            last = fields[tag]
            if last == "authors":
                row.setdefault(last, []).append(value)
            else:
                row[last] = value.split("/")[0] if last == "year" else value
    if row is not None or not result:
        raise ValueError("INVALID_OR_EMPTY_RIS")
    return result


def bib_value(text, index):
    opening = text[index]
    if opening not in '{"':
        match = re.match(r"[^,\s#)}]+", text[index:])
        if not match or not match.group().isdigit():
            raise ValueError("BIBTEX_MACRO_REQUIRES_BIBTEXPARSER")
        return match.group(), index + len(match.group())
    depth, escaped = 0, False
    for end in range(index + 1, len(text)):
        char = text[end]
        if escaped:
            escaped = False
            continue
        if char == "\\":
            escaped = True
        elif char == "{":
            depth += 1
        elif depth == 0 and char == ('}' if opening == '{' else '"'):
            return text[index + 1:end], end + 1
        elif char == "}":
            depth -= 1
    raise ValueError("UNTERMINATED_BIBTEX_VALUE")


def parse_bibtex(text):
    """Handle ordinary brace-quoted exports, preferring a configured full parser."""
    try:
        import bibtexparser
    except ImportError:
        bibtexparser = None
    if bibtexparser is not None:
        entries = bibtexparser.loads(text).entries if hasattr(bibtexparser, "loads") else None
        if entries is not None:
            if not entries:
                raise ValueError("EMPTY_BIBTEX")
            return entries

    result, pos = [], 0
    start = re.compile(r"\s*(?:%[^\n]*(?:\n|$)\s*)*@([a-zA-Z]+)\s*([({])\s*([^,\s{}()]+)\s*,")
    while text[pos:].strip():
        match = start.match(text, pos)
        if not match or match[1].lower() in {"comment", "string", "preamble"}:
            raise ValueError("BIBTEX_SYNTAX_REQUIRES_FULL_PARSER")
        row, pos = {"source_type": match[1].lower(), "record_id": match[3]}, match.end()
        close = "}" if match[2] == "{" else ")"
        while True:
            pos += len(text[pos:]) - len(text[pos:].lstrip())
            if text[pos:pos + 1] == close:
                pos += 1
                break
            field = re.match(r"([a-zA-Z][\w-]*)\s*=\s*", text[pos:])
            if not field or pos + field.end() == len(text):
                raise ValueError("INVALID_BIBTEX_FIELD")
            value, pos = bib_value(text, pos + field.end())
            row[field[1].lower()] = value
            pos += len(text[pos:]) - len(text[pos:].lstrip())
            if text[pos:pos + 1] == ",":
                pos += 1
            elif text[pos:pos + 1] != close:
                raise ValueError("UNSUPPORTED_BIBTEX_CONCATENATION")
        result.append(row)
    if not result:
        raise ValueError("EMPTY_BIBTEX")
    return result


def book_fields(raw):
    """Map CSL/Zotero export and case-insensitive tabular fields without writeback."""
    row = {str(key).casefold(): val for key, val in raw.items() if key is not None}
    row.update({key: val for key, val in raw.items() if key is not None and key not in row})
    row.setdefault("authors", row.get("author") or row.get("creators"))
    if row.get("creators") and not row.get("author"):
        row["authors"] = [
            " ".join(filter(None, (person.get("firstName"), person.get("lastName")))) or person.get("name", "")
            for person in row["creators"]
        ]
    issued = row.get("issued")
    years = issued.get("date-parts") or [] if isinstance(issued, dict) else []
    date = re.match(r"(\d{4})", str(row.get("date") or ""))
    row["year"] = row.get("year") or (years[0][0] if years and years[0] else None) or (date[1] if date else None)
    row["venue"] = (row.get("venue") or row.get("journal") or row.get("journaltitle") or row.get("booktitle")
                    or row.get("container-title") or row.get("publicationtitle"))
    row["record_id"] = row.get("record_id") or row.get("id") or row.get("key")
    row["source_type"] = row.get("source_type") or row.get("type") or row.get("itemtype") or row.get("entrytype") or "unknown"
    row["title"] = " ".join(str(row.get("title") or "").split())
    row["publication_status"] = str(row.get("publication_status") or "unknown").casefold()
    row["peer_review_status"] = str(row.get("peer_review_status") or "unknown").casefold()
    if row["publication_status"] not in PUBLICATION or row["peer_review_status"] not in REVIEW:
        raise ValueError("INVALID_PUBLICATION_OR_PEER_REVIEW_STATUS")
    row["metadata_verification_status"] = row.get("metadata_verification_status") or "UNVERIFIED"
    layers = row.get("layers") or row.get("layer") or []
    if isinstance(layers, str):
        layers = re.split(r"[,;]", layers)
    if not isinstance(layers, list):
        raise ValueError("INVALID_LAYERS")
    row["layers"] = sorted({str(item).strip().casefold() for item in layers})
    if set(row["layers"]) - LAYERS:
        raise ValueError("INVALID_LAYER")
    return row


def input_rows(root, name):
    path = safe(root, name, True)
    if path.is_dir():
        documents = []
        for file in sorted(path.rglob("*")):
            if file.suffix.lower() not in {".pdf", ".txt", ".md", ".xml", ".docx", ".pptx", ".tex", ".html"}:
                continue
            relative = file.relative_to(root).as_posix()
            if safe(root, relative, True).is_file():
                documents.append({"title": file.stem, "source_type": "local_document", "source_path": relative,
                                  "source_hash": file_hash(file), "source_identifier": relative})
        return documents
    ext = path.suffix.lower()
    if ext == ".json":
        data = read_json(root, name)
        if isinstance(data, dict):
            data = data.get("records", data.get("items"))
        if not isinstance(data, list) or any(not isinstance(row, dict) for row in data):
            raise ValueError("EXPECTED_BIBLIOGRAPHIC_RECORDS")
        result = []
        for row in data:
            observations = row.get("observations")
            if observations:
                for observation in observations:
                    result.append({**{key: value for key, value in row.items() if key != "observations"},
                                   **observation, "input_alias": row.get("record_id")})
            else:
                result.append(row)
        return result
    text = path.read_text(encoding="utf-8-sig")
    if ext == ".csv":
        return list(csv.DictReader(text.splitlines(keepends=True)))
    if ext == ".ris":
        return parse_ris(text)
    if ext == ".bib":
        return parse_bibtex(text)
    if ext not in {".txt", ".doi", ".urls", ".arxiv"}:
        raise ValueError("UNSUPPORTED_IMPORT_FORMAT")
    rows = []
    for line in text.splitlines():
        value = line.strip()
        if not value or value.startswith("#"):
            continue
        if doi_key(value).startswith("10."):
            rows.append({"doi": value})
        elif re.fullmatch(r"(?:arxiv:)?(?:\d{4}\.\d{4,5}|[a-z.\-]+/\d{7})(?:v[1-9]\d*)?", value, re.I):
            rows.append({"arxiv_id": value})
        elif value.startswith(("https://", "http://")):
            rows.append({"url": value})
        else:
            raise ValueError("UNRECOGNIZED_BIBLIOGRAPHIC_IDENTIFIER")
    return rows


def import_records(root, inputs):
    rows = []
    input_hashes = {}
    for name in dict.fromkeys(inputs):
        path = safe(root, name, True)
        observations = input_rows(root, name)
        if path.is_file():
            input_hashes[name] = file_hash(path)
        for index, source in enumerate(observations, start=1):
            row = book_fields(source)
            if not any(row.get(key) for key in ("title", "doi", "arxiv_id", "url", "source_url", "pmid", "pmcid")):
                raise ValueError("MISSING_BIBLIOGRAPHIC_IDENTITY")
            row["observed_input"] = row.get("observed_input") or name
            row["observed_line"] = row.get("observed_line") or index
            if row.get("source_path"):
                source_file = safe(root, row["source_path"], True)
                sha = file_hash(source_file)
                if row.get("source_hash") and row["source_hash"] != sha:
                    raise ValueError("SOURCE_CHANGED_SINCE_IMPORT")
                row["source_hash"] = sha
            rows.append(row)
    if not rows:
        raise ValueError("EMPTY_IMPORT")
    records, conflicts, candidates = group_rows(rows, doi_key, title_key)
    aliases = {}
    for row in records:
        for observation in row["observations"]:
            for key in ("record_id", "input_alias"):
                if observation.get(key):
                    aliases.setdefault(str(observation[key]), set()).add(row["record_id"])
    return {"schema_version": 1, "records": records, "conflicts": conflicts, "duplicate_groups": candidates,
            "source_inputs": input_hashes, "legacy_aliases": {key: sorted(ids) for key, ids in aliases.items()},
            "input_record_count": len(rows), "unique_count": len(records)}


def extract_pages(root, name, source_id):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,99}", source_id):
        raise ValueError("INVALID_SOURCE_ID")
    path = safe(root, name, True)
    sha = file_hash(path)
    tool = None
    if path.suffix.lower() == ".pdf":
        with path.open("rb") as stream:
            if not stream.read(1024).lstrip().startswith(b"%PDF-"):
                raise ValueError("INVALID_PDF_SIGNATURE")
        try:
            import fitz
        except ImportError:
            fitz = None
        if fitz is not None:
            try:
                with fitz.open(path) as doc:
                    if not doc.is_pdf or doc.is_repaired or doc.needs_pass:
                        raise ValueError("PDF_REPAIR_OR_PASSWORD_REQUIRED")
                    contents = [(page.get_text(), page.get_text(sort=True), page.get_label() or None) for page in doc]
                tool = "PyMuPDF"
            except (RuntimeError, OSError):
                contents = []
        if not tool:
            try:
                from pypdf import PdfReader
            except ImportError as exc:
                raise ValueError("PDF_PARSER_UNAVAILABLE") from exc
            try:
                pdf = PdfReader(path, strict=True)
                if pdf.is_encrypted:
                    raise ValueError("PDF_PASSWORD_REQUIRED")
                contents = [(page.extract_text() or "", None, None) for page in pdf.pages]
            except Exception as exc:
                raise ValueError("PDF_PARSE_FAILED") from exc
            tool = "pypdf"
        kind = "pdf_page"
    elif path.suffix.lower() in {".txt", ".md", ".tex"}:
        contents = [(text, None, None) for text in path.read_text(encoding="utf-8-sig").split("\f")]
        tool, kind = "UTF-8", "text_segment"
    else:
        raise ValueError("USE_HOST_LAYOUT_OR_OCR_AND_IMPORT_PAGES_JSONL")
    if not contents or file_hash(path) != sha:
        raise ValueError("EMPTY_OR_CHANGED_SOURCE")
    return [{"source_id": source_id, "source_path": name, "source_sha256": sha, "page": page,
             "locator_kind": kind, "printed_page": label, "printed_page_basis": "pdf_label" if label else None,
             "text": text, "layout_text": layout, "parser": tool, "identity_status": "UNVERIFIED",
             "extraction_status": "partial" if text.strip() else "unreadable",
             "tables": "UNVERIFIED", "figures": "UNVERIFIED", "equations": "UNVERIFIED"}
            for page, (text, layout, label) in enumerate(contents, start=1)]


def normalized_quote(value):
    value = unicodedata.normalize("NFC", value)
    for ligature, replacement in {"ﬁ": "fi", "ﬂ": "fl", "ﬃ": "ffi", "ﬄ": "ff", "\u00ad": ""}.items():
        value = value.replace(ligature, replacement)
    return " ".join(value.split())
