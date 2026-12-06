"""Batch paths that depend on external tools, exercised with simulated tools so CI covers them.

LibreOffice (legacy Office), bsdtar/7z (RAR/7z) and a full disk are absent from most CI runners;
the decisions around them (link the converted PDF, drop links that escape the folder, record each
refusal with its reason) must still be tested everywhere.
"""
from __future__ import annotations

import contextlib
import email.message
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE))
sys.path.insert(0, str(CORE / "scripts"))

from scripts import ingest_batch as batch  # noqa: E402
from scripts.document_formats import OLE_MAGIC  # noqa: E402
from scripts.intake_ledger import load_ledger  # noqa: E402
from tests.test_pje_ingestion import text_pdf  # noqa: E402

REAL_RUN = subprocess.run
RAR_MAGIC = b"Rar!\x1a\x07\x00"


def only_tools(**tools: str):
    """shutil.which that finds only the simulated tools."""
    return mock.patch.object(batch.shutil, "which", side_effect=lambda name: tools.get(name))


def simulated_run(handler):
    """subprocess.run that answers for the simulated tool and delegates every other command."""
    def run(args, *a, **kw):
        if args and str(args[0]).startswith("/simulado/"):
            return handler([str(arg) for arg in args])
        return REAL_RUN(args, *a, **kw)
    return mock.patch.object(batch.subprocess, "run", side_effect=run)


def flag_encrypted(data: bytes, name: str) -> bytes:
    """Set the 'encrypted' bit of one entry in the central directory (zipfile clears it on write)."""
    raw, position, target = bytearray(data), 0, name.encode()
    while (position := raw.find(b"PK\x01\x02", position)) != -1:
        length = int.from_bytes(raw[position + 28:position + 30], "little")
        if raw[position + 46:position + 46 + length] == target:
            raw[position + 8] |= 0x1
        position += 4
    return bytes(raw)


