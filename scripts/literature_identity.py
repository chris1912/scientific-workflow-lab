"""Version and identity rules shared by research and domain operations."""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from collections import defaultdict
from urllib.parse import urlsplit


def digest(value) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False).encode()).hexdigest()


def text_key(value) -> str:
    return " ".join(unicodedata.normalize("NFKC", str(value or "")).casefold().split())


def author_key(value) -> str:
    if isinstance(value, list):
        value = " and ".join(
            str(author.get("literal") or " ".join(str(author.get(key, "")) for key in ("given", "family")))
            if isinstance(author, dict) else str(author)
            for author in value
        )
    return text_key(value)


def identifiers(row, doi_key, title_key):
    doi = doi_key(row.get("doi") or row.get("DOI"))
    if doi and not re.fullmatch(r"10\.\d{4,9}/\S+", doi):
        raise ValueError("INVALID_DOI_FORM")
    arxiv = text_key(row.get("arxiv_id"))
    if not arxiv:
        url = str(row.get("source_url") or row.get("url") or row.get("URL") or "")
        parsed = urlsplit(url)
        if parsed.hostname in {"arxiv.org", "www.arxiv.org", "export.arxiv.org"}:
            arxiv = re.sub(r"^/(?:abs|pdf|html)/", "", parsed.path).removesuffix(".pdf").strip("/")
    arxiv = re.sub(r"^arxiv:\s*", "", arxiv)
    if arxiv and not re.fullmatch(r"(?:\d{4}\.\d{4,5}|[a-z.\-]+/\d{7})(?:v[1-9]\d*)?", arxiv):
        raise ValueError("INVALID_ARXIV_ID")
    version = text_key(row.get("version_label"))
    arxiv_work = re.sub(r"v[1-9]\d*$", "", arxiv)
    arxiv_revision = arxiv[len(arxiv_work):]
    pmid = str(row.get("pmid") or "").strip()
    pmcid = str(row.get("pmcid") or "").strip().upper()
    if (pmid and not pmid.isdecimal()) or (pmcid and not re.fullmatch(r"PMC\d+", pmcid)):
        raise ValueError("INVALID_PUBMED_ID")
    title, authors, year, venue = (
        title_key(row.get("title")), author_key(row.get("authors") or row.get("author")),
        text_key(row.get("year") or row.get("issued")), text_key(row.get("venue")),
    )
    if doi:
        work = "doi:" + doi
    elif arxiv:
        work = "arxiv:" + arxiv_work
    elif pmid:
        work = "pmid:" + pmid
    elif pmcid:
        work = "pmcid:" + pmcid
    elif title and authors and year and venue:
        work = "metadata:" + digest([title, authors, year, venue])
    else:
        # Weak records remain separate across observations, even with identical titles.
        work = "observation:" + digest([row.get("observed_input"), row.get("observed_line"), row.get("record_id"),
                                        title, authors, year, venue, row.get("source_url") or row.get("url"),
                                        row.get("source_identifier")])
    label = version or arxiv_revision
    if version and arxiv_revision and version != arxiv_revision:
        label = version + "/" + arxiv_revision
    return doi, arxiv, "W-" + digest(work)[:24], "V-" + digest([work, label])[:24]


def group_rows(rows, doi_key, title_key, *, legacy_ids=False):
    groups = {}
    for raw in rows:
        row = dict(raw)
        doi, arxiv, work, version = identifiers(row, doi_key, title_key)
        if row.get("canonical_work_id") == work and row.get("version_id") and row["version_id"] != version:
            raise ValueError("VERSION_ID_MISMATCH")
        row.update(doi=doi, canonical_work_id=work, version_id=version)
        if arxiv:
            row["arxiv_id"] = arxiv
        groups.setdefault(version, []).append(row)

    records, conflicts = [], []
    titles, works = defaultdict(list), defaultdict(list)
    for number, (version, observations) in enumerate(groups.items(), start=1):
        row = dict(observations[0])
        row["record_id"] = f"P{number:05d}" if legacy_ids else "R-" + version[2:]
        row["observations"] = observations
        row["verification_status"] = "NOT_VERIFIED_BY_NORMALIZATION"
        for field in ("title", "authors", "year", "pmid", "pmcid"):
            normalize = {"title": title_key, "authors": author_key}.get(field, text_key)
            values = {}
            for item in observations:
                raw = item.get(field) or (item.get("author") if field == "authors" else "")
                key = normalize(raw)
                if key:
                    values.setdefault(key, raw)
            if len(values) > 1:
                conflicts.append({"record_id": row["record_id"], "field": field, "values": list(values.values())})
        title = title_key(row.get("title"))
        if title:
            titles[title].append(row["record_id"])
        works[row["canonical_work_id"]].append(version)
        records.append(row)
    for row in records:
        row["related_versions"] = [version for version in works[row["canonical_work_id"]] if version != row["version_id"]]
        row["duplicate_candidates"] = [record for record in titles.get(title_key(row.get("title")), [])
                                       if record != row["record_id"]]
    return records, conflicts, [ids for ids in titles.values() if len(ids) > 1]
