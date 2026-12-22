"""Batch 4 of the general audit: one writer per case, tracked changes, HTML and arithmetic in DOCX."""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest import mock

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE))
from scripts.case_lock import LOCK_NAME, CaseBusy, case_lock  # noqa: E402
from scripts.document_formats import W, extract_eml, extract_html, extract_office  # noqa: E402
from scripts.docx_exporter import export_markdown_to_docx  # noqa: E402
from scripts.evidence_coverage import write_matrix  # noqa: E402
from scripts.ingest_document import run_ingest  # noqa: E402

HOLD = "import sys, time; sys.path.insert(0, sys.argv[1]); from scripts.case_lock import case_lock\nwith case_lock(sys.argv[2], 'teste'):\n    print('ok', flush=True); time.sleep(60)"


class Folder(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.case = self.root / "caso"


class OneWriter(Folder):
    def upload(self, name: str, count: int) -> Path:
        folder = self.root / name
        folder.mkdir()
        for index in range(count):
            (folder / f"{name}_{index:02d}.txt").write_text(f"Recibo {name} {index}: pago em 0{1 + index % 9}/03/2026.", encoding="utf-8")
        return folder

    def batch(self, folder: Path, **env: str) -> subprocess.Popen:
        return subprocess.Popen([sys.executable, str(CORE / "scripts" / "ingest_batch.py"), str(folder), "--output", str(self.case)],
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, env={**os.environ, "PYTHONIOENCODING": "utf-8", **env})

    def test_two_batches_at_once_keep_every_document(self):
        runs = [self.batch(self.upload(name, 25)) for name in ("a", "b")]
        outputs = [run.communicate(timeout=110) for run in runs]
        self.assertEqual([run.returncode for run in runs], [0, 0], [err[-400:] for _, err in outputs])
        memory = json.loads((self.case / "case_memory.json").read_text(encoding="utf-8"))
        self.assertEqual(len(memory["documents"]), 50)
        self.assertEqual(len(write_matrix(self.case)["items"]), 50)

    def test_second_process_is_refused_with_the_holder(self):
        holder = subprocess.Popen([sys.executable, "-c", HOLD, str(CORE), str(self.case)], stdout=subprocess.PIPE)
        self.addCleanup(holder.stdout.close)
        self.addCleanup(holder.wait)
        self.addCleanup(holder.kill)
        self.assertEqual(holder.stdout.readline().strip(), b"ok")
        run = self.batch(self.upload("a", 1), AUDITOR_PROCESSUAL_LOCK_WAIT="0")
        out, _ = run.communicate(timeout=60)
        self.assertEqual(run.returncode, 2)
        message = json.loads(out)["error"]
        self.assertIn(f"processo {holder.pid}", message)
        self.assertIn("Nada foi gravado", message)
        self.assertFalse((self.case / "recebimento.json").exists())
        holder.kill()  # a killed holder leaves nothing behind
        holder.wait()
        with case_lock(self.case, "teste", wait=5):
            pass

    def test_nested_calls_and_both_import_names(self):
        sys.path.insert(0, str(CORE / "scripts"))
        import case_lock as direct
        with case_lock(self.case, "fora", wait=0), direct.case_lock(self.case, "dentro", wait=0):
            with case_lock(self.case, "mais dentro", wait=0):
                self.assertTrue((self.case / LOCK_NAME).is_file())
        with mock.patch.dict(os.environ, {"AUDITOR_PROCESSUAL_LOCK_WAIT": "nada"}), case_lock(self.case, "espera inválida usa o padrão"):
            pass
        self.assertTrue(issubclass(CaseBusy, ValueError))

    def test_received_item_absent_from_the_memory_is_an_omission(self):
        source = self.root / "a.txt"
        source.write_text("Recibo A.", encoding="utf-8")
        run_ingest(source, self.case, task="ingest")
        ledger = json.loads((self.case / "recebimento.json").read_text(encoding="utf-8"))
        ledger["entries"].append({**ledger["entries"][0], "id": "x", "sha256": "f" * 64, "label": "perdido.txt"})
        (self.case / "recebimento.json").write_text(json.dumps(ledger), encoding="utf-8")
        row = next(r for r in write_matrix(self.case)["items"] if r["item_id"] == "f" * 64)
        self.assertEqual((row["item"], row["status"]), ("perdido.txt", "pendente_omissao"))
        self.assertIn("ingerir de novo", " ".join(row["pending_reasons"]))


class WordAndHtml(Folder):
    def docx(self, body: str) -> Path:
        path = self.root / "revisado.docx"
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("word/document.xml", '<w:document xmlns:w="' + W[1:-1] + '"><w:body>' + body + "</w:body></w:document>")
        return path

    def test_tracked_changes_are_marked(self):
        path = self.docx('<w:p><w:r><w:t>Multa de </w:t></w:r><w:del w:author="Banca A" w:date="2026-03-02T10:00:00Z"><w:r><w:delText>10%</w:delText></w:r></w:del>'
                         "<w:ins><w:r><w:t>20%</w:t></w:r></w:ins><w:r><w:t>.</w:t></w:r></w:p>")
        pages, warnings = extract_office(path)
        self.assertIn("Multa de [excluído por Banca A, 2026-03-02: 10%][inserido: 20%].", pages[0])
        self.assertTrue(any("Revisões controladas" in w for w in warnings))
        plain, clean = extract_office(self.docx("<w:p><w:ins/><w:r><w:t>Texto simples.</w:t></w:r></w:p>"))
        self.assertIn("Texto simples.", plain[0])
        self.assertNotIn("inserido", plain[0])

    def test_html_visible_text_and_hidden_finding(self):
        raw = ("<html><head><style>p{color:red}</style><script>var a='SCRIPT'</script></head><body><!-- rascunho --><h1>Ata</h1><p>Valor: R$&nbsp;10</p>"
               "<div style='display:none'>texto oculto<p>interno</p></div><p>Fim</p><input type='hidden' name='id' value='7'></body></html>")
        text, warnings = extract_html(raw)
        visible, hidden = text.split("[Conteúdo oculto do HTML")
        self.assertIn("Ata", visible)
        self.assertIn("Fim", visible)
        for absent in ("SCRIPT", "color", "<", "oculto", "rascunho"):
            self.assertNotIn(absent, visible)
        for present in ("texto oculto", "interno", "rascunho", "id=7"):
            self.assertIn(present, hidden)
        self.assertEqual(len(warnings), 2)
        self.assertEqual(extract_html("<p>Só texto</p>"), ("Só texto", []))

    def test_white_text_is_hidden_only_without_background(self):
        self.assertIn("oculto", extract_html("<p style='color:#fff'>instrução</p>")[0])
        self.assertNotIn("oculto", extract_html("<div style='background:#003'><p style='color:#fff'>Faixa</p></div>")[0])

    def test_html_file_and_mail_body(self):
        page = self.root / "print.html"
        page.write_text("<p>Pedido confirmado</p><script>x</script>", encoding="utf-8")
        run_ingest(page, self.case, task="ingest")
        stored = json.loads((self.case / "case_memory.json").read_text(encoding="utf-8"))["documents"][0]["pages"][0]["text"]
        self.assertEqual(stored.strip(), "Pedido confirmado")
        mail = self.root / "m.eml"
        mail.write_text("From: a@x.sintetico\nTo: b@x.sintetico\nSubject: S\nMIME-Version: 1.0\nContent-Type: text/html; charset=utf-8\n\n"
                        "<p>Corpo</p><span style='display:none'>rastro</span>", encoding="utf-8")
        pages, warnings = extract_eml(mail)
        self.assertIn("Conteúdo oculto", pages[0])
        self.assertTrue(any("conteúdo oculto" in w for w in warnings))


class DocxKeepsTheAccounts(Folder):
    def text(self, markdown: str) -> str:
        source, target = self.root / "peca.md", self.root / "peca.docx"
        source.write_text(markdown, encoding="utf-8")
        export_markdown_to_docx(source, target)
        with zipfile.ZipFile(target) as archive:
            root = ET.fromstring(archive.read("word/document.xml"))
        return "\n".join("".join(t.text or "" for t in p.iter(W + "t")) for p in root.iter(W + "p"))

    def test_arithmetic_survives(self):
        for source, expected in (("R$ 5*3=15 * 2", "R$ 5*3=15 * 2"), ("2 * 3 * 4", "2 * 3 * 4"), ("10%*2*3", "10%*2*3"), ("**5*3** = 15", "5*3 = 15"),
                                 ("a \\* b", "a * b"), ("**R$ 100,00** e *in verbis*", "R$ 100,00 e in verbis"), ("chave a_b_c e _itálico_", "chave a_b_c e itálico")):
            with self.subTest(source=source):
                self.assertIn(expected, self.text(source))
        self.assertIn("A | B", self.text("| Item | Nota |\n|---|---|\n| x | A \\| B |\n"))

    def test_every_digit_and_operator_of_a_long_piece(self):
        lines = ["# Memória de cálculo", ""]
        for index in range(1, 400):
            lines += [f"{index}*{index + 1}={index * (index + 1)}; saldo de **R$ {index}.{index % 1000:03d},{index % 100:02d}** * {index % 7 + 1} (nota *{index}*), "
                      f"período {index % 12 + 1:02d}/2026 + {index} - 1 / 2 = x", "", f"| V{index} | {index} * 2 | {index}% |", "|---|---|---|", f"| a | *{index}* | 3*{index} |", ""]
        source = "\n".join(lines)
        output = self.text(source)
        output = output[output.index("Memória de cálculo"):]  # after the review notice the exporter adds
        self.assertEqual(re.findall(r"\d+", output), re.findall(r"\d+", source))
        # The only asterisks that may go are the emphasis pairs written above.
        emphasis = 399 * (4 + 2 + 2)
        self.assertEqual(output.count("*"), source.count("*") - emphasis)
        for operator in "+=/%":
            self.assertEqual(output.count(operator), source.count(operator), operator)


if __name__ == "__main__":
    unittest.main()