class Base(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.uploads = self.root / "uploads"
        self.uploads.mkdir()
        self.output = self.root / "saida"

    def labels(self) -> set[str]:
        memory = json.loads((self.output / "case_memory.json").read_text(encoding="utf-8"))
        return {doc["label"] for doc in memory["documents"]}

    def refusals(self) -> dict[str, str]:
        return {e["label"]: e["reason"] for e in load_ledger(self.output)["entries"] if e["status"] == "recusado"}


class LegacyOfficeConversion(Base):
    def test_simulated_converter_output_is_ingested_and_linked(self):
        (self.uploads / "contrato.doc").write_bytes(OLE_MAGIC + b"\x00" * 504)
        seen: list[list[str]] = []

        def soffice(args: list[str]):
            seen.append(args)
            outdir = Path(args[args.index("--outdir") + 1])
            (outdir / (Path(args[-1]).stem + ".pdf")).write_bytes(text_pdf(["Contrato de trabalho de 02/01/2020."]))
            return subprocess.CompletedProcess(args, 0)

        with only_tools(soffice="/simulado/soffice"), simulated_run(soffice):
            report = batch.ingest_batch(self.uploads, self.output)
        self.assertIn("contrato.doc (convertido para PDF)", self.labels())
        self.assertTrue(any(r.get("converted_from") == "contrato.doc" for r in report["results"]))
        relations = json.loads((self.output / "document_relations.json").read_text(encoding="utf-8"))
        self.assertEqual(relations[0]["relation"], "same_document_version")
        # Headless, private profile: the user's LibreOffice settings and macros are not used.
        self.assertIn("--headless", seen[0])
        self.assertTrue(any(arg.startswith("-env:UserInstallation=file://") for arg in seen[0]))

    def test_converter_absent_failing_or_empty_keeps_the_file_pending(self):
        source = self.uploads / "planilha.xls"
        source.write_bytes(OLE_MAGIC + b"\x00" * 504)
        work = self.root / "trabalho"
        with only_tools():
            self.assertIsNone(batch.convert_with_libreoffice(source, work))

        def timeout(args):
            raise subprocess.TimeoutExpired(args, 1)
        with only_tools(soffice="/simulado/soffice"), simulated_run(timeout):
            self.assertIsNone(batch.convert_with_libreoffice(source, work))

        def empty(args):
            (Path(args[args.index("--outdir") + 1]) / "planilha.pdf").write_bytes(b"")
            return subprocess.CompletedProcess(args, 0)
        with only_tools(soffice="/simulado/soffice"), simulated_run(empty):
            self.assertIsNone(batch.convert_with_libreoffice(source, work))
            batch.ingest_batch(self.uploads, self.output)
        self.assertIn("planilha.xls", self.labels())
        self.assertNotIn("planilha.xls (convertido para PDF)", self.labels())

    def test_no_convert_option_never_calls_the_converter(self):
        (self.uploads / "apresentacao.ppt").write_bytes(OLE_MAGIC + b"\x00" * 504)
        with only_tools(soffice="/simulado/soffice"), simulated_run(lambda args: self.fail("conversor chamado")):
            batch.ingest_batch(self.uploads, self.output, convert=False)
        self.assertEqual(self.labels(), {"apresentacao.ppt"})


class OtherArchives(Base):
    def unpack(self, args: list[str]):
        # bsdtar: -xf ARQUIVO -C DESTINO; 7z: x -y -oDESTINO ARQUIVO
        dest = Path(args[args.index("-C") + 1]) if "-C" in args else Path(next(a[2:] for a in args if a.startswith("-o")))
        (dest / "pecas").mkdir(parents=True, exist_ok=True)
        (dest / "pecas" / "peticao.txt").write_text("Petição inicial: horas extras não pagas.", encoding="utf-8")
        (dest / "laudo.txt").write_text("Laudo pericial: insalubridade em grau médio.", encoding="utf-8")
        outside = self.root / "fora_do_pacote.txt"
        outside.write_text("Arquivo fora do pacote.", encoding="utf-8")
        with contextlib.suppress(OSError, NotImplementedError):
            os.symlink(outside, dest / "atalho.txt")
        return subprocess.CompletedProcess(args, 0)

    def test_rar_members_become_documents_and_links_are_dropped(self):
        (self.uploads / "processo.rar").write_bytes(RAR_MAGIC + b"\x00" * 64)
        with only_tools(bsdtar="/simulado/bsdtar"), simulated_run(self.unpack):
            batch.ingest_batch(self.uploads, self.output)
        labels = self.labels()
        self.assertIn("processo.rar/pecas/peticao.txt", labels)
        self.assertIn("processo.rar/laudo.txt", labels)
        self.assertFalse(any("atalho" in label for label in labels))

    def test_7z_fallback_and_failures(self):
        source = self.uploads / "provas.7z"
        source.write_bytes(b"7z\xbc\xaf\x27\x1c" + b"\x00" * 64)
        with only_tools(**{"7z": "/simulado/7z"}), simulated_run(self.unpack):
            extracted = batch.extract_other_archive(source, self.root / "x1", "provas.7z")
        self.assertEqual(sorted(label for _, label in extracted), ["provas.7z/laudo.txt", "provas.7z/pecas/peticao.txt"])
        with only_tools():
            self.assertIsNone(batch.extract_other_archive(source, self.root / "x2", "provas.7z"))
        with only_tools(bsdtar="/simulado/bsdtar"), simulated_run(lambda args: subprocess.CompletedProcess(args, 1)):
            self.assertIsNone(batch.extract_other_archive(source, self.root / "x3", "provas.7z"))

        def broken(args):
            raise OSError("ferramenta corrompida")
        with only_tools(bsdtar="/simulado/bsdtar"), simulated_run(broken):
            self.assertIsNone(batch.extract_other_archive(source, self.root / "x4", "provas.7z"))


class ZipEntryRefusals(Base):
    def test_unsafe_link_and_password_entries_are_recorded_not_dropped(self):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("ok.txt", "Documento válido dentro do pacote.")
            archive.writestr("../fora.txt", "Tentativa de escapar da pasta.")
            link = zipfile.ZipInfo("atalho")
            link.external_attr = 0o120777 << 16
            archive.writestr(link, "/etc/passwd")
            archive.writestr("secreto.txt", "Conteúdo cifrado.")
        (self.uploads / "pacote.zip").write_bytes(flag_encrypted(buffer.getvalue(), "secreto.txt"))
        batch.ingest_batch(self.uploads, self.output)
        refusals = self.refusals()
        self.assertIn("Caminho inseguro", refusals["pacote.zip/../fora.txt"])
        self.assertIn("Link simbólico", refusals["pacote.zip/atalho"])
        self.assertIn("protegida por senha", refusals["pacote.zip/secreto.txt"])
        self.assertIn("pacote.zip/ok.txt", self.labels())
        self.assertFalse((self.root / "fora.txt").exists())

    def test_dot_slash_name_collides_and_both_entries_are_kept(self):
        with zipfile.ZipFile(self.uploads / "pacote.zip", "w") as archive:
            archive.writestr("ok.txt", "Primeira versão do recibo.")
            archive.writestr("./ok.txt", "Segunda versão do recibo.")
        batch.ingest_batch(self.uploads, self.output)
        labels = self.labels()
        self.assertEqual({label for label in labels if label.startswith("pacote.zip/")},
                         {"pacote.zip/ok.txt (entrada 1 do pacote; nome repetido)",
                          "pacote.zip/./ok.txt (entrada 2 do pacote; nome repetido)"})
        self.assertFalse(self.refusals())

    def test_corrupt_member_is_recorded_as_package_not_expanded(self):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_STORED) as archive:
            archive.writestr("ata.txt", "Ata de audiência de instrução.")
        data = bytearray(buffer.getvalue())
        data[data.find(b"Ata de")] ^= 0xFF  # CRC no longer matches
        (self.uploads / "danificado.zip").write_bytes(bytes(data))
        batch.ingest_batch(self.uploads, self.output)
        self.assertIn("Pacote não expandido", self.refusals()["danificado.zip (expansão)"])

    def test_same_package_twice_is_expanded_once(self):
        with zipfile.ZipFile(self.uploads / "a.zip", "w") as archive:
            archive.writestr("x.txt", "Comprovante de pagamento.")
        (self.uploads / "copia.zip").write_bytes((self.uploads / "a.zip").read_bytes())
        report = batch.ingest_batch(self.uploads, self.output)
        inner = [r["label"] for r in report["results"] if r["label"].endswith("/x.txt")]
        self.assertEqual(inner, ["a.zip/x.txt"])


