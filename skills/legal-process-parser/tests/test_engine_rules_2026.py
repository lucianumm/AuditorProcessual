"""Regras dos motores corrigidas na auditoria de 22/12/2026 (AG-02 a AG-08): um caso por linha do plano."""
from __future__ import annotations

import ast
import json
import re
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import civil_monetary_engine, deadline_calculator, limitation_checker, mcp_server, penal_dosimetry, social_security_calc, timesheet  # noqa: E402
from scripts.civil_monetary_engine import calculate_monetary_update  # noqa: E402
from scripts.deadline_calculator import calculate_deadline  # noqa: E402
from scripts.limitation_checker import check_limitation  # noqa: E402
from scripts.penal_dosimetry import calculate_lep_progression, calculate_penal_prescription  # noqa: E402
from scripts.spec_fields import reject_unknown  # noqa: E402


class DeadlineRules(unittest.TestCase):
    def calc(self, **spec):
        return calculate_deadline(spec)

    def test_public_entity_cited_by_domicilio_eletronico(self):
        # Res. CNJ 455/2022, art. 20, §§ 3º-A e 3º-B (redação da Res. 569/2024).
        spec = dict(days=15, rito="civel", intimation_mode="djen_citacao", recipient_kind="fazenda_publica", prerogative="fazenda_publica")
        confirmed = self.calc(base_date="2025-05-05", confirmation_date="2025-05-07", **spec)
        self.assertEqual(confirmed["dies_a_quo"], "2025-05-14")  # quinto dia útil
        weekend = self.calc(base_date="2025-05-07", **spec)  # 10º dia: sábado 17/05
        self.assertEqual(weekend["publication_or_effective_intimation_date"], "2025-05-17")
        self.assertEqual(weekend["dies_a_quo"], "2025-05-19")
        self.assertEqual([a["dies_a_quo"] for a in weekend["alternatives"] if "tácita" in a["reason"]], ["2025-05-20"])
        late = self.calc(base_date="2025-05-05", confirmation_date="2025-05-20", **spec)
        self.assertEqual(late["publication_or_effective_intimation_date"], "2025-05-15")

    def test_no_double_deadline_for_public_treasury_in_small_claims_courts(self):
        for rito, law in (("jef", "10.259"), ("jec", "12.153")):
            with self.subTest(rito=rito):
                res = self.calc(days=10, base_date="2026-08-03", rito=rito, prerogative="fazenda_publica")
                self.assertEqual((res["effective_days"], res["dies_ad_quem"]), (10, "2026-08-18"))
                self.assertTrue(any(law in w for w in res["warnings"]))
        self.assertEqual(self.calc(days=10, base_date="2026-08-03", rito="civel", prerogative="fazenda_publica")["effective_days"], 20)

    def test_disputed_double_deadline_is_only_an_alternative(self):
        res = self.calc(days=10, base_date="2026-08-03", rito="jef", prerogative="defensoria_publica")
        self.assertEqual(res["safe_deadline"], "2026-08-18")
        self.assertEqual(res["latest_arguable_deadline"], "2026-09-01")
        self.assertIn("LC 80/1994", res["alternatives"][0]["reason"])

    def test_publication_during_recess_counts_from_first_business_day_after_20_january(self):
        # STJ, AgInt no AREsp 2.498.962/BA: disponibilização 11/01/2023, publicação 12/01, início 23/01, fim 10/02/2023.
        res = self.calc(days=15, base_date="2023-01-11")
        self.assertEqual((res["publication_or_effective_intimation_date"], res["dies_a_quo"], res["dies_ad_quem"]),
                         ("2023-01-12", "2023-01-23", "2023-02-10"))
        # STJ, EDcl nos EDcl no AgInt no AREsp 1.754.744: intimação em 20/12/2019, início 21/01/2020, fim 10/02/2020.
        res = self.calc(days=15, base_date="2019-12-20", intimation_mode="in_person_or_hearing")
        self.assertEqual((res["dies_a_quo"], res["dies_ad_quem"]), ("2020-01-21", "2020-02-10"))
        for base in ("2026-12-18", "2027-01-07", "2027-01-18"):
            with self.subTest(base=base):
                self.assertEqual(self.calc(days=15, base_date=base)["dies_a_quo"], "2027-01-21")

    def test_local_holidays_are_not_presumed_and_give_two_dates(self):
        res = self.calc(days=15, base_date="2026-05-20")
        self.assertEqual((res["safe_deadline"], res["latest_arguable_deadline"]), ("2026-06-11", "2026-06-12"))
        self.assertTrue(any("Corpus Christi" in w for w in res["warnings"]))
        self.assertIn("1.003", res["alternatives"][0]["requires"])
        proven = self.calc(days=15, base_date="2026-05-20", local_holidays=[{"date": "2026-06-04", "name": "Corpus Christi"}])
        self.assertEqual(proven["dies_ad_quem"], "2026-06-12")
        carnaval = self.calc(days=5, base_date="2026-02-12")
        self.assertTrue(any("Carnaval" in w for w in carnaval["warnings"]))

    def test_electoral_period_is_continuous(self):
        res = self.calc(days=3, base_date="2026-09-04", rito="eleitoral", intimation_mode="in_person_or_hearing")
        self.assertEqual((res["dies_a_quo"], res["safe_deadline"]), ("2026-09-05", "2026-09-07"))
        self.assertEqual(res["latest_arguable_deadline"], "2026-09-10")
        explicit = self.calc(days=3, base_date="2026-09-04", rito="eleitoral", intimation_mode="in_person_or_hearing", electoral_period=True)
        self.assertEqual(explicit["alternatives"], [])
        ordinary = self.calc(days=3, base_date="2026-03-06", rito="eleitoral", intimation_mode="in_person_or_hearing")
        self.assertEqual(ordinary["dies_a_quo"], "2026-03-09")

    def test_prosecutor_in_criminal_matters_and_joint_litigants(self):
        res = self.calc(days=5, base_date="2026-08-03", rito="penal", prerogative="ministerio_publico", intimation_mode="in_person_or_hearing")
        self.assertEqual((res["effective_days"], res["dies_ad_quem"]), (5, "2026-08-10"))
        self.assertTrue(any("Súmula 116" in w for w in res["warnings"]))
        defender = self.calc(days=5, base_date="2026-08-03", rito="penal", prerogative="defensoria_publica", intimation_mode="in_person_or_hearing")
        self.assertEqual(defender["effective_days"], 10)
        labor = self.calc(days=8, base_date="2026-08-03", rito="trabalhista", process_medium="fisico", litisconsortes_dobra=True)
        self.assertEqual(labor["effective_days"], 8)
        self.assertTrue(any("OJ 310" in w for w in labor["warnings"]))

    def test_electronic_portal_warns_about_djen_and_tacit_notice_in_recess(self):
        res = self.calc(days=15, base_date="2027-01-04", intimation_mode="portal_eletronico")
        self.assertEqual(res["dies_a_quo"], "2027-01-21")
        self.assertTrue(any("DJEN" in w for w in res["warnings"]))
        self.assertTrue(any("tácita" in a["reason"] for a in res["alternatives"]))

    def test_criminal_deadline_crossing_recess_offers_article_798a(self):
        res = self.calc(days=5, base_date="2024-12-17", rito="penal", intimation_mode="in_person_or_hearing")
        self.assertEqual(res["safe_deadline"], "2025-01-07")
        self.assertTrue(any("798-A" in a["reason"] for a in res["alternatives"]))


