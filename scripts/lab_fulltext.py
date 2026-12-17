"""Codex，2026-11-14：OSTI/OpenReview/PLOS 公开全文获取、PDF 验收和原流程清单。

只生成新 run，不更新证据卡或审核状态；采用交付包的逐输入记录和二次验收设计。
"""

import argparse
import copy
import csv
import hashlib
import html
import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, quote, urlencode, urljoin, urlsplit

import requests

from pdf_validation import validate_file

LAB = Path(__file__).resolve().parents[1]
HOSTS = {"www.osti.gov", "osti.gov", "openreview.net", "www.openreview.net",
         "api.crossref.org", "journals.plos.org"}
FIELDS = ("priority_id,title,doi,publisher_url,oa_pdf_url,attempted_routes,status,"
          "local_pdf_path,file_size_bytes,sha256,pdf_validated,access_or_license,"
          "attempted_at,failure_reason,manual_action_required,requested_filename").split(",")


def stamp() -> str:
    """记录实际获取 UTC 时间。"""
    return datetime.now(timezone.utc).isoformat()


def normalize(route: str, identifier: str) -> str:
    """只接受三类公开来源标识；OpenReview 标识保留大小写。"""
    identifier = identifier.strip()
    parts = urlsplit(identifier)
    if route == "plos":
        value = re.sub(r"^(https?://(dx\.)?doi.org/|doi:\s*)", "", identifier, flags=re.I)
        if not re.fullmatch(r"10\.1371/journal\.[a-z]+\.\d+", value, re.I):
            raise ValueError("PLOS requires a 10.1371 DOI")
        return value.casefold()
    if route == "osti":
        doi = re.sub(r"^(https?://(dx\.)?doi.org/|doi:\s*)", "", identifier, flags=re.I)
        if re.fullmatch(r"10\.\d{4,9}/\S+", doi):
            return doi.casefold()
        value = parts.path.rstrip("/").split("/")[-1] if parts.scheme else identifier
        if parts.scheme and parts.hostname not in {"osti.gov", "www.osti.gov"}:
            raise ValueError("Not an OSTI URL")
        if not value.isascii() or not value.isdigit():
            raise ValueError("OSTI requires a numeric OSTI ID or official record URL")
        return value
    if route == "openreview":
        if parts.scheme:
            if parts.hostname not in {"openreview.net", "www.openreview.net"}:
                raise ValueError("Not an OpenReview URL")
            value = parse_qs(parts.query).get("id", [""])[0]
        else:
            value = identifier
        if not re.fullmatch(r"[A-Za-z0-9_-]{4,100}", value):
            raise ValueError("OpenReview requires a public note ID or forum URL")
        return value
    raise ValueError("Unknown route")


def request(url: str, attempts: list[dict], session: requests.Session) -> requests.Response:
    """仅访问固定公开域名；逐跳检查重定向并记录错误，不处理登录或验证码。"""
    for _ in range(5):
        parsed = urlsplit(url)
        if parsed.scheme != "https" or parsed.hostname not in HOSTS or parsed.username or parsed.port not in (None, 443):
            raise ValueError("Source or redirect outside public route allowlist")
        response = session.get(url, timeout=(10, 40), allow_redirects=False, stream=True)
        attempts.append({"url": url, "http_status": response.status_code,
                         "content_type": response.headers.get("Content-Type"), "at": stamp()})
        if response.status_code in (301, 302, 303, 307, 308):
            target = response.headers.get("Location", "")
            response.close()
            if not target:
                raise ValueError("Redirect without Location")
            url = urljoin(url, target)
            continue
        if not response.ok:
            response.close()
            raise requests.HTTPError(f"HTTP {response.status_code}", response=response)
        return response
    raise ValueError("Too many redirects")


def metadata(url: str, attempts: list[dict], session: requests.Session) -> Any:
    """限制元数据大小，避免无界载入响应。"""
    with request(url, attempts, session) as response:
        chunks = bytearray()
        for chunk in response.iter_content(65536):
            chunks.extend(chunk)
            if len(chunks) > 2 * 1024 * 1024:
                raise ValueError("Metadata size exceeds limit")
    return json.loads(chunks)


