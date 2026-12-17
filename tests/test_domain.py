"""Domain and integration regression tests with synthetic fixtures."""
import copy
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL / "scripts"))

from domain_delivery import check_export, export, install
from domain_evidence import SECTIONS, match_quantity, quote_present
from domain_inputs import extract_pages, import_records, parse_bibtex, parse_ris, save
from domain_workflow import DISCIPLINES, MODULES, audit, changes, load_project


def run(root, *args):
    completed = subprocess.run([sys.executable, str(SKILL / "scripts/domain_builder.py"), str(root), *args],
                               capture_output=True, text=True)
    return completed.returncode, json.loads(completed.stdout)


class DomainTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.plan = {"domain": {"id": "test-domain", "title": "Test domain", "version": "1", "scope": "Synthetic tests"},
                     "records": "records.json", "sources": [], "pages": "pages.jsonl", "claims": [], "cards": [],
                     "evidence": [], "modules": {key: {"claim_ids": []} for key in MODULES}}

    def data(self, **changes):
        value = {"title": "Synthetic calibration", "authors": ["A"], "year": 2020, "venue": "A lab",
                 "doi": "https://doi.org/10.5555/FIXTURE", "record_id": "P1"}
        value.update(changes)
        return value

    def make_project(self):
        source = "Run A residual -7 mm."
        (self.root / "original.txt").write_text(source)
        pages = extract_pages(self.root, "original.txt", "S1")
        sha = pages[0]["source_sha256"]
        self.assertEqual(sha, hashlib.sha256(source.encode()).hexdigest())
        save(self.root, "articles.json", [self.data()])
        records = import_records(self.root, ["articles.json"])
        save(self.root, "records.json", records)
        version = records["records"][0]["version_id"]
        save(self.root, "pages.jsonl", pages, jsonl=True)
        self.plan["sources"].append({"id": "S1", "path": "original.txt", "sha256": sha, "page_count": 1,
                                     "record_id": "P1", "version_id": version, "identity_status": "verified"})
        self.plan["evidence"].append({"evidence_id": "E1", "record_id": "P1", "version_id": version, "source_id": "S1",
                                      "source_sha256": sha, "original_quote": "-7 mm", "claim": source,
                                      "structured_value": "-7", "unit": "mm", "page": 1,
                                      "semantic_review": {"status": "PASS", "reviewer": "fixture",
                                                          "reviewed_at": "2026-12-03", "rationale": "synthetic source"}})
        self.plan["cards"].append({"card_id": "CARD1", "record_id": "P1", "version_id": version, "discipline": "robotics-sensing",
                                   "planned_level": "L2", "reading_level": "L2", "reading_scope": "1 page",
                                   "sections": dict.fromkeys(SECTIONS, "Synthetic fixture"),
                                   "discipline_fields": dict.fromkeys(DISCIPLINES["robotics-sensing"], "unknown"),
                                   "evidence_ids": ["E1"], "methods": ["M", "M"], "applications": ["A"]})
        self.plan["claims"].append({"claim_id": "C1", "text": source, "kind": "fact", "evidence_ids": ["E1"]})
        self.plan["modules"]["domain_overview"]["claim_ids"] = ["C1"]
        save(self.root, "plan.json", self.plan)
        return load_project(self.root, "plan.json")

    def test_identity_and_conflict(self):
        data = [self.data(), self.data(doi="10.5555/fixture", authors=["B"]), self.data(doi="10.5555/other"),
                self.data(doi="", authors=["B"]), self.data(doi="", venue="B lab"),
                self.data(doi="10.5555/fixture", version_label="correction"), self.data(doi="10.5555/fixture", authors=["B"])]
        save(self.root, "articles.json", data)
        result = import_records(self.root, ["articles.json", "articles.json"])
        self.assertEqual(result["unique_count"], 5)
        self.assertEqual(result["input_record_count"], 7)
        self.assertEqual(result["records"][0]["doi"], "10.5555/fixture")
        self.assertEqual(result["conflicts"][0]["field"], "authors")
        self.assertEqual(result["records"][0]["related_versions"], [result["records"][-1]["version_id"]])
        self.assertGreater(len(result["legacy_aliases"]["P1"]), 1)
        self.assertTrue(all(row["peer_review_status"] == "unknown" for row in result["records"]))

    def test_intake_formats(self):
        (self.root / "ids.txt").write_text("10.5555/fixture\n2203.04900v1\nhttps://arxiv.org/abs/2203.04900v2\n")
        (self.root / "export.ris").write_text("TY  - RPRT\nTI  - A technical note\nAU  - A B\nPY  - 2020/01\nER  -\n")
        (self.root / "export.bib").write_text('@article{k,title={A {nested} title}, author="C D",year=2020,journal={J}}')
        result = import_records(self.root, ["ids.txt", "export.ris", "export.bib"])
        self.assertEqual(result["unique_count"], 5)
        self.assertEqual(result["records"][1]["canonical_work_id"], result["records"][2]["canonical_work_id"])
        self.assertEqual(result["records"][3]["peer_review_status"], "unknown")
        self.assertEqual(result["records"][4]["title"], "A {nested} title")
        with self.assertRaises(ValueError):
            parse_ris("TY  - RPRT\nTI  - Bad")
        with self.assertRaises(ValueError):
            parse_bibtex("@article{k,title={Unterminated}")

    def test_legacy_migration_and_dry_run(self):
        (self.root / "legacy.csv").write_text("record_id,title,authors,year,venue,doi\nP1,Synthetic calibration,A,2020,A lab,10.5555/fixture\n")
        result = subprocess.run([sys.executable, str(SKILL / "scripts/research_records.py"), "normalize", str(self.root),
                                 "--inputs", "legacy.csv", "--output", "legacy.json"], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout)
        code, data = run(self.root, "import", "--inputs", "legacy.json", "--output", "migrated.json", "--dry-run")
        self.assertEqual((code, data["status"]), (0, "IMPORT_PREVIEW"))
        self.assertFalse((self.root / "migrated.json").exists())
        self.assertEqual(run(self.root, "import", "--inputs", "legacy.json", "--output", "migrated.json")[0], 0)
        old = json.loads((self.root / "legacy.json").read_text())
        new = json.loads((self.root / "migrated.json").read_text())
        self.assertEqual(old["records"][0]["version_id"], new["records"][0]["version_id"])
        self.assertEqual(new["legacy_aliases"]["P00001"], [new["records"][0]["record_id"]])

    def test_number_units_and_compounds(self):
        self.assertTrue(quote_present("磁场传感器", "标定磁场传感器的位姿"))
        self.assertTrue(quote_present("3.3 mm", "结果为3.3 mm左右"))
        self.assertFalse(quote_present("7 mm", "负残差为−7 mm"))
        cases = [
            ("scalar", ["7"], "mm", "7 mm", True), ("scalar", ["7"], "mm", "17 mm", False),
            ("scalar", ["7"], "mm", "-7 mm", False), ("scalar", ["-7"], "mm", "−7 mm", True),
            ("scalar", ["1e-3"], "T", "1 × 10⁻³ T", True), ("scalar", ["1e-3"], "mT", "1e-3 T", False),
            ("scalar", ["0.5"], "%", "0.5%", True), ("scalar", ["0.5"], "%", "0.50 mm", False),
            ("interval", ["-2", "3"], "mm", "[-2, 3] mm", True),
            ("range", ["-2", "3"], "mm", "-2–3 mm", True),
            ("uncertainty", ["1", "0.1"], "mm", "1 ± 0.1 mm", True),
            ("scalar", ["3"], "m", "3 mm", False),
            ("scalar", ["3.3"], "mm", "误差为3.3 mm左右", True),
        ]
        for kind, values, unit, source, expected in cases:
            with self.subTest(source=source, unit=unit, values=values):
                self.assertEqual(match_quantity({"kind": kind, "values": values, "unit": unit}, source), expected)

    def test_evidence_hash_scope_numeric_and_semantic(self):
        project = self.make_project()
        self.assertEqual(audit(self.root, project)["mechanical_status"], "PASS")
        variant = copy.deepcopy(project)
        variant["claims"]["C1"]["text"] = "Different scientific claim"
        self.assertEqual(audit(self.root, variant)["claim_checks"]["C1"], "UNVERIFIED")
        variant = copy.deepcopy(project)
        variant["evidence"]["E1"]["unit"] = "m"
        self.assertEqual(audit(self.root, variant)["evidence_checks"]["E1"]["status"], "FAIL")
        variant = copy.deepcopy(project)
        variant["evidence"]["E1"].update(original_quote="7 mm", structured_value="7")
        self.assertEqual(audit(self.root, variant)["evidence_checks"]["E1"]["status"], "PARTIAL")
        variant = copy.deepcopy(project)
        variant["evidence"]["E1"]["table_id"] = "Table 1"
        variant["evidence"]["E1"]["row"] = "Unknown model"
        variant["evidence"]["E1"]["column"] = "value"
        self.assertEqual(audit(self.root, variant)["evidence_checks"]["E1"]["status"], "PARTIAL")
        variant = copy.deepcopy(project)
        variant["evidence"]["E1"]["page"] = 2
        self.assertEqual(audit(self.root, variant)["evidence_checks"]["E1"]["status"], "FAIL")
        variant = copy.deepcopy(project)
        variant["evidence"]["E1"]["semantic_review"]["status"] = "FAIL"
        self.assertEqual(audit(self.root, variant)["claim_checks"]["C1"], "FAIL")
        (self.root / "original.txt").unlink()
        self.assertEqual(audit(self.root, project)["evidence_checks"]["E1"]["status"], "BLOCKED")
        (self.root / "original.txt").write_text("Wrong bytes")
        self.assertEqual(audit(self.root, project)["evidence_checks"]["E1"]["status"], "FAIL")

    def test_cards_stats_and_aliases(self):
        project = self.make_project()
        self.assertEqual(audit(self.root, project)["stats"]["counts"]["methods"], {"M": 1})
        project["cards"]["CARD1"]["sections"].pop("method")
        self.assertEqual(audit(self.root, project)["card_checks"]["CARD1"]["status"], "FAIL")

    def test_incremental_versions_and_graph(self):
        project = self.make_project()
        old = audit(self.root, project)
        project["plan"]["domain"]["version"] = "2"
        old["domain"] = dict(old["domain"], version="1")
        record = next(iter(project["records"].values()))
        record["publication_status"] = "retracted"
        delta = changes(old, audit(self.root, project))
        self.assertIn("RETRACTED", delta["records"][record["record_id"]])
        for group, key in (("cards", "CARD1"), ("evidence", "E1"), ("claims", "C1"), ("modules", "domain_overview")):
            self.assertIn(key, delta["requires_review"][group])
        record["publication_status"] = "corrected"
        self.assertIn("CORRECTED", changes(old, audit(self.root, project))["records"][record["record_id"]])
        record["publication_status"] = old["corpus_fingerprints"][record["record_id"]]["publication_status"]
        record["source_status"] = "unavailable"
        self.assertEqual(changes(old, audit(self.root, project))["records"][record["record_id"]], ["SOURCE_UNAVAILABLE"])
        record["source_status"] = "unknown"
        record["layers"] = ["supporting"]
        self.assertIn("RECLASSIFIED", changes(old, audit(self.root, project))["records"][record["record_id"]])
        self.assertEqual(audit(self.root, project)["stats"]["denominator"], 1)

    def test_new_record_and_incremental_cli(self):
        old = audit(self.root, self.make_project())
        save(self.root, "old.json", old)
        save(self.root, "additional.json", [self.data(title="new source", doi="10.5555/extra", record_id="P2")])
        save(self.root, "newrecords.json", import_records(self.root, ["articles.json", "additional.json"]))
        self.plan["domain"]["version"] = "2"
        self.plan["records"] = "newrecords.json"
        self.plan["previous_audit"] = "old.json"
        save(self.root, "plan-v2.json", self.plan)
        args = ("sync", "--input", "plan-v2.json", "--previous", "old.json", "--output", "delta.json")
        self.assertEqual(run(self.root, *args)[0], 0)
        self.assertEqual(run(self.root, *args)[0], 0)
        report = json.loads((self.root / "delta.json").read_text())
        self.assertIn(["NEW"], report["change"]["records"].values())
        self.assertTrue(report["change"]["exports_require_review"])

    def test_package_integrity_install_rollback_and_paths(self):
        project = self.make_project()
        report = audit(self.root, project)
        for _ in range(2):
            export(self.root, "v1/test-domain", project, report, skill=True, shareable=False)
        self.assertFalse((self.root / "v1/test-domain/original.txt").exists())
        with self.assertRaises(ValueError):
            export(self.root, "share/test-domain", project, report, skill=True, shareable=True)
        self.assertEqual(install(self.root, "v1/test-domain", "test/test-domain", dry_run=True)["status"], "INSTALL_DRY_RUN")
        self.assertFalse((self.root / "test/test-domain").exists())
        install(self.root, "v1/test-domain", "test/test-domain", dry_run=False)
        self.assertEqual(run(self.root, "rollback", "--input", "v1/test-domain")[1]["status"], "PRIOR_SNAPSHOT_SELECTED")
        (self.root / "test/test-domain/data/cards.json").write_text("tampered")
        with self.assertRaises(ValueError):
            check_export(self.root / "test/test-domain")
        self.assertEqual(run(self.root, "import", "--inputs", "../articles.json", "--output", "out.json")[0], 2)

    def test_rejects_symlink(self):
        """Windows 无创建符号链接权限时只跳过此用例。"""
        self.make_project()
        try:
            (self.root / "link.json").symlink_to(self.root / "articles.json")
        except OSError as exc:
            if getattr(exc, "winerror", None) == 1314:
                self.skipTest("Windows denies symlink creation")
            raise
        self.assertEqual(run(self.root, "import", "--inputs", "link.json", "--output", "out.json")[0], 2)

    def test_html_response_rejected_as_pdf(self):
        (self.root / "login.pdf").write_text("<html>login</html>")
        self.assertEqual(run(self.root, "extract-pages", "--input", "login.pdf", "--source-id", "S1", "--output", "pages.jsonl")[0], 2)


if __name__ == "__main__":
    unittest.main()
