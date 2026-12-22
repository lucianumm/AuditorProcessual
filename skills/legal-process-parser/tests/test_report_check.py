"""Conferência do relatório entregue (regra 10 e revisão seletiva) — inclusive o produzido em chat sem código."""
from __future__ import annotations

import contextlib
import io
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE))
sys.path.insert(0, str(CORE / "scripts"))

from tests.reading import read_all  # noqa: E402
from scripts.evidence_coverage import record_attempt, write_matrix  # noqa: E402
from scripts.ingest_batch import ingest_batch  # noqa: E402
from scripts.intake_ledger import load_ledger  # noqa: E402
from scripts.report_check import (TEMPLATE_GUIDANCE, parse_line, check_file, check_matrix, check_pre_petition, check_progress,  # noqa: E402
                                  check_report, main)

TEMPLATES = CORE / "templates"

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
        self.assertEqual(write_matrix(self.case)["status"], "omission")  # the petition was extracted, not read
        read_all(self.case)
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


# Shape of the second real test (labor case, 2,081 pages): coverage by acronyms, focal reading.
ACRONYM_MATRIX = """# MATRIZ DE COBERTURA PROBATORIA
Status: T = extracao textual; F = conferencia focal; V = verificacao visual pontual; P = pendente.
| Arquivo/bloco | Cobertura | Elementos e pendencias |
|---|---|---|
| A 906 paginas | T todas; F inicial, sentenca | P leitura visual completa |
| B 524 paginas | T todas; F ficha | P anexos visuais |
"""
FOCAL_REPORT = """Extracao textual de 2081 paginas, com leitura focal de pecas e laudos; nao houve validacao visual
individual de todas as paginas. Links de atos audiovisuais nao foram reproduzidos.
"""
# Shape of the third real test (743 WhatsApp files): triage instead of exam, audios not transcribed.
TRIAGE_MATRIX = """| Arquivo | Tipo | Status |
|---|---|---|
| PTT-0001.opus | audio | Inventariado; sem transcricao/escuta semantica |
| IMG-0001.jpg | imagem | Triagem visual; texto pequeno nao integralmente transcrito |
| VID-0001.mp4 | video | Triagem visual de 7 quadros; audio nao analisado |
"""
TRIAGE_REPORT = """Conversa.txt, 2667 linhas. Leitura seletiva, texto integral extraido.
Videos: 14; quadros amostrais revisados. Sem transcricao de som.
"""


def andamento(seen=300, of=2081, om=3) -> str:
    return (f"Cobertura: 4 itens · 1 examinados · 0 com limitação · 0 pendentes (impossibilidade) · 0 não recebidos · "
            f"{om} omissões · Estado: ANDAMENTO ({seen} de {of} páginas vistas)")


class RealTestShapes(unittest.TestCase):
    def test_acronym_and_triage_states_are_not_gate_states(self):
        for text, count in ((ACRONYM_MATRIX, 2), (TRIAGE_MATRIX, 3)):
            with self.subTest(count=count):
                result = check_matrix(text)
                self.assertTrue(any(f"fora do gate em {count} linha" in e for e in result["errors"]), result["errors"])

    def test_selective_exam_in_any_layer_without_accents(self):
        for text in (FOCAL_REPORT, TRIAGE_REPORT, "Verificação visual pontual das fls. 14 e 20.",
                     "Vídeos revisados por quadros amostrais.", "Escuta por amostragem dos áudios."):
            with self.subTest(text=text[:40]):
                errors = check_report(text + "\n" + line(ex=4, imp=0, state="COMPLETA"))["errors"]
                self.assertTrue(any("Exame seletivo" in e or "Mídia sem transcrição" in e for e in errors), errors)

    def test_media_gaps_and_generic_media(self):
        errors = check_report("Sem transcricao de som nos 14 videos.\n" + line(ex=4, imp=0, state="COMPLETA"))["errors"]
        self.assertTrue(any("Mídia sem transcrição" in e for e in errors))
        warnings = check_report(FOCAL_REPORT.split("\n")[1] + "\n" + line())["warnings"]
        self.assertTrue(any("uma linha por mídia" in w for w in warnings), warnings)

    def test_neutral_wording_is_not_selective(self):
        text = ("Exame textual e visual de todas as páginas; transcrição integral dos 3 áudios.\n"
                + line(ex=4, imp=0, state="COMPLETA"))
        self.assertEqual(check_report(text)["status"], "ok", check_report(text)["errors"])