def resolve(row: dict, attempts: list[dict], session: requests.Session) -> dict:
    """PLOS/OSTI 读取官方元数据；OpenReview 仅使用公开 PDF 直连。"""
    route, identifier = row["route"], row["normalized_identifier"]
    if route == "plos":
        raw = metadata("https://api.crossref.org/works/" + quote(identifier, safe=""), attempts, session)
        item = raw["message"]
        if str(item.get("DOI", "")).casefold() != identifier:
            raise ValueError("Metadata DOI mismatch")
        code = identifier.split("/", 1)[1].split(".")[1]
        journal = {"pone": "plosone", "pbio": "plosbiology", "pmed": "plosmedicine",
                   "pcbi": "ploscompbiol", "pgen": "plosgenetics", "ppat": "plospathogens",
                   "pntd": "plosntds", "pclm": "climate", "pdig": "digitalhealth",
                   "pgph": "globalpublichealth", "pstr": "sustainabilitytransformation",
                   "pwat": "water"}.get(code)
        if not journal:
            raise ValueError("PLOS journal not mapped; inspect official article URL manually")
        pdf = "https://journals.plos.org/" + journal + "/article/file?" + urlencode({"id": identifier, "type": "printable"})
        licenses = [entry.get("URL") for entry in item.get("license", []) if "creativecommons.org/" in entry.get("URL", "")]
        return {"title": item["title"][0], "doi": identifier, "pdf_url": pdf,
                "publisher_url": "https://doi.org/" + identifier, "license": licenses[0] if licenses else None,
                "license_evidence": "Crossref article record" if licenses else "unknown",
                "version_type": "version_of_record", "source_metadata": raw}
    if route == "osti":
        query = ("?" + urlencode({"doi": identifier, "rows": 10})) if identifier.startswith("10.") else "/" + identifier
        raw = metadata("https://www.osti.gov/api/v1/records" + query, attempts, session)
        items = raw if isinstance(raw, list) else [raw]
        item = next((value for value in items if str(value.get("osti_id")) == identifier
                     or str(value.get("doi", "")).casefold() == identifier), None)
        if not item:
            raise ValueError("OSTI metadata ID mismatch")
        urls = [link["href"] for link in item.get("links", []) if link.get("rel") == "fulltext"]
        if not urls:
            raise ValueError("No public fulltext in OSTI record")
        return {"title": item["title"], "doi": item.get("doi", ""), "pdf_url": urls[0],
                "publisher_url": "https://www.osti.gov/biblio/" + str(item["osti_id"]), "license": None,
                "license_evidence": "unknown; public availability is not a reuse license",
                "version_type": "unknown", "source_metadata": raw}
    if not row.get("title", "").strip():
        raise ValueError("OpenReview public PDF route requires expected title for identity checking")
    return {"title": row["title"], "doi": row.get("doi", ""),
            "pdf_url": "https://openreview.net/pdf?" + urlencode({"id": identifier}),
            "publisher_url": "https://openreview.net/forum?" + urlencode({"id": identifier}),
            "license": None, "license_evidence": "unknown; expected title supplied in input",
            "version_type": "unknown", "source_metadata": None}


