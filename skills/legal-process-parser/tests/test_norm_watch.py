"""Batch 5 of the general audit: a change of law reaches the engines, the catalogue and the reader."""
from __future__ import annotations

import contextlib
import io
import json
import re
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

CORE = Path(__file__).resolve().parents[1]
ROOT = CORE.parents[1]
sys.path[:0] = [str(CORE), str(ROOT / "scripts")]
import catalog_recheck as recheck  # noqa: E402
import engine_norms_watch as watch  # noqa: E402
from scripts import legislation_lookup as lookup  # noqa: E402
from scripts.civil_monetary_engine import calculate_monetary_update  # noqa: E402
from scripts.deadline_calculator import calculate_deadline  # noqa: E402
from scripts.engine_norms import checked_on  # noqa: E402
from scripts.limitation_checker import PROFILES, check_limitation  # noqa: E402
from scripts.penal_dosimetry import calculate_lep_progression  # noqa: E402

LEP = "LEI:7210:1984"
OLD = "Art. 112. A pena será executada em forma progressiva: I - 16% (dezesseis por cento) da pena. (Inciso acrescido pela Lei nº 13.964, de 24/12/2019)\n"
NEW = "Art. 112. A pena será executada em forma progressiva: I - 1/6 (um sexto) da pena. (Inciso com redação dada pela Lei nº 15.402, de 8/5/2026)\n"