class LimitationRules(unittest.TestCase):
    def test_labor_five_year_term_with_law_14010(self):
        res = check_limitation({"profile": "trabalhista", "termination_date": "2024-06-01", "filing_date": "2025-05-10"})
        self.assertEqual(res["claims"][0]["quinquennial_from"], "2019-12-20")
        self.assertTrue(any("Tema 46" in w and "2020-05-10" in w for w in res["warnings"]))
        off = check_limitation({"profile": "trabalhista", "termination_date": "2024-06-01", "filing_date": "2025-05-10", "apply_lei_14010": False})
        self.assertEqual(off["claims"][0]["quinquennial_from"], "2020-05-10")

    def test_five_year_cutoff_boundaries_of_the_suspension(self):
        expected = {"2020-05-01": "2015-05-01", "2020-08-01": "2015-06-12", "2025-10-31": "2020-06-12", "2025-11-01": "2020-11-01"}
        for filing, cutoff in expected.items():
            with self.subTest(filing=filing):
                res = check_limitation({"profile": "trabalhista", "filing_date": filing})
                self.assertEqual(res["claims"][0]["quinquennial_from"], cutoff)

    def test_civil_term_extended_by_141_days(self):
        spec = {"profile": "art206_p3_3anos_reparacao_civil_enriquecimento", "start_date": "2019-01-10", "reference_date": "2022-03-01"}
        res = check_limitation(spec)
        self.assertEqual((res["deadline_date"], res["deadline_without_lei_14010"], res["extinguished"]), ("2022-05-31", "2022-01-10", False))
        self.assertTrue(check_limitation({**spec, "apply_lei_14010": False})["extinguished"])

    def test_suspension_running_past_the_term_shifts_it_entirely(self):
        # Em 12/06/2020 faltavam 20 dias (até 01/07); retomados em 31/10, terminam em 19/11/2020.
        res = check_limitation({"profile": "art206_p3_3anos_reparacao_civil_enriquecimento", "start_date": "2017-07-01", "reference_date": "2020-11-19"})
        self.assertEqual((res["deadline_date"], res["extinguished"]), ("2020-11-19", False))

    def test_public_law_terms_are_not_suspended_by_presumption(self):
        res = check_limitation({"profile": "dl20910_art1_5anos", "start_date": "2017-07-03", "reference_date": "2022-07-04"})
        self.assertFalse(res["lei_14010_applied"])
        self.assertEqual(res["deadline_date"], "2022-07-03")

    def test_biennial_ending_without_court_business(self):
        base = {"profile": "trabalhista", "termination_date": "2024-11-20", "notice_days": 30}
        inside = check_limitation({**base, "filing_date": "2027-01-07"})
        row = inside["claims"][0]
        self.assertEqual((row["biennial_deadline"], row["biennial_deadline_next_filing_day"], row["biennial_ok"]), ("2026-12-20", "2027-01-07", True))
        self.assertTrue(any("só pela prorrogação" in w for w in inside["warnings"]))
        self.assertFalse(check_limitation({**base, "filing_date": "2027-01-08"})["claims"][0]["biennial_ok"])

    def test_ongoing_contract_minor_worker_and_notice_limits(self):
        ongoing = check_limitation({"profile": "trabalhista", "filing_date": "2026-12-22"})
        self.assertTrue(ongoing["contract_ongoing"])
        self.assertEqual((ongoing["deadline_date"], ongoing["claims"][0]["quinquennial_from"]), (None, "2021-12-22"))
        minor = check_limitation({"profile": "trabalhista", "birth_date": "2006-03-10", "termination_date": "2022-05-01", "notice_type": "trabalhado",
                                  "filing_date": "2026-03-10"})
        self.assertEqual((minor["dies_a_quo"], minor["deadline_date"], minor["claims"][0]["quinquennial_from"]), ("2024-03-10", "2026-03-10", None))
        base = {"profile": "trabalhista", "termination_date": "2025-05-01", "filing_date": "2026-01-10"}
        for days in (-1, 91):
            with self.assertRaises(ValueError):
                check_limitation({**base, "notice_days": days})
        self.assertEqual(check_limitation({**base, "notice_days": 120, "notice_days_basis": "CCT 2025, cl. 20"})["notice_days"], 120)

    def test_topic_warnings_and_similar_claims(self):
        res = check_limitation({"profile": "trabalhista", "termination_date": "2023-01-31", "filing_date": "2024-06-01",
                                "claims": ["Horas extras", "FGTS", "Dano moral por acidente", "Anotação da CTPS"],
                                "prior_actions": [{"filing_date": "2023-05-02", "end_date": "2023-09-01", "claims": ["Horas extras e reflexos"]}]})
        text = " ".join(res["warnings"])
        for expected in ("ciência inequívoca", "Súmula 362", "art. 11, § 1º", "Pedidos parecidos"):
            self.assertIn(expected, text)


