"""Bulk intake: many uploads, nothing silently dropped. All files are synthetic.

Mirrors docs/PLANO_MUITOS_DOCUMENTOS.md: case-wide reports (M1), refused files kept
visible (M2), password-protected PDFs (M3), linear versions and bundle (M4/M10), ZIP and
e-mail contents (M5), container not stuck (M6), batch reconciliation (M7), reading
progress (M8), file identity (M9) and the formats that used to be refused.
"""
from __future__ import annotations

import email.message
import hashlib
import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE))

from scripts.case_packet import reading_packet, reading_progress  # noqa: E402
from scripts.contracts import validate_contract  # noqa: E402
from scripts.corpus_reports import report_omissions  # noqa: E402
from scripts.document_formats import extract_bundle, extract_pptx, inspect_format  # noqa: E402
from tests.reading import read_all  # noqa: E402
from scripts.evidence_coverage import resolve_item, write_matrix  # noqa: E402
from scripts.ingest_batch import ingest_batch  # noqa: E402
from scripts.ingest_document import finalize_corpus, run_ingest  # noqa: E402
from scripts.intake_ledger import load_ledger, unaccounted  # noqa: E402
from tests.test_pje_ingestion import make_valid_png, text_pdf  # noqa: E402


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def encrypted_pdf(user: str, owner: str) -> bytes:
    from pypdf import PdfReader, PdfWriter
    writer = PdfWriter()
    writer.append(PdfReader(io.BytesIO(text_pdf(["Prontuario sintetico"]))))
    writer.encrypt(user_password=user, owner_password=owner)
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def minimal_pptx() -> bytes:
    buffer = io.BytesIO()
    ns = 'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"'
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("ppt/presentation.xml", f"<p:presentation {ns}/>")
        archive.writestr("ppt/slides/slide2.xml", f"<p:sld {ns}><a:t>Treinamento NR-35 realizado</a:t></p:sld>")
        archive.writestr("ppt/slides/slide1.xml", f"<p:sld {ns}><a:t>Capa do treinamento</a:t></p:sld>")
        archive.writestr("ppt/notesSlides/notesSlide2.xml", f"<p:notes {ns}><a:t>Sem lista de presença</a:t></p:notes>")
    return buffer.getvalue()


class Base(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.output = self.root / "saida"

    def write(self, name: str, data: bytes | str) -> Path:
        path = self.root / "uploads" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data.encode() if isinstance(data, str) else data)
        return path

    def memory(self) -> dict:
        return json.loads((self.output / "case_memory.json").read_text(encoding="utf-8"))

    def matrix(self) -> dict:
        return write_matrix(self.output)

    def row(self, item_id: str) -> dict:
        return next(r for r in self.matrix()["items"] if r["item_id"] == item_id)