class Watcher(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.cache = Path(temp.name)
        self.norms = self.cache / "norms.json"
        self.official(OLD)
        norm = {"engine": "penal_dosimetry", "act": LEP, "article": "112", "rule": "Frações", "expect": ["forma progressiva"], "text_hash": "", "text_version": "", "read_on": ""}
        self.norms.write_text(json.dumps({"norms": [norm]}), encoding="utf-8")
        self.assertEqual(self.run_watch("--accept", "all"), 0)

    def official(self, text: str) -> None:
        (self.cache / "LEI_7210_1984.json").write_text(json.dumps({"act": LEP, "text": text, "text_hash": "h", "accessed_on": "2026-03-01", "source_url": "https://normas.leg.br/x",
                                                                   "meta": {"text_version": "Current"}}), encoding="utf-8")

    def run_watch(self, *args: str) -> int:
        with contextlib.redirect_stdout(io.StringIO()) as out:
            code = watch.main(["--norms", str(self.norms), "--cache", str(self.cache), *args])
        self.out = json.loads(out.getvalue())
        return code

    def test_new_law_is_reported_until_someone_accepts_it(self):
        self.assertEqual(self.run_watch(), 0)
        self.official(NEW)
        report = self.cache / "r.md"
        self.assertEqual(self.run_watch("--markdown", str(report)), 1)
        self.assertEqual(self.out["changed"], ["penal_dosimetry:LEI:7210:1984:112"])
        self.assertIn("15.402", report.read_text(encoding="utf-8"))
        self.assertEqual(self.run_watch("--accept", "penal_dosimetry:LEI:7210:1984:112"), 0)
        self.assertEqual(self.run_watch(), 0)

    def test_changed_hash_or_lost_rule_fails(self):
        data = json.loads(self.norms.read_text(encoding="utf-8"))
        data["norms"][0]["text_hash"] = "0" * 64
        self.norms.write_text(json.dumps(data), encoding="utf-8")
        self.assertEqual(self.run_watch(), 1)
        self.official("Art. 112. Revogado.\n")
        self.assertEqual(self.run_watch(), 1)
        self.assertEqual(self.run_watch("--accept", "all"), 2)
        self.assertEqual(self.run_watch("--accept", "motor:inexistente"), 2)

    def test_unread_law_is_not_reported_as_unchanged(self):
        with mock.patch.object(watch, "load_act", side_effect=OSError("sem rede")):
            self.assertEqual(self.run_watch(), 3)
        self.assertEqual(self.out["unread"], [LEP])

    def test_register_is_complete_and_reaches_the_results(self):
        norms = json.loads(watch.NORMS.read_text(encoding="utf-8"))["norms"]
        self.assertEqual(len({watch.key(n) for n in norms}), len(norms))
        for norm in norms:
            self.assertTrue(re.fullmatch(r"[0-9a-f]{64}", norm["text_hash"]) and norm["expect"], watch.key(norm))
            date.fromisoformat(norm["read_on"])
        result = calculate_deadline({"days": 15, "base_date": "2026-03-02"})
        self.assertEqual(result["norma_conferida_em"], checked_on("deadline_calculator"))
        self.assertIn("norma_conferida_em", calculate_lep_progression({"total_penalty": {"years": 6}, "offense_date": "2026-07-01", "base_execution_date": "2026-08-01"}))
        points = [{"date": f"2024-{month:02d}", "value": "0.5"} for month in (7, 8, 9)]
        self.assertIn("norma_conferida_em", calculate_monetary_update({"regime": "civil_lei_14905", "principal": "1000.00", "start_date": "2024-07-01", "end_date": "2024-07-31",
                                                                       "index_points": points, "ipca_points": points, "selic_points": points}))
        with self.assertRaises(ValueError):
            checked_on("motor_sem_registro")

    def test_portuguese_text_is_chosen_over_a_translation(self):
        def item(language, url):
            return {"inLanguage": language, "version": "Current", "contentUrl": url}
        with mock.patch.object(lookup, "_get_json", return_value={"encoding": [item("en", "https://x/en"), item("pt", "https://x/pt")]}):
            self.assertEqual(lookup.detail("urn:x")["content_url"], "https://x/pt")
        self.assertEqual(lookup.resolve(*lookup.parse_act("ADCT"))["urn"], lookup.ADCT_URN)


class NewLimitationRules(unittest.TestCase):
    def run_profile(self, profile: str, start: str, reference: str, **extra) -> dict:
        return check_limitation({"profile": profile, "start_date": start, "reference_date": reference, **extra})

    def test_tax_interruptions_restart_each_time(self):
        result = self.run_profile("ctn_art174_prescricao", "2015-03-02", "2026-10-01", interruptions=[
            {"date": "2018-05-10", "reason": "despacho citatório"}, {"date": "2022-07-01", "reason": "parcelamento"}])
        self.assertEqual((result["deadline_date"], result["extinguished"]), ("2027-07-01", False))
        self.assertEqual(result["deadline_first_interruption_only"], "2023-05-10")
        self.assertIn("LC 236/2026", " ".join(result["warnings"]))
        late = self.run_profile("ctn_art174_prescricao", "2015-03-02", "2026-08-01", interruptions=[{"date": "2021-05-10"}])
        self.assertTrue(late["extinguished"])
        self.assertNotIn("LC 236/2026", " ".join(late["warnings"]))

    def test_insurance_follows_the_new_law(self):
        old = self.run_profile("art206_p1_1ano_seguro", "2026-01-10", "2026-12-20")
        self.assertIn("revogado pela Lei 15.040/2024", " ".join(old["warnings"]))
        self.assertEqual(self.run_profile("l15040_art126_ii_1ano_segurado", "2026-01-12", "2026-12-20")["deadline_date"], "2027-01-12")
        third = self.run_profile("l15040_art126_iii_3anos_beneficiario_terceiro", "2025-06-10", "2026-12-20")
        self.assertEqual(third["deadline_date"], "2028-06-10")
        self.assertIn("discutível", " ".join(third["warnings"]))

    def test_sexual_crime_against_a_minor(self):
        result = self.run_profile("art206_p6_20anos_crime_sexual_crianca_adolescente", "2021-05-04", "2026-12-20")
        self.assertEqual(result["deadline_date"], "2041-05-04")
        self.assertIn("15.579/2026", " ".join(self.run_profile("art206_p3_3anos_reparacao_civil_enriquecimento", "2025-05-05", "2026-12-20")["warnings"]))
        self.assertIn("LC 236/2026", " ".join(self.run_profile("ctn_art150_p4_decadencia", "2024-05-06", "2026-12-20")["warnings"]))
        self.assertIn("l15040_art126_ii_1ano_segurado", PROFILES)


class Recheck(unittest.TestCase):
    def entry(self, on: str, **extra) -> dict:
        return {"id": "lep_art112", "kind": "statute", "law": "LEP (Lei 7.210/1984)", "provision": "art. 112", "subject": "Progressão.", "official_url": "u",
                "status": "localizado_no_texto_oficial", "status_note": "nota revista", "verified": {"on": on, "located": True, "capture_text_hash": "velho"}, **extra}

    def record(self, text: str, text_hash: str = "novo") -> dict:
        return {"text": text, "text_hash": text_hash, "accessed_on": "2026-12-22", "source_url": "s", "meta": {"text_version": "Current"}}

    def test_expired_check_is_renewed_only_without_later_amendment(self):
        with mock.patch.object(recheck, "load_act", return_value=self.record(NEW)):
            updated, problem = recheck.recheck(self.entry("2026-06-01"), Path("."))
            self.assertIsNone(problem)
            self.assertEqual((updated["verified"]["on"], updated["status_note"]), ("2026-12-22", "nota revista"))
            updated, problem = recheck.recheck(self.entry("2026-01-10"), Path("."))
        self.assertIsNone(updated)
        self.assertEqual(problem["problem"], "alterado_depois_da_conferencia")
        self.assertIn("15.402", problem["changes"][0])

    def test_scan_covers_checks_still_valid(self):
        with mock.patch.object(recheck, "load_act", return_value=self.record(NEW)):
            changed, unread = recheck.scan_changes({"domain": [self.entry("2026-04-01")]}, Path("."))
        self.assertEqual(([row["id"] for row in changed], unread), (["lep_art112"], []))
        with mock.patch.object(recheck, "load_act", side_effect=OSError("x")):
            self.assertEqual(recheck.scan_changes({"domain": [self.entry("2026-04-01")]}, Path(".")), ([], [LEP]))

    def test_queue_order_and_both_catalogues(self):
        rows = {"domain": [self.entry("2026-12-20"), self.entry("2026-12-20", id="nova", status="pendente_conferencia_oficial"), self.entry("2026-07-10", id="a_vencer")],
                "labor": [self.entry("2026-01-01", id="vencida"), self.entry("2026-01-01", id="sumula", kind="sumula_tst")]}
        self.assertEqual([entry["id"] for _, entry in recheck.candidates(rows, date(2026, 12, 22), 45)], ["vencida", "a_vencer", "nova"])

    def test_catalogue_layout_is_kept(self):
        for name, path in recheck.CATALOGS.items():
            text = path.read_text(encoding="utf-8")
            self.assertEqual(recheck.render(json.loads(text), name == "labor"), text, name)

    def test_acts_named_in_the_labour_catalogue(self):
        self.assertEqual(recheck.act_for("Emenda Constitucional 136/2025"), "EMC:136:2025")
        self.assertEqual(recheck.act_for("ADCT da Constituição Federal"), "ADCT")
        self.assertEqual(recheck.act_for("CLT (Decreto-Lei 5.452/1943)"), "DL:5452:1943")
        report = recheck.markdown({"checked_on": "2026-12-22", "queue": 1, "examined": 1, "located": 0, "unread_acts": ["ADCT"],
                                   "changed": [{"id": "x", "changes": ["(Lei nº 1)"], "last_read_on": "2026-01-01"}], "problems": [{"id": "y", "problem": "p"}]})
        for part in ("`x`: (Lei nº 1)", "`y`: p", "ADCT"):
            self.assertIn(part, report)


if __name__ == "__main__":
    unittest.main()