class TimesheetEC141(unittest.TestCase):
    def week(self, monday: str, days: int = 6, rule=None):
        start = date.fromisoformat(monday)
        rows = "".join(f"{(start + timedelta(days=i)).strftime('%d/%m/%Y')};08:00;12:00;13:00;17:00;;Folha 1\n" for i in range(days))
        return timesheet.apportion(timesheet.read_csv("data;entrada1;saida1;entrada2;saida2;situacao;fonte\n" + rows), rule or timesheet.clt_rule())

    def test_weekly_limit_by_period(self):
        for monday, expected in (("2026-11-02", "240"), ("2026-12-21", "360"), ("2027-12-20", "480")):
            with self.subTest(week=monday):
                self.assertEqual(self.week(monday)["totals"]["additional_weekly_minutes"], expected)

    def test_transition_week_shows_both_limits(self):
        res = self.week("2026-12-14")
        self.assertEqual(res["totals"]["additional_weekly_minutes"], "240")
        self.assertEqual(res["transition_weeks"][0]["additional_weekly_minutes_with_new_limit"], "360")
        self.assertIn("44h de 2026-12-14", timesheet.timesheet_markdown(res))

    def test_two_rest_days_and_outdated_supplied_rule(self):
        self.assertEqual(self.week("2026-12-21")["weeks_with_less_than_two_rest_days"], ["2026-12-21"])
        self.assertEqual(self.week("2026-12-21", 5)["weeks_with_less_than_two_rest_days"], [])
        old = {k: v for k, v in timesheet.clt_rule().items() if k != "weekly_phases"}
        self.assertTrue(any("44h por semana" in n for n in self.week("2026-12-21", rule=old)["notes"]))