def acquire(row: dict, run: Path, index: int, session: requests.Session) -> dict:
    """为每篇保留下载、元数据、数值校验和失败记录，不提升证据审核状态。"""
    result = {**row, "expected_title": row.get("title", ""), "attempts": [], "attempted_at": stamp(), "status": "NOT_FOUND",
              "local_pdf_path": "", "pdf_validated": False, "evidence_status": "unverified",
              "read_status": "not_read", "failure_reason": "", "manual_action_required": True}
    try:
        info = resolve(row, result["attempts"], session)
        if row.get("doi") and info.get("doi") and row["doi"].casefold() != info["doi"].casefold():
            raise ValueError("Input DOI disagrees with source metadata")
        result.update({key: value for key, value in info.items() if key != "source_metadata"})
        if info["source_metadata"] is not None:
            (run / "logs" / f"{index:04d}-metadata.json").write_text(
                json.dumps(info["source_metadata"], ensure_ascii=False, indent=2), encoding="utf-8")
        target = run / "downloads" / f"{index:04d}-{row['route']}.pdf"
        result["downloaded_file_path"] = target.relative_to(run).as_posix()
        with request(info["pdf_url"], result["attempts"], session) as response, target.open("xb") as stream:
            result["source_url"] = response.url
            size = 0
            deadline = time.monotonic() + 120
            for chunk in response.iter_content(65536):
                size += len(chunk)
                if size > 30 * 1024 * 1024 or time.monotonic() > deadline:
                    raise ValueError("PDF size or download duration exceeds limit")
                stream.write(chunk)
        result["retrieved_at_utc"] = stamp()
        check = validate_file(target, row.get("title") or info["title"], row.get("doi") or info["doi"])
        result.update(validation=check, sha256=check["sha256"], file_size_bytes=check["size_bytes"],
                      page_count=check["page_count"], validation_status=check["status"])
        if check["status"] != "valid":
            result.update(status="INVALID_PDF", failure_reason=check["status"])
        elif check["identity_status"] != "title_matched":
            result.update(status="MANUAL_REVIEW", failure_reason="PDF title identity could not be verified")
        else:
            result.update(status="DOWNLOADED_OA" if info["license"] else "DOWNLOADED_PUBLIC_LICENSE_UNKNOWN",
                          pdf_validated=True, manual_action_required=False,
                          local_pdf_path=target.relative_to(run).as_posix(), read_status="downloaded_pending_read")
    except requests.HTTPError as exc:
        code = exc.response.status_code if exc.response is not None else 0
        result.update(status="ACCESS_DENIED" if code in (401, 403, 429) else "NOT_FOUND",
                      failure_reason=f"HTTP {code}; stopped without authentication or alternate access")
    except requests.RequestException as exc:
        result.update(status="MANUAL_REVIEW", failure_reason=type(exc).__name__)
    except (ValueError, KeyError, IndexError, TypeError, OSError) as exc:
        result.update(status="MANUAL_REVIEW", failure_reason=f"{type(exc).__name__}: {str(exc)[:300]}")
    (run / "logs" / f"{index:04d}-result.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result


def run_batch(input_path: Path, output: Path) -> dict:
    """新目录逐输入执行、批内去重，兼容旧获取表，不回写任何历史资料。"""
    output = output.resolve()
    if not output.is_relative_to(LAB) or output == LAB:
        raise ValueError("Output must be a new directory inside scientific-workflow-lab")
    with input_path.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    if not rows or len(rows) > 20:
        raise ValueError("Each batch requires 1 to 20 input rows")
    for row in rows:
        row["route"] = row.get("route", "").strip().casefold()
        try:
            row["normalized_identifier"] = normalize(row["route"], row.get("identifier", ""))
        except ValueError as exc:
            row["input_error"] = str(exc)
            row["normalized_identifier"] = row.get("identifier", "")
    output.mkdir(parents=True, exist_ok=False)
    (output / "downloads").mkdir()
    (output / "logs").mkdir()
    (output / "input_manifest.csv").write_bytes(input_path.read_bytes())
    session = requests.Session()
    session.auth = lambda prepared: prepared
    session.headers["User-Agent"] = "ScientificWorkflowLab/1.0 (public fulltext retrieval)"
    # 凭据不从浏览器或用户配置导入；连接仍沿用系统网络代理。
    results, cache = [], {}
    try:
        for index, row in enumerate(rows, 1):
            if row.get("input_error"):
                results.append({**row, "input_index": index, "duplicate_of": None,
                                "status": "INVALID_INPUT", "failure_reason": row["input_error"],
                                "attempts": [], "attempted_at": stamp(), "pdf_validated": False,
                                "local_pdf_path": "", "manual_action_required": True,
                                "evidence_status": "unverified", "read_status": "not_read"})
                continue
            key = (row["route"], row["normalized_identifier"])
            if key in cache:
                result = copy.deepcopy(cache[key])
                result.update(input_index=index, duplicate_of=result["input_index"],
                              expected_title=row.get("title", ""),
                              priority_id=row.get("priority_id", ""))
                if result.get("local_pdf_path"):
                    check = validate_file(output / result["local_pdf_path"], row.get("title") or result["title"], row.get("doi") or result.get("doi", ""))
                    result["validation"] = check
                    if check["identity_status"] != "title_matched" or check["status"] != "valid":
                        result.update(status="MANUAL_REVIEW", local_pdf_path="", pdf_validated=False,
                                      manual_action_required=True, read_status="not_read",
                                      failure_reason="Duplicate input title or PDF validation disagrees")
            else:
                result = acquire(row, output, index, session)
                result.update(input_index=index, duplicate_of=None)
                cache[key] = copy.deepcopy(result)
            results.append(result)
            print(f"{index}/{len(rows)} {row['route']} {result['status']}", flush=True)
    finally:
        session.close()
    report = {"created_at": stamp(), "input_sha256": hashlib.sha256(input_path.read_bytes()).hexdigest(),
              "implementation_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              "validator_sha256": hashlib.sha256(Path(__file__).with_name("pdf_validation.py").read_bytes()).hexdigest(),
              "input_count": len(rows), "unique_count": len(cache),
              "accepted_unique_count": sum(bool(value["pdf_validated"]) for value in cache.values()),
              "accepted_input_count": sum(bool(value["pdf_validated"]) for value in results),
              "records": results, "evidence_status": "unverified", "base_directory": str(output)}
    (output / "download_manifest.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    with (output / "fulltext_acquisition.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS)
        writer.writeheader()
        for result in results:
            record = {key: result.get(key, "") for key in FIELDS}
            record.update(oa_pdf_url=result.get("pdf_url", ""), attempted_routes=result["route"],
                          access_or_license=result.get("license") or "unknown",
                          requested_filename=result.get("downloaded_file_path", ""))
            writer.writerow(record)
    failures = [item for item in results if item["manual_action_required"]]
    manual = "# 需要人工处理的全文\n\n" + "\n".join(
        f"- {item['route']} / {item['identifier']}: {item['status']} — {item['failure_reason']}\n"
        f"  来源：{item.get('publisher_url', '')}\n"
        "  请在浏览器确认访问权限；取得全文后交回本次 run，重新校验与精读，不把失败网页作为 PDF。"
        for item in failures)
    (output / "FULLTEXT_MANUAL_ACTION_REQUIRED.md").write_text(manual + "\n", encoding="utf-8")
    cards = "".join(f"<tr><td>{html.escape(item['route'])}</td><td>{html.escape(item.get('title') or item['identifier'])}</td><td>{html.escape(item['status'])}</td><td>{item.get('page_count', '—')}</td><td>{('<a href=' + json.dumps(item['local_pdf_path']) + '>PDF</a>') if item['local_pdf_path'] else '需人工处理'}</td></tr>" for item in results)
    (output / "FULLTEXT_DOWNLOAD_REPORT.html").write_text(
        '<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>公开全文获取验收</title>'
        '<style>body{max-width:1100px;margin:40px auto;padding:20px;font:16px/1.7 sans-serif;color:#17354a}table{border-collapse:collapse;width:100%}td,th{border:1px solid #ccc;padding:10px;overflow-wrap:anywhere}@media print{body{margin:0}}</style>'
        '<h1>公开全文获取验收</h1><p>Codex，2026-11-14。仅检查文件与论文标题；未完成全文精读，证据审核状态保持 unverified。公开可下载不等于取得再分发许可。</p>'
        '<p><a href="download_manifest.json">完整下载清单</a> · <a href="fulltext_acquisition.csv">原流程兼容表</a> · <a href="FULLTEXT_MANUAL_ACTION_REQUIRED.md">人工处理</a></p>'
        '<table><tr><th>路线</th><th>文章</th><th>状态</th><th>页数</th><th>文件</th></tr>' + cards + '</table></html>', encoding="utf-8")
    return report


def main() -> int:
    """CLI 只接收明确的输入表与新输出目录。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="CSV: route,identifier,title,priority_id(optional),doi(optional)")
    parser.add_argument("--output", type=Path, required=True, help="New run directory inside this lab")
    args = parser.parse_args()
    report = run_batch(args.input, args.output)
    print(json.dumps({key: report[key] for key in ("input_count", "unique_count", "accepted_unique_count")}, ensure_ascii=False))
    return 0 if all(not item["manual_action_required"] for item in report["records"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