class ProgressDeliveries(unittest.TestCase):
    def test_andamento_accepts_omissions_with_warning(self):
        result = check_report("Lotes vistos: pp. 1–300.\n" + andamento())
        self.assertEqual(result["status"], "ok", result["errors"])
        self.assertTrue(any("não é auditoria" in w for w in result["warnings"]))
        self.assertEqual((result["coverage_line"]["vistos"], result["coverage_line"]["de"]), (300, 2081))

    def test_andamento_called_audit_is_refused(self):
        result = check_report("Auditoria focal parcial do processo.\n" + andamento())
        self.assertTrue(any("rotulado como auditoria" in e for e in result["errors"]))

    def test_progress_ranges(self):
        progress = check_progress((TEMPLATES / "progresso_visual.md").read_text(encoding="utf-8"))
        self.assertEqual((progress["seen"], progress["total"]), (300, 1430))
        self.assertEqual(progress["documents"][0]["faltam"], "301–906")
        self.assertEqual(progress["documents"][1]["faltam"], "1–524")
        outside = check_progress("| Documento | Total | Vistas |\n|---|---|---|\n| X | 10 | 1-5, 8, 12 |\n")
        self.assertEqual(outside["documents"][0]["faltam"], "6–7, 9–10")
        self.assertTrue(any("além do total" in e for e in outside["errors"]))