class UnknownFields(unittest.TestCase):
    def test_suggestion_comment_keys_and_missing_field(self):
        with self.assertRaisesRegex(ValueError, "seria 'rito'"):
            calculate_deadline({"days": 5, "base_date": "2026-08-03", "ritto": "trabalhista"})
        with self.assertRaisesRegex(ValueError, "obrigatório ausente: base_date"):
            calculate_deadline({"days": 5})
        with self.assertRaisesRegex(ValueError, "seria 'notice_days'"):
            check_limitation({"profile": "trabalhista", "termination_date": "2025-01-01", "filing_date": "2026-01-01", "notice_day": 60})
        self.assertEqual(reject_unknown({"a": 1, "_nota": "x"}, {"a"}, "x")["a"], 1)
        with self.assertRaises(ValueError):
            reject_unknown([], {"a"}, "x")


class SentenceProgression(unittest.TestCase):
    """LEP, art. 112: Lei 15.358/2026 (25/03/2026) e Lei 15.402/2026 (08/05/2026)."""

    CASES = (
        # (fato, campos, exigência)
        ("2026-03-24", {"hediondo": True}, "40%"), ("2026-03-25", {"hediondo": True}, "70%"),
        ("2026-04-15", {"hediondo": True, "result_death": True}, "75%"), ("2026-04-15", {"feminicidio": True}, "75%"),
        ("2025-01-10", {"feminicidio": True}, "55%"), ("2024-10-09", {"feminicidio": True}, "50%"),
        ("2026-04-15", {"hediondo": True, "recidivism": "reincidente_especifico"}, "80%"),
        ("2026-04-15", {"hediondo": True, "result_death": True, "recidivism": "reincidente_especifico"}, "85%"),
        ("2026-04-15", {"organization_command": True}, "75%"), ("2026-04-15", {"militia": True}, "75%"),
        ("2026-05-07", {}, "16%"), ("2026-05-08", {}, "1/6"), ("2026-05-08", {"reincidente": True}, "20%"),
        ("2026-05-08", {"violence_or_grave_threat": True}, "25%"),
        ("2026-05-08", {"violence_or_grave_threat": True, "reincidente": True}, "30%"),
        ("2026-05-08", {"violence_or_grave_threat": True, "title_xii_cp": True}, "1/6"),
        # Retroage só a lei mais favorável.
        ("2023-01-08", {"violence_or_grave_threat": True, "title_xii_cp": True}, "1/6"),
        ("2023-01-08", {"violence_or_grave_threat": True, "title_xii_cp": True, "reincidente": True}, "20%"),
    )

    def test_requirement_by_offense_date(self):
        for day, fields, expected in self.CASES:
            with self.subTest(day=day, **fields):
                res = calculate_lep_progression({"offense_date": day, **fields})
                self.assertEqual(res["progression_requirement_label"], expected, res["normative_basis"])
                self.assertEqual(sum(item["applied"] for item in res["compared_laws"]), 1)

    def test_harsher_later_law_is_listed_and_not_applied(self):
        res = calculate_lep_progression({"offense_date": "2023-05-01", "hediondo": True})
        self.assertEqual(res["progression_requirement_label"], "40%")
        self.assertTrue(any("mais grave não aplicada" in w and "70%" in w for w in res["warnings"]))
        self.assertFalse(calculate_lep_progression({"offense_date": "2026-04-15", "militia": True})["livramento_condicional_barred"])
        self.assertTrue(calculate_lep_progression({"offense_date": "2026-04-15", "organization_command": True})["livramento_condicional_barred"])

    def test_article_115_exception(self):
        spec = {"penalty": {"years": 6}, "fact_date": "2025-08-01", "birth_date": "2006-01-01", "reference_date": "2034-08-01"}
        self.assertTrue(calculate_penal_prescription(spec)["art115_reduced_by_half"])
        barred = calculate_penal_prescription({**spec, "sexual_violence_against_woman": True})
        self.assertEqual((barred["art115_reduced_by_half"], barred["effective_prescription_years"]), (False, "12"))
        before = calculate_penal_prescription({**spec, "fact_date": "2025-07-03", "sexual_violence_against_woman": True})
        self.assertTrue(before["art115_reduced_by_half"])


