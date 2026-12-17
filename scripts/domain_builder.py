#!/usr/bin/env python3
"""领域知识命令入口（Python 3.10+），Codex，2026-12-03 从 Cloud 1.1.0 适配。"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from domain_delivery import check_export, export, install
from domain_inputs import extract_pages, import_records, save
from domain_workflow import audit, changes, load_project
from research_records import probe, read_json, safe

SINGLE = {"schema-validate", "card-validate", "evidence-validate", "stats", "audit", "qa-report", "export", "build-skill"}
DIFF = {"diff", "invalidate", "sync"}


def parser():
    cli = argparse.ArgumentParser(description="Scientific Workflow Lab 领域知识构建、核验和维护")
    cli.add_argument("root", type=Path)
    commands = cli.add_subparsers(dest="command", required=True)
    commands.add_parser("probe")
    for name in ("import", "normalize", "deduplicate"):
        command = commands.add_parser(name)
        command.add_argument("--inputs", nargs="+", required=True)
        command.add_argument("--output", required=True)
        command.add_argument("--dry-run", action="store_true")
    command = commands.add_parser("extract-pages")
    command.add_argument("--input", required=True)
    command.add_argument("--source-id", required=True)
    command.add_argument("--output", required=True)
    for name in sorted(SINGLE | DIFF):
        command = commands.add_parser(name)
        command.add_argument("--input", required=True)
        command.add_argument("--output", required=True)
        if name in {"export", "build-skill"}:
            command.add_argument("--shareable", action="store_true")
        if name in DIFF:
            command.add_argument("--previous", required=True)
    for name in ("check-skill", "rollback"):
        command = commands.add_parser(name)
        command.add_argument("--input", required=True)
    command = commands.add_parser("install")
    command.add_argument("--input", required=True)
    command.add_argument("--output", required=True)
    command.add_argument("--dry-run", action="store_true")
    return cli


def apply_previous(root, project, report):
    previous = project["plan"].get("previous_audit")
    if not previous:
        return
    old = read_json(root, previous)
    delta = changes(old, report)
    report["incremental_change"] = delta
    resolved = project["plan"].get("resolved_reviews", {})
    pending = set()
    for key in delta["requires_review"]["claims"]:
        if key not in report["claim_checks"]:
            continue
        if not isinstance(resolved.get(key), dict) or not all(resolved[key].get(field) for field in ("reviewer", "reviewed_at", "rationale")):
            pending.add(key)
            if report["claim_checks"][key] != "FAIL":
                report["claim_checks"][key] = "REVIEW_REQUIRED_AFTER_UPDATE"
    report["pending_incremental_claims"] = sorted(pending)
    if pending and report["mechanical_status"] == "PASS":
        report["mechanical_status"] = "PARTIAL"


def execute(args):
    root = args.root.resolve(strict=True)
    cmd = args.command
    if not root.is_dir():
        raise ValueError("RUN_ROOT_MUST_BE_DIRECTORY")
    if cmd == "probe":
        return {**probe(), "domain_schema_version": 1}
    if cmd in {"import", "normalize", "deduplicate"}:
        result = import_records(root, args.inputs)
        if not args.dry_run:
            save(root, args.output, result)
        return {"status": "IMPORT_PREVIEW" if args.dry_run else "NORMALIZED_CANDIDATES_ONLY",
                "records": result["unique_count"], "conflicts": len(result["conflicts"]),
                "inputs": len(args.inputs), "output": None if args.dry_run else args.output}
    if cmd == "extract-pages":
        result = extract_pages(root, args.input, args.source_id)
        save(root, args.output, result, jsonl=True)
        return {"status": "EXTRACTED_REQUIRES_REVIEW", "pages": len(result),
                "unreadable": sum(not page["text"].strip() for page in result)}
    if cmd in {"check-skill", "rollback"}:
        result = check_export(safe(root, args.input, True))
        if cmd == "rollback":
            return {**result, "status": "PRIOR_SNAPSHOT_SELECTED", "selected_path": args.input}
        return result
    if cmd == "install":
        return install(root, args.input, args.output, dry_run=args.dry_run)
    project = load_project(root, args.input)
    report = audit(root, project)
    if cmd in DIFF:
        old = read_json(root, args.previous)
        delta = changes(old, report)
        if cmd == "sync":
            if old["domain"]["version"] == report["domain"]["version"] and delta["exports_require_review"]:
                raise ValueError("CHANGED_SNAPSHOT_REQUIRES_NEW_VERSION")
            delta = {"snapshot": report, "change": delta}
        save(root, args.output, delta)
        return {"status": "DELTA_RECORDED", "output": args.output, "mechanical_status": report["mechanical_status"]}
    apply_previous(root, project, report)
    if cmd in {"export", "build-skill"}:
        return export(root, args.output, project, report, skill=cmd == "build-skill", shareable=args.shareable)
    selected = {"card-validate": report["card_checks"], "evidence-validate": report["evidence_checks"], "stats": report["stats"]}
    save(root, args.output, selected.get(cmd, report))
    return {"status": report["mechanical_status"], "output": args.output,
            "evidence": len(report["evidence_checks"]), "cards": len(report["card_checks"])}


def main():
    try:
        result = execute(parser().parse_args())
    except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError) as exc:
        code = str(exc) if isinstance(exc, ValueError) else ""
        if not code or not all(char.isascii() and (char.isupper() or char.isdigit() or char in "_:-") for char in code):
            code = f"INPUT_OR_RUNTIME_{type(exc).__name__.upper()}"
        print(json.dumps({"status": "ERROR", "code": code}))
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 3 if "FAIL" in {result["status"], result.get("mechanical_status")} else 0


if __name__ == "__main__":
    sys.exit(main())