class CaseWideReports(Base):
    DOCS = {"cat.txt": "Comunicação de acidente: queda de escada em 10/03/2026.",
            "aso.txt": "Atestado de saúde ocupacional emitido em 15/01/2026, apto.",
            "peticao.txt": "PETIÇÃO INICIAL. Requer indenização. Dispensa em 30/06/2026."}

    def test_reports_cover_every_document_and_order_dates(self):
        names = list(self.DOCS)
        for index, name in enumerate(names):
            run_ingest(self.write(name, self.DOCS[name]), self.output, task="audit" if index == len(names) - 1 else "ingest")
        memory = self.memory()
        for report in ("cronologia.md", "relatorio_auditoria.md", "mapa_provas.md", "matriz_documental.md",
                       "analise_juridica.md", "pendencias_e_prazos.md", "relatorio_andamento.md"):
            with self.subTest(report=report):
                self.assertEqual(report_omissions((self.output / report).read_text(encoding="utf-8"), memory), [])
        chronology = (self.output / "cronologia.md").read_text(encoding="utf-8")
        self.assertLess(chronology.index("15/01/2026"), chronology.index("10/03/2026"))
        self.assertLess(chronology.index("10/03/2026"), chronology.index("30/06/2026"))
        manifest = json.loads((self.output / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["corpus_reports"]["documents"], 3)
        self.assertIn("3 documentos", (self.output / "relatorio_auditoria.md").read_text(encoding="utf-8"))

    def test_single_document_keeps_the_per_run_reports(self):
        manifest = run_ingest(self.write("cat.txt", self.DOCS["cat.txt"]), self.output, task="audit")["manifest"]
        self.assertNotIn("corpus_reports", manifest)
        self.assertNotIn("CASO INTEIRO", (self.output / "relatorio_auditoria.md").read_text(encoding="utf-8"))


class NothingDisappears(Base):
    def test_refused_file_is_preserved_recorded_and_pending(self):
        run_ingest(self.write("fonte.txt", "Texto."), self.output, task="ingest")
        exe = self.write("programa.exe", b"MZ\x90\x00binario")
        with self.assertRaises(ValueError):
            run_ingest(exe, self.output, task="ingest")
        ledger = load_ledger(self.output)
        refused = [e for e in ledger["entries"] if e["status"] == "recusado"]
        self.assertEqual([(e["label"], e["category"]) for e in refused], [("programa.exe", "formato_nao_suportado")])
        self.assertTrue(list((self.output / "original").glob("*-programa.exe")))
        row = self.row(sha(exe.read_bytes()))
        self.assertEqual(row["status"], "pendente_omissao")
        self.assertIn("recebimento.md", [p.name for p in self.output.iterdir()])
        self.assertEqual(validate_contract(self.matrix(), "evidence_coverage.schema.json"), [])

    def test_refused_item_resolved_by_examined_conversion(self):
        exe = self.write("planta.dwg", b"AC1027 binario")
        with self.assertRaises(ValueError):
            run_ingest(exe, self.output, task="ingest")
        converted = self.write("planta.txt", "Planta convertida e descrita.")
        run_ingest(converted, self.output, task="ingest")
        resolve_item(self.output, item_id=sha(exe.read_bytes()), by=sha(converted.read_bytes()),
                     reason="Conversão integral feita pelo escritório")
        read_all(self.output)
        self.assertEqual(self.row(sha(exe.read_bytes()))["status"], "examinado")

    def test_password_pdf_is_a_recorded_refusal_and_owner_only_opens(self):
        locked = self.write("prontuario.pdf", encrypted_pdf("senha", "dono"))
        with self.assertRaisesRegex(ValueError, "PROTECTED_PDF"):
            run_ingest(locked, self.output, task="ingest")
        self.assertEqual(load_ledger(self.output)["entries"][-1]["category"], "protegido_por_senha")
        restricted = self.write("restrito.pdf", encrypted_pdf("", "dono"))
        manifest = run_ingest(restricted, self.output, task="ingest", vision_mode="never")["manifest"]
        self.assertIn("Prontuario", (self.output / "pages.jsonl").read_text(encoding="utf-8"))
        self.assertEqual(manifest["source"]["pages"], 1)

    def test_names_paths_and_duplicates_stay_distinguishable(self):
        a = self.write("a/declaracao.txt", "Testemunha A viu a queda.")
        b = self.write("b/declaracao.txt", "Testemunha B nega a queda.")
        run_ingest(a, self.output, source_label="a/declaracao.txt")
        run_ingest(b, self.output, source_label="b/declaracao.txt")
        copy = self.write("copia.txt", a.read_bytes())
        result = run_ingest(copy, self.output, source_label="copia.txt")
        self.assertEqual(result["intake"]["duplicate_of"], sha(a.read_bytes()))
        documents = {d["label"]: d for d in self.memory()["documents"]}
        self.assertEqual(set(documents), {"a/declaracao.txt", "b/declaracao.txt"})
        self.assertEqual(documents["a/declaracao.txt"]["aliases"], ["copia.txt"])
        self.assertEqual(documents["a/declaracao.txt"]["name"], "declaracao.txt")


class ContainersAndFormats(Base):
    def test_zip_with_entries_examined_is_not_stuck(self):
        laudo = "Laudo pericial sintético.".encode()
        bundle = self.root / "uploads" / "anexos.zip"
        bundle.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(bundle, "w") as archive:
            archive.writestr("laudo.txt.pdf", text_pdf(["LAUDO"]))
            archive.writestr("nota.txt", laudo)
        run_ingest(bundle, self.output, task="ingest")
        coverage = self.memory()["documents"][0]["coverage"]
        self.assertFalse(coverage.get("office_visual_review_pending", False))
        read_all(self.output)
        self.assertEqual(self.row(sha(bundle.read_bytes()))["status"], "examinado")

    def test_large_zip_is_inventoried_and_bomb_like_entry_refused_in_batch(self):
        bundle = self.root / "uploads" / "grande.zip"
        bundle.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(bundle, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("cftv.bin", b"\0" * (70 * 1024 * 1024))
            archive.writestr("importante.txt", "Texto importante.")
        segments, warnings = extract_bundle(bundle)
        self.assertIn("importante.txt", segments[0])
        self.assertTrue(any("cftv.bin" in w and "SHA-256" in w for w in warnings))
        ingest_batch(bundle.parent, self.output)
        labels = {d["label"] for d in self.memory()["documents"]}
        self.assertIn("grande.zip/importante.txt", labels)
        rows = [r for r in self.matrix()["items"] if "cftv.bin" in r["item"]]
        self.assertEqual(len(rows), 1)
        self.assertIn("compressão", rows[0]["pending_reasons"][0])

    def test_formats_that_used_to_be_refused(self):
        samples = {"foto.heic": b"\x00\x00\x00\x18ftypheic" + b"\x00" * 16, "foto.gif": b"GIF89a\x10\x00\x08\x00" + b"\x00" * 8,
                   "aula.pptx": minimal_pptx(), "contrato.doc": b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 32,
                   "email.msg": b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x01" * 32, "provas.rar": b"Rar!\x1a\x07\x00" + b"\x00" * 8,
                   "provas.7z": b"7z\xbc\xaf\x27\x1c" + b"\x00" * 8}
        for name, data in samples.items():
            with self.subTest(name=name):
                run_ingest(self.write(name, data), self.output, task="ingest")
        self.assertEqual(inspect_format(self.root / "uploads" / "provas.7z"), "conversion_required")
        rows = {r["item"]: r for r in self.matrix()["items"]}
        for name in ("contrato.doc", "email.msg", "provas.rar", "provas.7z"):
            self.assertIn("conversão", rows[name]["required_layers"])
        self.assertIn("visual", rows["foto.heic"]["required_layers"])
        with self.assertRaises(ValueError):
            inspect_format(self.write("falso.doc", "texto que finge ser doc"))

    def test_pptx_slides_in_order_with_notes(self):
        segments, warnings = extract_pptx(self.write("aula.pptx", minimal_pptx()))
        self.assertEqual([s.splitlines()[0] for s in segments], ["[Slide 1]", "[Slide 2]"])
        self.assertIn("Sem lista de presença", segments[1])

    def test_every_email_attachment_is_tracked(self):
        message = email.message.EmailMessage()
        message["From"], message["To"], message["Subject"] = "rh@x.sintetico", "y@x.sintetico", "Anexos"
        message.set_content("Segue.")
        message.add_attachment("lista de presença".encode(), maintype="text", subtype="plain", filename="lista.txt")
        message.add_attachment(text_pdf(["CAT"]), maintype="application", subtype="pdf", filename="cat.pdf")
        path = self.write("mensagem.eml", message.as_bytes())
        ingest_batch(path, self.output)
        labels = {d["label"] for d in self.memory()["documents"]}
        self.assertTrue({"mensagem.eml", "mensagem.eml/lista.txt", "mensagem.eml/cat.pdf"} <= labels)
        read_all(self.output)
        self.assertEqual(self.row(sha(path.read_bytes()))["status"], "examinado")


class BatchReconciliation(Base):
    def build_folder(self) -> Path:
        for index in range(12):
            self.write(f"textos/doc_{index:02d}.txt", f"Documento {index} de {1 + index:02d}/03/2026.")
        inner = io.BytesIO()
        with zipfile.ZipFile(inner, "w") as archive:
            archive.writestr("prova_interna.txt", "Prova dentro do ZIP interno.")
        outer = self.root / "uploads" / "anexos.zip"
        with zipfile.ZipFile(outer, "w") as archive:
            archive.writestr("anexos/interno.zip", inner.getvalue())
            archive.writestr("anexos/foto.png", make_valid_png(4, 4))
            archive.writestr("__MACOSX/anexos/._foto.png", b"lixo")
        self.write(".DS_Store", b"\x00\x00\x00\x01Bud1")
        self.write("copia.txt", (self.root / "uploads" / "textos" / "doc_00.txt").read_bytes())
        self.write("programa.exe", b"MZ\x90\x00")
        (self.root / "uploads" / "atalho.txt").symlink_to(self.root / "uploads" / "copia.txt")
        return self.root / "uploads"

    def test_every_uploaded_file_is_accounted_for(self):
        folder = self.build_folder()
        report = ingest_batch(folder, self.output, task="audit")
        uploaded = {p.relative_to(folder).as_posix(): sha(p.read_bytes())
                    for p in folder.rglob("*") if p.is_file() and not p.is_symlink()}
        self.assertEqual(unaccounted(uploaded, self.memory(), load_ledger(self.output)), [])
        totals = report["received"]
        self.assertEqual(totals["duplicates"], 1)
        self.assertEqual(totals["system_files"], 2)  # .DS_Store and the __MACOSX residue inside the ZIP
        labels = {d["label"] for d in self.memory()["documents"]}
        self.assertIn("anexos.zip/anexos/interno.zip/prova_interna.txt", labels)
        items = {r["item"] for r in self.matrix()["items"]}
        self.assertIn("atalho.txt", items)
        self.assertIn("programa.exe", items)
        self.assertFalse(any("MACOSX" in item or "DS_Store" in item for item in items))
        audit = (self.output / "relatorio_auditoria.md").read_text(encoding="utf-8")
        self.assertEqual(report_omissions(audit, self.memory()), [])
        self.assertFalse((self.output / ".staging").exists())
        manifest = json.loads((self.output / "manifest.json").read_text(encoding="utf-8"))
        self.assertNotIn("corpus_deferred", manifest)

    def test_deferred_batch_and_sequential_ingestion_reach_the_same_corpus(self):
        folder = self.root / "uploads"
        for index in range(5):
            self.write(f"doc_{index}.txt", f"Documento {index}.")
        ingest_batch(folder, self.output)
        batch = sorted(d["sha256"] for d in self.memory()["documents"])
        sequential = self.root / "sequencial"
        for path in sorted(folder.iterdir()):
            run_ingest(path, sequential)
        memory = json.loads((sequential / "case_memory.json").read_text(encoding="utf-8"))
        self.assertEqual(batch, sorted(d["sha256"] for d in memory["documents"]))

    @unittest.skipUnless(shutil.which("soffice") or shutil.which("libreoffice"), "LibreOffice indisponível")
    def test_legacy_word_is_converted_and_linked(self):
        source = self.root / "fonte" / "contrato.txt"
        source.parent.mkdir()
        source.write_text("Contrato de trabalho assinado em 02/01/2020.", encoding="utf-8")
        folder = self.root / "uploads"
        folder.mkdir()
        binary = shutil.which("soffice") or shutil.which("libreoffice")
        subprocess.run([binary, f"-env:UserInstallation=file://{self.root}/perfil", "--headless", "--convert-to", "doc",
                        "--outdir", str(folder), str(source)], capture_output=True, timeout=300, check=False)
        if not (folder / "contrato.doc").is_file():
            self.skipTest("LibreOffice não gerou o .doc de teste")
        ingest_batch(folder, self.output)
        labels = {d["label"] for d in self.memory()["documents"]}
        self.assertIn("contrato.doc (convertido para PDF)", labels)
        relations = json.loads((self.output / "document_relations.json").read_text(encoding="utf-8"))
        self.assertEqual(relations[0]["relation"], "same_document_version")


class ScaleAndProgress(Base):
    def test_versions_keep_only_their_own_files(self):
        for index in range(4):
            run_ingest(self.write(f"doc_{index}.txt", f"Documento {index}."), self.output)
        for version in (self.output / "versions").iterdir():
            with self.subTest(version=version.name):
                self.assertEqual(len(list((version / "original").glob("*"))), 1)
                for name in ("case_memory.json", "processo_completo.zip", "matriz_cobertura_probatoria.json", "recebimento.json"):
                    self.assertFalse((version / name).exists(), name)

    def test_bundle_keeps_user_zip_but_never_nests_itself(self):
        bundle = self.root / "uploads" / "anexos.zip"
        bundle.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(bundle, "w") as archive:
            archive.writestr("nota.txt", "Nota.")
        run_ingest(bundle, self.output)
        run_ingest(self.write("outro.txt", "Outro."), self.output)
        with zipfile.ZipFile(self.output / "processo_completo.zip") as archive:
            names = archive.namelist()
        self.assertTrue(any(n.startswith("original/") and n.endswith("anexos.zip") for n in names))
        self.assertFalse(any(n.endswith("processo_completo.zip") for n in names))

    def test_reading_progress_points_where_to_continue(self):
        for index in range(6):
            run_ingest(self.write(f"doc_{index}.txt", f"Documento {index}. " + "texto " * 120), self.output)
        progress = reading_progress(self.output, max_chars=512)
        self.assertEqual(progress["pages_unread"], 6)
        self.assertEqual(progress["next_offset"], 0)
        packet = reading_packet(self.output, offset=0, max_chars=512)
        progress = reading_progress(self.output, max_chars=512)
        self.assertEqual(progress["next_offset"], packet["next_offset"])
        for _ in range(3):  # a page counts as read only when all of its text was exported
            packet = reading_packet(self.output, offset=packet["next_offset"], max_chars=512)
        self.assertLess(reading_progress(self.output, max_chars=512)["pages_unread"], 6)
        offset = packet["next_offset"]
        while offset is not None:
            offset = reading_packet(self.output, offset=offset, max_chars=512)["next_offset"]
        self.assertTrue(reading_progress(self.output, max_chars=512)["complete"])

    def test_finalize_without_accepted_documents_still_lists_refusals(self):
        with self.assertRaises(ValueError):
            run_ingest(self.write("programa.exe", b"MZ\x90\x00"), self.output, defer_corpus=True)
        result = finalize_corpus(self.output)
        self.assertEqual(result["status"], "no_accepted_document")
        self.assertEqual([r["item"] for r in self.matrix()["items"]], ["programa.exe"])


if __name__ == "__main__":
    unittest.main()
