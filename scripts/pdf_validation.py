"""Codex，2026-11-14：改编交付包 PDF 验收；来源许可见 fulltext-retriever-LICENSE.txt。"""

import hashlib
import re
import unicodedata
from pathlib import Path
from typing import Any


def title_tokens(value: str) -> set[str]:
    """英文按词、中文按相邻双字匹配，避免中文标题完全跳过检查。"""
    value = unicodedata.normalize("NFKC", value).casefold()
    tokens = set(re.findall(r"[a-z0-9]{3,}", value))
    for text in re.findall(r"[\u3400-\u9fff]+", value):
        tokens.update(text[i:i + 2] for i in range(max(1, len(text) - 1)))
    return tokens


def validate_file(path: Path, expected_title: str, expected_doi: str = "") -> dict[str, Any]:
    """分别记录 PDF 结构与身份检查；完整性不代表全文精读或证据已审核。"""
    result: dict[str, Any] = {"status": "missing", "sha256": None, "size_bytes": 0,
                              "page_count": None, "identity_status": "unchecked"}
    if not path.is_file():
        return result
    size = path.stat().st_size
    result["size_bytes"] = size
    if not 4096 <= size <= 30 * 1024 * 1024:
        result["status"] = "invalid_size"
        return result
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
        stream.seek(0)
        header = stream.read(16)
        stream.seek(max(0, size - 8192))
        tail = stream.read()
    result["sha256"] = digest.hexdigest()
    if not header.startswith(b"%PDF-") or b"%%EOF" not in tail:
        result["status"] = "invalid_pdf_signature"
        return result
    try:
        from pypdf import PdfReader
    except ImportError:
        result["status"] = "signature_valid_structure_unchecked"
        return result
    try:
        reader = PdfReader(str(path), strict=True)
        if reader.is_encrypted:
            result["status"] = "invalid_encrypted"
            return result
        result["page_count"] = len(reader.pages)
        if not result["page_count"]:
            result["status"] = "invalid_no_pages"
            return result
        text = "\n".join(page.extract_text() or "" for page in reader.pages[:2])
        observed = title_tokens(text)
        expected = title_tokens(expected_title)
        match = bool(expected) and len(expected & observed) * 100 >= len(expected) * 85
        compact_text = re.sub(r"\s+", "", text).casefold()
        result.update(status="valid", title_match=match,
                      doi_in_first_pages=bool(expected_doi) and expected_doi.casefold() in compact_text,
                      identity_status="title_matched" if match else "manual_review",
                      inspected_pages=min(2, result["page_count"]))
        # 标题检索不等于完整阅读；若 DOI 出现，只作为额外核对证据。
        return result
    except Exception as exc:
        result.update(status="invalid_parse_error", error_type=type(exc).__name__)
        return result