def _points(values: dict[str, str]) -> list[dict[str, str]]:
    return [{"date": f"{month}-01", "value": value} for month, value in values.items()]


class MonetaryRules(unittest.TestCase):
    def test_civil_default_before_law_14905_is_selic(self):
        # SELIC de julho e agosto (1,00 + 0,50 = 1,50) e, em setembro, IPCA 1,00 e taxa legal 0,20.
        res = calculate_monetary_update({"regime": "civil_lei_14905", "principal": "1000.00", "start_date": "2024-07-01", "end_date": "2024-09-30",
                                         "selic_points": _points({"2024-07": "1.00", "2024-08": "0.50", "2024-09": "1.20"}),
                                         "ipca_points": _points({"2024-09": "1.00"})})
        self.assertEqual(res["phases_applied"][0]["mode"], "selic_unica")
        # Capital 1.000 x 1,01 = 1.010; juros 15,00 x 1,01 + 1.010 x 0,20% = 15,15 + 2,02.
        self.assertEqual((res["corrected_principal"], res["moratory_interest"]), ("1010.00", "17.17"))
        self.assertTrue(any("1368" in w for w in res["warnings"]))
        fixed = calculate_monetary_update({"regime": "civil_lei_14905", "principal": "1000.00", "start_date": "2024-07-01", "end_date": "2024-07-31",
                                           "fixed_monthly_interest_pct": "1.0", "index_points": _points({"2024-07": "0"})})
        self.assertTrue(any("título ou coisa julgada" in w for w in fixed["warnings"]))

    def requisition(self, selic: str, **extra):
        months = ("2025-10", "2025-11", "2025-12")
        return calculate_monetary_update({"regime": "fazenda_ec136", "debtor": "federal", "requisition_date": "2025-10-01", "principal": "1000.00",
                                          "start_date": "2025-10-01", "end_date": "2025-12-31", "ipca_points": _points({m: "0.50" for m in months}),
                                          "selic_points": _points({m: selic for m in months}), **extra})

    def test_requisition_uses_ipca_plus_two_percent_capped_by_selic(self):
        # IPCA 0,5% x 3 = 1,5075125%; juros 0,5%: 1.015,075125 x 1,005 = 1.020,1505.
        self.assertEqual(self.requisition("1.00")["grand_total"], "1020.15")
        # SELIC 0,60 x 3 = 1,80% < 2,015%: vale o teto.
        capped = self.requisition("0.60")
        self.assertEqual(capped["grand_total"], "1018.00")
        self.assertTrue(any("teto" in w for w in capped["warnings"]))
        with self.assertRaisesRegex(ValueError, "debtor"):
            self.requisition("1.00", debtor=None)

    def test_period_before_requisition_and_old_regime_warning(self):
        res = calculate_monetary_update({"regime": "fazenda_ec136", "debtor": "estadual_municipal", "requisition_date": "2025-06-10", "principal": "1000.00",
                                         "start_date": "2025-07-01", "end_date": "2025-08-31", "ipca_points": _points({"2025-08": "0.10"}),
                                         "selic_points": _points({"2025-07": "1.00", "2025-08": "1.00"})})
        self.assertEqual([p["mode"] for p in res["phases_applied"]], ["selic_unica", "ipca_2aa_cap_selic"])
        old = calculate_monetary_update({"regime": "fazenda_ec113", "principal": "1000.00", "start_date": "2025-09-01", "end_date": "2025-09-30",
                                         "selic_points": _points({"2025-09": "1.00"})})
        self.assertTrue(any("EC 136/2025" in w for w in old["warnings"]))