class BudgetAndInput(Base):
    def test_each_budget_limit_has_its_own_reason(self):
        dest = self.root
        self.assertIsNone(batch.BatchBudget().refusal(10, dest))
        self.assertIn("membros", batch.BatchBudget(max_members=1, used_members=1).refusal(1, dest))
        self.assertIn("por arquivo", batch.BatchBudget(max_entry_bytes=5).refusal(6, dest))
        self.assertIn("total de bytes", batch.BatchBudget(max_bytes=10, used_bytes=8).refusal(5, dest))
        self.assertIn("espaço livre", batch.BatchBudget(min_free_bytes=1 << 62).refusal(1, dest / "ainda_nao_existe"))

    def test_attachment_over_budget_is_recorded(self):
        message = email.message.EmailMessage()
        message["Subject"] = "Documentos"
        message.set_content("Seguem os anexos.")
        message.add_attachment(b"Primeiro anexo.", maintype="text", subtype="plain", filename="a.txt")
        message.add_attachment(b"Segundo anexo.", maintype="text", subtype="plain", filename="b.txt")
        (self.uploads / "mensagem.eml").write_bytes(message.as_bytes())
        batch.ingest_batch(self.uploads, self.output, budget=batch.BatchBudget(max_members=1))
        self.assertIn("Anexo não extraído", self.refusals()["mensagem.eml/b.txt"])
        self.assertIn("mensagem.eml/a.txt", self.labels())

    def test_input_is_validated_before_reading(self):
        with self.assertRaises(FileNotFoundError):
            batch.ingest_batch(self.root / "inexistente", self.output)
        with self.assertRaises(ValueError):
            batch.ingest_batch(self.uploads, self.uploads / "saida")
        secret = self.root / ".ssh"
        secret.mkdir()
        with self.assertRaises(ValueError):
            batch.ingest_batch(secret, self.output)

    def test_unreadable_ledger_means_nothing_to_resume(self):
        self.output.mkdir()
        (self.output / "recebimento.json").write_text("{corrompido", encoding="utf-8")
        self.assertEqual(batch._already_ingested(self.output), set())


class CommandLine(Base):
    def run_cli(self, *args: str) -> tuple[int, dict]:
        out = io.StringIO()
        with mock.patch.object(sys, "argv", ["ingest_batch.py", *args]), contextlib.redirect_stdout(out):
            code = batch.main()
        return code, json.loads(out.getvalue())

    def test_exit_codes_and_report(self):
        (self.uploads / "fonte.txt").write_text("Recibo de pagamento de salário.", encoding="utf-8")
        code, report = self.run_cli(str(self.uploads), "--output", str(self.output), "--max-seconds", "600", "--max-gb", "1")
        self.assertEqual(code, 0)
        self.assertNotIn("results", report)
        self.assertEqual(report["received"]["accepted"], 1)
        (self.uploads / "programa.exe").write_bytes(b"MZ\x90\x00")
        code, report = self.run_cli(str(self.uploads), "--output", str(self.output), "--no-convert")
        self.assertEqual(code, 3)  # a refused file is an omission until it is handled
        code, report = self.run_cli(str(self.root / "inexistente"), "--output", str(self.output))
        self.assertEqual(code, 2)
        self.assertIn("error", report)


if __name__ == "__main__":
    unittest.main()