class Packages(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def package(self, files: dict[str, str], *, as_zip=False) -> Path:
        folder = Path(tempfile.mkdtemp(dir=self.root))
        for name, text in files.items():
            (folder / name).write_text(text, encoding="utf-8")
        if not as_zip:
            return folder
        import zipfile
        path = folder.with_suffix(".zip")
        with zipfile.ZipFile(path, "w") as archive:
            for name, text in files.items():
                archive.writestr("entrega/" + name, text)
        return path

    def test_chat_template_package_passes_in_folder_and_zip(self):
        matrix = (TEMPLATES / "matriz_cobertura_chat.md").read_text(encoding="utf-8")
        report = "Relatório.\n\nCobertura: 5 itens · 2 examinados · 1 com limitação · 1 pendentes (impossibilidade) · " \
                 "1 não recebidos · 0 omissões · Estado: AUDITORIA PARCIAL\n"
        for as_zip in (False, True):
            with self.subTest(as_zip=as_zip):
                path = self.package({"matriz_cobertura_probatoria.md": matrix, "relatorio_processual.md": report},
                                    as_zip=as_zip)
                result = check_file(path)
                self.assertEqual(result["status"], "ok", result["errors"])
                self.assertEqual(result["files"]["matriz"]["counts"]["nao_recebido"], 1)

    def test_line_must_equal_matrix_counts(self):
        matrix = (TEMPLATES / "matriz_cobertura_chat.md").read_text(encoding="utf-8")
        report = line(total=5, ex=3, imp=1, nr=1)
        result = check_file(self.package({"matriz_cobertura_probatoria.md": matrix, "relatorio.md": report}))
        self.assertTrue(any("diverge da tabela da matriz" in e for e in result["errors"]), result["errors"])

    def test_impossibility_requires_attempts(self):
        rows = "| Item | Tentativas | Estado |\n|---|---|---|\n| D1 | — | pendente_impossibilidade |\n"
        self.assertTrue(any("sem tentativa" in e for e in check_matrix(rows)["errors"]))

    def test_real_shapes_fail_as_a_package(self):
        result = check_file(self.package({"matriz_cobertura_probatoria.md": TRIAGE_MATRIX,
                                          "relatorio_processual.md": TRIAGE_REPORT}, as_zip=True))
        self.assertEqual(result["status"], "fail")
        joined = " ".join(result["errors"])
        for expected in ("fora do gate", "ausente do corpo", "Exame seletivo"):
            self.assertIn(expected, joined)
        missing = check_file(self.package({"notas.md": "texto"}))
        self.assertTrue(any("sem matriz" in e for e in missing["errors"]))
        self.assertTrue(any("sem relatório" in e for e in missing["errors"]))

    def test_progress_must_match_andamento_and_block_complete(self):
        progress = (TEMPLATES / "progresso_visual.md").read_text(encoding="utf-8")
        matrix = "| Item | Estado |\n|---|---|\n| A | examinado |\n"
        wrong = check_file(self.package({"matriz.md": matrix, "progresso_visual.md": progress,
                                         "relatorio.md": andamento(seen=400, of=1430, om=0).replace("4 itens · 1", "1 itens · 1")}))
        self.assertTrue(any("progresso registra 300 de 1430" in e for e in wrong["errors"]), wrong["errors"])
        complete = check_file(self.package({"matriz.md": matrix, "progresso_visual.md": progress,
                                            "relatorio.md": line(total=1, ex=1, imp=0, state="COMPLETA")}))
        self.assertTrue(any("ainda não vista" in e for e in complete["errors"]), complete["errors"])

    def test_generated_matrix_markdown_is_read(self):
        upload = self.root / "envio"
        upload.mkdir()
        (upload / "peticao.txt").write_text("Petição inicial.", encoding="utf-8")
        case = self.root / "caso"
        ingest_batch(upload, case, task="audit")
        matrix = write_matrix(case)
        result = check_matrix((case / "matriz_cobertura_probatoria.md").read_text(encoding="utf-8"))
        self.assertEqual(result["errors"], [])
        self.assertEqual(result["counts"], {k: matrix["counts"].get(k, 0) for k in result["counts"]})


class AdmissionsInText(unittest.TestCase):
    """AG-13: who examined what, sentence by sentence (evaluation/coverage_phrases.json)."""

    PHRASES = json.loads((Path(__file__).resolve().parents[3] / "evaluation" / "coverage_phrases.json").read_text(encoding="utf-8"))["phrases"]
    COMPLETE = line(ex=4, imp=0, state="COMPLETA")

    def refused(self, text: str) -> bool:
        return check_report(text + "\n" + self.COMPLETE)["status"] == "fail"

    def test_known_phrases(self):
        for row in self.PHRASES:
            if row["origin"] != "final":
                with self.subTest(id=row["id"], text=row["text"]):
                    self.assertEqual(self.refused(row["text"]), row["omission"])

    def test_unseen_legitimate_phrases_are_not_refused(self):
        # The recall on unseen admissions is low (1 of 10) and is published, not asserted as a quality.
        self.assertEqual([r["id"] for r in self.PHRASES if r["origin"] == "final" and not r["omission"] and self.refused(r["text"])], [])

    def test_quoted_sentence_is_a_warning(self):
        result = check_report("O gerente disse: \"não li o seu atestado\".\n" + self.COMPLETE)
        self.assertEqual(result["status"], "ok", result["errors"])
        self.assertTrue(any("quem fala" in w for w in result["warnings"]))

    def test_line_variants(self):
        base = self.COMPLETE
        for name, text in {"negrito": "**Cobertura:** " + base.split(": ", 1)[1].replace("Estado:", "**Estado:**"), "barra": base.replace(" · ", " | "),
                           "ponto e vírgula": base.replace(" · ", "; "), "marcador": base.replace(" · ", " • "), "nbsp": base.replace(" ", "\u00a0"),
                           "quebra": base.replace(" · Estado", "\n· Estado"), "sem auditoria": base.replace("AUDITORIA ", "")}.items():
            with self.subTest(variant=name):
                self.assertEqual((parse_line(text) or {}).get("estado"), "AUDITORIA COMPLETA")
        single = "Cobertura: 1 item · 1 examinado · 0 com limitação · 0 pendente (impossibilidade) · 0 não recebido · 0 omissão · Estado: COMPLETA"
        self.assertEqual(parse_line(single)["total"], 1)
        thousands = parse_line("Cobertura: 1.234 itens · 1.231 examinados · 0 com limitação · 0 pendentes (impossibilidade) · 0 não recebidos · "
                               "3 omissões · Estado: ANDAMENTO (300 de 2.081 páginas)")
        self.assertEqual((thousands["total"], thousands["examinado"], thousands["vistos"], thousands["de"]), (1234, 1231, 300, 2081))
        self.assertTrue(any("com ressalvas" in e for e in check_report(base + " COM RESSALVAS")["errors"]))


class MatrixCoherence(unittest.TestCase):
    """AG-14: one test per gap found in the audit."""

    HEAD = "| Item | Unidades | Camadas exigidas | Camadas concluídas | Tentativas | Estado | Pendências e limitações |\n|---|---|---|---|---|---|---|\n"

    def errors(self, *rows: str) -> str:
        return " / ".join(check_matrix(self.HEAD + "\n".join(rows) + "\n")["errors"])

    def test_attempts_must_describe_something(self):
        for value in ("n/a", "não tentei", "nenhuma", "—", "", "não houve tentativa", "a tentar"):
            with self.subTest(value=value):
                self.assertIn("sem tentativa", self.errors(f"| a.opus | 0:42 | transcrição | — | {value} | pendente_impossibilidade | — |"))
        self.assertEqual(self.errors("| a.opus | 0:42 | transcrição | — | sessão sem áudio; transcrição local indisponível | pendente_impossibilidade | aguarda |"), "")

    def test_examined_with_exam_to_do(self):
        self.assertIn("exame por fazer", self.errors("| a.pdf | 3 páginas | texto | texto 1–3 | — | examinado | visual não feito |"))
        self.assertEqual(self.errors("| a.pdf | 3 páginas | texto | texto 1–3 | — | examinado | nada pendente |"), "")

    def test_required_layer_not_done_and_page_ranges(self):
        self.assertIn("não concluída: visual", self.errors("| a.pdf | 3 páginas | texto, visual | texto 1–3 | — | examinado | — |"))
        self.assertIn("visual: faltam as páginas 1001–2081", self.errors("| a.pdf | 2.081 páginas | texto, visual | texto 1–2.081; visual 1–1.000 | — | examinado | — |"))
        self.assertEqual(self.errors("| a.pdf | 2.081 páginas | texto, visual | todas | — | examinado | — |"), "")

    def test_repeated_item(self):
        row = "| a.pdf | 3 páginas | texto | texto 1–3 | — | examinado | — |"
        self.assertIn("repetido", self.errors(row, row))

    def test_summary_total_and_other_matrices_are_not_items(self):
        summary = "| Estado | Quantidade |\n|---|---|\n| examinado | 1 |\n| nao_recebido | 0 |\n\n"
        result = check_matrix(summary + self.HEAD + "| a.pdf | 3 páginas | texto | texto 1–3 | — | examinado | — |\n| **Total** | 3 | | | | 1 examinado | |\n")
        self.assertEqual((result["errors"], result["items"]), ([], 1))
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "matriz_teses.md").write_text("| Tese | Status |\n|---|---|\n| Horas extras | forte |\n", encoding="utf-8")
            (root / "matriz_cobertura_probatoria.md").write_text(self.HEAD + "| a.pdf | 3 páginas | texto | texto 1–3 | — | examinado | — |\n", encoding="utf-8")
            (root / "relatorio.md").write_text(line(total=1, ex=1, imp=0, state="COMPLETA"), encoding="utf-8")
            package = check_file(root)
            self.assertEqual(package["status"], "ok", package["errors"])
            self.assertEqual(package["files"]["matriz"]["files"], ["matriz_cobertura_probatoria.md"])

    def test_progress_with_thousands_and_words(self):
        progress = check_progress("| Documento | Total | Vistas |\n|---|---|---|\n| A | 2.081 | todas |\n| B | 10 | todas menos 3 |\n| Total | 2.091 | — |\n")
        self.assertEqual((progress["total"], progress["documents"][0]["vistas"]), (2091, 2081))
        self.assertLess(progress["documents"][1]["vistas"], 10)


