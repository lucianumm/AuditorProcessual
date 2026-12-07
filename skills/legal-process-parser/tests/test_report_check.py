"""Conferência do relatório entregue (regra 10 e revisão seletiva) — inclusive o produzido em chat sem código."""
from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE))
sys.path.insert(0, str(CORE / "scripts"))

from scripts.evidence_coverage import record_attempt, write_matrix  # noqa: E402
from scripts.ingest_batch import ingest_batch  # noqa: E402
from scripts.intake_ledger import load_ledger  # noqa: E402
from scripts.report_check import check_file, check_report, main  # noqa: E402

GOOD = """# Auditoria
Exame textual e visual de todas as 152 páginas, em lotes (pp. 1–40, 41–80, 81–120, 121–152).

## Reconferência deste pedido
- Cobertura: 4 itens · 3 examinados · 0 com limitação · 1 pendentes (impossibilidade) · 0 não recebidos · 0 omissões · Estado: AUDITORIA PARCIAL
"""

# Shape of the real test (06/12/2026): selective visual review, line only in the annex.
SELECTIVE = """**Estado de cobertura:** PARCIAL — relatório de escopo abrangente, com revisão visual seletiva.
As peças centrais foram confrontadas em texto e, para as evidências de imagem decisivas, por inspeção visual seletiva.
Cobertura visual integral de todas as páginas não certificada.
**Cobertura:** consulte `matriz_cobertura_probatoria.md`; a contagem detalhada está registrada no anexo.
"""


def line(total=4, ex=3, lim=0, imp=1, nr=0, om=0, state="PARCIAL") -> str:
    return (f"Cobertura: {total} itens · {ex} examinados · {lim} com limitação · {imp} pendentes (impossibilidade) · "
            f"{nr} não recebidos · {om} omissões · Estado: AUDITORIA {state}")


class DeclarationRules(unittest.TestCase):
    def test_correct_report_passes_without_warnings(self):
        result = check_report(GOOD)
        self.assertEqual(result["status"], "ok", result["errors"])
        self.assertEqual(result["warnings"], [])
        self.assertEqual(result["coverage_line"]["estado"], "AUDITORIA PARCIAL")

    def test_real_test_shape_is_refused_for_both_reasons(self):
        errors = check_report(SELECTIVE)["errors"]
        self.assertTrue(any("ausente do corpo" in e and "anexo não basta" in e for e in errors))
        self.assertTrue(any("seletiva" in e and "omissão" in e for e in errors))

    def test_template_placeholder_is_not_a_declaration(self):
        text = "<!-- " + line() + " -->\nRelatório sem a linha preenchida."
        self.assertTrue(any("ausente" in e for e in check_report(text)["errors"]))

    def test_counts_and_state_must_be_coherent(self):
        cases = {
            line(total=5): "não fecham",
            line(ex=2, om=1): "omissão",
            line(ex=4, imp=0): "PARCIAL sem item pendente",
            line(state="COMPLETA"): "COMPLETA com item pendente",
        }
        for text, expected in cases.items():
            with self.subTest(expected=expected):
                self.assertTrue(any(expected in e for e in check_report(text)["errors"]), check_report(text)["errors"])
        self.assertEqual(check_report(line(ex=4, imp=0, state="COMPLETA"))["status"], "ok")
        self.assertEqual(check_report(line(ex=2, imp=1, nr=1, state="BLOQUEADA"))["status"], "ok")

    def test_selective_review_with_real_impossibility_is_a_warning(self):
        text = "Inspeção visual seletiva: pp. 90–152 ilegíveis após duas tentativas.\n" + line()
        result = check_report(text)
        self.assertEqual(result["status"], "ok")
        self.assertTrue(any("pendente por impossibilidade" in w for w in result["warnings"]))

    def test_integral_claim_only_in_complete_state(self):
        warned = check_report("Foi feita a revisão integral dos autos.\n" + line())["warnings"]
        self.assertTrue(any("integral" in w for w in warned))
        negated = check_report("A revisão integral não foi possível no prazo.\n" + line())["warnings"]
        self.assertFalse(any("integral" in w for w in negated))
        self.assertFalse(check_report("Revisão integral.\n" + line(ex=4, imp=0, state="COMPLETA"))["warnings"])

    def test_last_line_prevails(self):
        text = line(total=9) + "\n\nVersão final:\n" + line()
        result = check_report(text)
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["coverage_line"]["occurrences"], 2)


class AgainstTheCaseMatrix(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        upload = self.root / "envio"
        upload.mkdir()
        (upload / "peticao.txt").write_text("Petição inicial: espera de três horas no check-in.", encoding="utf-8")
        (upload / "programa.exe").write_bytes(b"MZ\x90\x00")
        self.case = self.root / "caso"
        ingest_batch(upload, self.case, task="audit")
        refused = next(e for e in load_ledger(self.case)["entries"] if e["status"] == "recusado")
        for step in ("host_capability", "local_tool"):
            record_attempt(self.case, item_id=refused["sha256"], step=step, tool="sintético", result="unavailable",
                           observed="Executável não é lido.")
        self.matrix = write_matrix(self.case)

    def write(self, text: str) -> Path:
        path = self.root / "relatorio.md"
        path.write_text(text, encoding="utf-8")
        return path

    def test_line_copied_from_the_matrix_passes(self):
        result = check_file(self.write("Relatório.\n\n> " + self.matrix["reconference_line"]), self.case)
        self.assertEqual(result["status"], "ok", result["errors"])

    def test_line_that_differs_from_the_matrix_is_refused(self):
        counts = self.matrix["counts"]
        forged = line(total=len(self.matrix["items"]), ex=len(self.matrix["items"]), imp=0, state="COMPLETA")
        self.assertGreater(counts["pendente_impossibilidade"], 0)
        errors = check_file(self.write(forged), self.case)["errors"]
        self.assertTrue(any("diverge da matriz" in e for e in errors))

    def test_cli_mcp_and_unified_command(self):
        report = self.write("Relatório sem linha.")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main([str(report)]), 3)
            self.assertEqual(main([str(self.root / "inexistente.md")]), 2)
        good = self.write(self.matrix["reconference_line"])
        from scripts.auditor import main as auditor
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            self.assertEqual(auditor(["conferir-relatorio", str(good), "--caso", str(self.case)]), 0)
        self.assertEqual(json.loads(buffer.getvalue())["status"], "ok")
        import mcp_server
        with mock.patch.dict("os.environ", {"AUDITOR_PROCESSUAL_ROOTS": str(self.root)}):
            result = mcp_server._tool_evidence_coverage({"output_dir": str(self.case), "action": "check_report",
                                                         "report_path": str(good)})
        self.assertEqual(result["status"], "ok")


if __name__ == "__main__":
    unittest.main()