class McpContracts(unittest.TestCase):
    EXAMPLES = {
        "calculate_procedural_deadline": {"days": 15, "base_date": "2026-08-03"},
        "calculate_monetary_update": {"regime": "tributario_selic", "principal": "100.00", "start_date": "2026-01-01", "end_date": "2026-01-31",
                                      "selic_points": [{"date": "2026-01-01", "value": "1.00"}]},
        "calculate_social_security_time": {"sex": "M", "birth_date": "1965-01-10", "der": "2026-01-10",
                                           "periods": [{"start": "1990-01-01", "end": "2015-12-31", "special_years": 25}]},
        "calculate_penal_dosimetry": {"min_penalty": {"years": 1}, "max_penalty": {"years": 4}},
        "check_penal_prescription": {"penalty": {"years": 2}, "fact_date": "2020-01-10", "reference_date": "2026-01-10"},
        "calculate_sentence_progression": {"offense_date": "2026-04-15", "hediondo": True},
        "check_limitation_timeline": {"profile": "trabalhista", "termination_date": "2025-01-10", "filing_date": "2026-01-10"},
    }

    @staticmethod
    def call(name, arguments):
        response = mcp_server.MCPServer().handle_request({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": arguments}})
        return response["result"]["isError"], json.loads(response["result"]["content"][0]["text"])

    def test_declared_fields_work_and_extra_fields_are_refused(self):
        for name, example in self.EXAMPLES.items():
            with self.subTest(tool=name):
                failed, payload = self.call(name, example)
                self.assertFalse(failed, payload)
                failed, payload = self.call(name, {**example, "campo_inventado": 1})
                self.assertTrue(failed)
                self.assertIn("campo_inventado", payload["error"])

    def test_nested_unknown_field_is_refused(self):
        example = self.EXAMPLES["calculate_social_security_time"]
        failed, payload = self.call("calculate_social_security_time", {**example, "periods": [{"start": "1990-01-01", "end": "2015-12-31", "special_grade": 25}]})
        self.assertTrue(failed)
        self.assertIn("special_grade", payload["error"])

    def test_schema_equals_engine_fields(self):
        limitation = limitation_checker.SPEC_FIELDS | limitation_checker.LABOR_FIELDS
        engines = {"deadline": deadline_calculator.SPEC_FIELDS, "monetary": civil_monetary_engine.SPEC_FIELDS, "limitation": limitation,
                   "social_security": social_security_calc.SPEC_FIELDS, "dosimetry": penal_dosimetry.DOSIMETRY_FIELDS,
                   "penal_prescription": penal_dosimetry.PRESCRIPTION_FIELDS, "sentence_progression": penal_dosimetry.LEP_FIELDS}
        self.assertEqual(set(engines), set(mcp_server.ENGINE_INPUTS))
        for name, fields in engines.items():
            with self.subTest(engine=name):
                self.assertEqual(set(mcp_server.ENGINE_INPUTS[name]["properties"]), set(fields))

    def test_every_tool_declares_what_its_handler_reads_and_is_closed(self):
        tree = ast.parse(Path(mcp_server.__file__).read_text(encoding="utf-8"))
        reads = {node.name: set(re.findall(r"""args(?:\.get\(|\[)['"]([a-z_0-9]+)['"]""", ast.unparse(node)))
                 for node in tree.body if isinstance(node, ast.FunctionDef)}
        for spec in mcp_server.TOOL_SPECS:
            with self.subTest(tool=spec["name"]):
                handler = getattr(spec["handler"], "__name__", "")
                self.assertLessEqual(reads.get(handler, set()) - {"vault"}, set(spec["inputSchema"]["properties"]))
        self.assertTrue(all(t["inputSchema"]["additionalProperties"] is False for t in mcp_server.MCPServer().list_tools_metadata()))


if __name__ == "__main__":
    unittest.main()