class PrePetition(unittest.TestCase):
    FILLED = """# Ficha
## Via escolhida
Nova reclamação, rito ordinário.
## Pedidos e períodos
Horas extras 01/2024–12/2025.
## Pedido × processos anteriores
| Pedido | Período | Processos anteriores | Efeito | Fonte |
|---|---|---|---|---|
| Horas extras | 2024–2025 | 0000001-00.2020.5.00.0000: 2016–2019 | sem identidade | sentença |
## Prescrição
Fim do aviso projetado em 14/12/2025; bienal até 14/12/2027.
## Divergências entre fontes
DCB 02/08 no extrato, 03/08 na carta; prevalece a carta.
## Provas faltantes
Cartões de ponto de 2025.
## Cobertura
Cobertura: 4 itens · 3 examinados · 0 com limitação · 1 pendentes (impossibilidade) · 0 não recebidos · 0 omissões · Estado: AUDITORIA PARCIAL
"""

    def test_filled_sheet_passes_and_blank_template_fails(self):
        self.assertEqual(check_pre_petition(self.FILLED)["errors"], [])
        errors = check_pre_petition((TEMPLATES / "pre_peticao.md").read_text(encoding="utf-8"))["errors"]
        self.assertTrue(any("Cobertura" in e for e in errors), errors)

    def test_template_guidance_left_in_place(self):
        template = (TEMPLATES / "pre_peticao.md").read_text(encoding="utf-8")
        for guidance in TEMPLATE_GUIDANCE:
            self.assertIn(guidance, template)
        only_line = re.sub(r"Cobertura: N itens.*", line(total=4, ex=3, imp=1), template)
        self.assertTrue(any("Texto do modelo" in e for e in check_pre_petition(only_line)["errors"]))
        empty = self.FILLED.replace("Cartões de ponto de 2025.\n", "")
        self.assertTrue(any("Seção vazia" in e for e in check_pre_petition(empty)["errors"]))

    def test_missing_section_blank_cell_and_andamento(self):
        text = self.FILLED.replace("## Prescrição", "## Outros").replace("sem identidade", "—")
        errors = check_pre_petition(text)["errors"]
        self.assertTrue(any("Prescrição" in e for e in errors))
        self.assertTrue(any("coluna(s) vazia(s)" in e for e in errors))
        on_progress = self.FILLED.replace(self.FILLED.splitlines()[-1], andamento())
        self.assertTrue(any("ANDAMENTO" in e for e in check_pre_petition(on_progress)["errors"]))
        placeholder = self.FILLED.replace("Nova reclamação", "a definir")
        self.assertTrue(any("não preenchidos" in e for e in check_pre_petition(placeholder)["errors"]))

    def test_cli_pre_petition_and_package_role(self):
        path = Path(tempfile.mkdtemp()) / "pre_peticao.md"
        self.addCleanup(lambda: path.unlink(missing_ok=True))
        path.write_text(self.FILLED, encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main([str(path), "--pre-peticao"]), 0)
            path.write_text("# vazio", encoding="utf-8")
            self.assertEqual(main([str(path), "--pre-peticao"]), 3)


if __name__ == "__main__":
    unittest.main()
