"""Regressions for the P0 findings of the 06/12/2026 technical review (AP-01 to AP-05).

Each class reproduces the scenario that failed on commit e488351 and checks the
acceptance criterion of the plan. All data is synthetic; no real credential is read.
"""
from __future__ import annotations

import email.message
import io
import json
import os
import stat
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

CORE = Path(__file__).resolve().parents[1]
REPO = CORE.parents[1]
sys.path.insert(0, str(CORE))
sys.path.insert(0, str(CORE / "scripts"))

from scripts.ingest_batch import BatchBudget, ingest_batch  # noqa: E402
from scripts.intake_ledger import load_ledger, refused_items  # noqa: E402
from scripts.privacy_redactor import (  # noqa: E402
    pseudonymize_text, rehydrate_file, residual_check, sanitized_export, redact_file)
from scripts.request_cycle import SWEEP_MANDATORY, _qualify_cards, _sweep_gaps, _sweep_line, sweep_accounting  # noqa: E402


def sweep_rows(found: int, truncated: bool = False) -> dict:
    pages = [f"{'a' * 64}:{n}" for n in range(1, found + 1)]
    query = {"kind": "opposite", "query": "não pagou", "hits": [{"page_id": p} for p in pages[:20]],
             "total_hits": found, "truncated": truncated}
    return {"pages_outside_perimeter": pages, "queries": [query] if found else []}


def assessments(rows: dict, count: int, assessment: str = "context") -> list[dict]:
    return [{"page_id": p, "assessment": assessment} for p in rows["pages_outside_perimeter"][:count]]


class AP01CounterEvidence(unittest.TestCase):
    def test_counts_come_from_valid_records(self):
        for found, assessed in ((0, 0), (1, 1), (40, 40), (41, 40), (45, 40), (45, 45)):
            with self.subTest(found=found, assessed=assessed):
                rows = sweep_rows(found)
                counts = sweep_accounting(rows, assessments(rows, assessed))
                self.assertEqual((counts["found"], counts["assessed"], counts["pending"]), (found, assessed, found - assessed))
                self.assertEqual(counts["mandatory_pending"], [])

    def test_45_found_40_assessed_reports_5_pending_and_keeps_the_gap(self):
        rows = sweep_rows(45)
        counts = sweep_accounting(rows, assessments(rows, 40))
        line = _sweep_line(rows, counts)
        self.assertIn("45 páginas fora do perímetro: 40 avaliadas, 0 dispensadas com motivo, 5 pendentes", line)
        gaps = _sweep_gaps(counts)
        self.assertTrue(gaps and "5 de 45" in gaps[0])
        cards = _qualify_cards([{"request_id": "R1", "status": "supported"}], counts)
        self.assertEqual(cards[0]["status"], "conditioned")

    def test_mandatory_window_still_blocks(self):
        rows = sweep_rows(41)
        counts = sweep_accounting(rows, assessments(rows, 39))
        self.assertEqual(len(counts["mandatory_pending"]), 1)
        self.assertEqual(SWEEP_MANDATORY, 40)

    def test_repeated_invalid_waived_and_contrary_records(self):
        rows = sweep_rows(3)
        p1, p2, p3 = rows["pages_outside_perimeter"]
        review = [{"page_id": p1, "assessment": "context"}, {"page_id": p1, "assessment": "supports"},
                  {"page_id": "f" * 64 + ":9", "assessment": "context"}, {"page_id": p2, "assessment": "waived"},
                  {"page_id": p3, "assessment": "contrary"}]
        counts = sweep_accounting(rows, review)
        self.assertEqual(counts["assessed"], 2)            # p1 once, p3
        self.assertEqual(counts["pending_ids"], [p2])      # waived without reason does not count
        self.assertIn("f" * 64 + ":9", counts["invalid_records"])
        self.assertEqual(counts["contrary_untreated"], [p3])
        review[3]["reason"] = "Página de capa sem conteúdo"
        self.assertEqual(sweep_accounting(rows, review)["waived"], 1)

    def test_truncated_listing_is_recorded(self):
        rows = sweep_rows(30, truncated=True)
        counts = sweep_accounting(rows, assessments(rows, 30))
        self.assertTrue(any("30 ocorrências, 20 listadas" in gap for gap in _sweep_gaps(counts)))
        self.assertEqual(_qualify_cards([{"status": "supported"}], counts)[0]["status"], "conditioned")


class AP02PackageIdentity(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.up = self.root / "envio"
        self.up.mkdir()
        self.out = self.root / "saida"

    def texts(self) -> list[str]:
        memory = json.loads((self.out / "case_memory.json").read_text(encoding="utf-8"))
        return [p["text"] for d in memory["documents"] for p in d["pages"]]

    def test_repeated_and_case_colliding_names_keep_every_content(self):
        inner = io.BytesIO()
        with zipfile.ZipFile(inner, "w") as archive:
            archive.writestr("interno.txt", "Conteúdo do ZIP interno.")
        with zipfile.ZipFile(self.up / "pacote.zip", "w") as archive:
            archive.writestr("declaracao.txt", "Versão A da declaração.")
            archive.writestr("declaracao.txt", "Versão B da declaração.")
            archive.writestr("Laudo.txt", "Laudo maiúsculo.")
            archive.writestr("laudo.txt", "Laudo minúsculo.")
            archive.writestr("vazio.txt", "")
            archive.writestr("sub/interno.zip", inner.getvalue())
        report = ingest_batch(self.up, self.out)
        texts = "\n".join(self.texts())
        for expected in ("Versão A", "Versão B", "Laudo maiúsculo", "Laudo minúsculo", "Conteúdo do ZIP interno"):
            self.assertIn(expected, texts)
        labels = [r["label"] for r in report["results"]]
        self.assertTrue(any("entrada 1 do pacote; nome repetido" in label for label in labels))
        self.assertTrue(any("entrada 2 do pacote; nome repetido" in label for label in labels))
        self.assertFalse([r for r in report["results"] if r["status"] == "duplicado"])

    def test_resume_does_not_reingest(self):
        with zipfile.ZipFile(self.up / "pacote.zip", "w") as archive:
            archive.writestr("a.txt", "Documento A.")
        (self.up / "b.txt").write_text("Documento B.", encoding="utf-8")
        ingest_batch(self.up, self.out)
        versions = len(list((self.out / "versions").iterdir()))
        second = ingest_batch(self.up, self.out)
        self.assertEqual({r["status"] for r in second["results"]}, {"retomado"})
        self.assertEqual(len(list((self.out / "versions").iterdir())), versions)

    def test_shared_budget_refuses_then_retry_supersedes(self):
        with zipfile.ZipFile(self.up / "pacote.zip", "w") as archive:
            for index in range(3):
                archive.writestr(f"doc_{index}.txt", f"Documento {index}.")
        ingest_batch(self.up, self.out, budget=BatchBudget(max_members=1))
        ledger = load_ledger(self.out)
        refused = [e for e in ledger["entries"] if e["status"] == "recusado"]
        self.assertEqual(len(refused), 2)
        self.assertTrue(all("membros" in e["reason"] for e in refused))
        ingest_batch(self.up, self.out)
        memory = json.loads((self.out / "case_memory.json").read_text(encoding="utf-8"))
        self.assertEqual(refused_items(load_ledger(self.out), {d["sha256"] for d in memory["documents"]}), [])

    def test_email_depth_and_repeated_attachment_names(self):
        message = email.message.EmailMessage()
        message["From"], message["To"], message["Subject"] = "a@x.sintetico", "b@x.sintetico", "Anexos"
        message.set_content("Segue.")
        message.add_attachment("Primeira lista.".encode(), maintype="text", subtype="plain", filename="lista.txt")
        message.add_attachment("Segunda lista.".encode(), maintype="text", subtype="plain", filename="lista.txt")
        (self.up / "mensagem.eml").write_bytes(message.as_bytes())
        ingest_batch(self.up, self.out)
        texts = "\n".join(self.texts())
        self.assertIn("Primeira lista", texts)
        self.assertIn("Segunda lista", texts)
        shallow = self.root / "rasa"
        ingest_batch(self.up, shallow, budget=BatchBudget(max_depth=0))
        refused = [e for e in load_ledger(shallow)["entries"] if e["status"] == "recusado"]
        self.assertTrue(any("Profundidade máxima" in e["reason"] for e in refused))


class AP03AuthorizedRoots(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.case = self.root / "caso"
        (self.case / ".ssh").mkdir(parents=True)
        (self.case / ".ssh" / "id_ficticio").write_text("CHAVE FICTICIA", encoding="utf-8")
        (self.case / "peticao.txt").write_text("Petição sintética.", encoding="utf-8")
        (self.root / "outro_caso").mkdir()
        (self.root / "outro_caso" / "doc.txt").write_text("Outro caso.", encoding="utf-8")
        roots = os.pathsep.join([str(self.case), str(self.root / "saida")])
        patcher = mock.patch.dict(os.environ, {"AUDITOR_PROCESSUAL_ROOTS": roots})
        patcher.start()
        self.addCleanup(patcher.stop)
        import mcp_server
        self.mcp = mcp_server

    def refused(self, path: Path, **kwargs) -> bool:
        try:
            self.mcp._safe_path(str(path), must_exist=True, **kwargs)
            return False
        except ValueError:
            return True

    def test_boundary_scenarios_are_refused_before_reading(self):
        self.assertTrue(self.refused(self.case / ".ssh" / "id_ficticio"))
        self.assertTrue(self.refused(self.case / ".ssh", walk=True))
        self.assertTrue(self.refused(Path.home(), walk=True))
        self.assertTrue(self.refused(self.root / "outro_caso" / "doc.txt"))
        self.assertFalse(self.refused(self.case / "peticao.txt"))

    @unittest.skipIf(os.name == "nt", "links simbólicos exigem privilégio no Windows")
    def test_symlink_outside_the_root_is_refused(self):
        link = self.case / "atalho.txt"
        link.symlink_to(self.root / "outro_caso" / "doc.txt")
        self.assertTrue(self.refused(link))

    def test_batch_never_reads_sensitive_descendants(self):
        report = self.mcp._tool_ingest_batch({"input_path": str(self.case), "output_dir": str(self.root / "saida")})
        statuses = {r["label"]: r["status"] for r in report["results"]}
        self.assertEqual(statuses[".ssh"], "recusado")
        self.assertEqual(statuses["peticao.txt"], "aceito")
        for path in (self.root / "saida").rglob("*"):
            if path.is_file() and path.suffix in {".json", ".md", ".jsonl", ".txt"}:
                self.assertNotIn("CHAVE FICTICIA", path.read_text(encoding="utf-8", errors="replace"), path)


class AP04PrivacyVault(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        patcher = mock.patch.dict(os.environ, {"AUDITOR_PROCESSUAL_VAULT_DIR": str(self.root / "cofres"),
                                               "AUDITOR_PROCESSUAL_ROOTS": str(self.root)})
        patcher.start()
        self.addCleanup(patcher.stop)
        import mcp_server
        self.server = mcp_server.MCPServer()

    def call(self, arguments: dict) -> tuple[bool, dict]:
        response = self.server.handle_request({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                                               "params": {"name": "pseudonymize_lgpd", "arguments": arguments}})
        return response["result"]["isError"], json.loads(response["result"]["content"][0]["text"])

    def test_mcp_output_never_carries_the_vault_or_originals(self):
        source = self.root / "sigilo.txt"
        source.write_text("Parte: JOÃO FICTÍCIO, CPF:52998224725, CNPJ 11222333000181, e-mail joao@ficticio.br.", encoding="utf-8")
        error, result = self.call({"source_path": str(source), "custom_names": ["JOÃO FICTÍCIO"],
                                   "output_path": str(self.root / "mascarado.txt"), "return_text": True})
        self.assertFalse(error, result)
        dumped = json.dumps(result, ensure_ascii=False)
        for original in ("52998224725", "11222333000181", "joao@ficticio.br", "JOÃO FICTÍCIO", "tokens_to_values"):
            self.assertNotIn(original, dumped)
        self.assertRegex(result["vault_ref"], r"^vault-[0-9a-f]{16}$")
        vault_file = self.root / "cofres" / (result["vault_ref"] + ".json")
        self.assertTrue(vault_file.is_file())
        if os.name != "nt":
            self.assertEqual(stat.S_IMODE(vault_file.stat().st_mode), 0o600)
        error, refused = self.call({"text": "x", "vault": {"tokens_to_values": {}}})
        self.assertTrue(error)
        error, restored = self.call({"rehydrate": True, "vault_ref": result["vault_ref"],
                                     "input_path": str(self.root / "mascarado.txt"), "output_path": str(self.root / "restaurado.txt")})
        self.assertFalse(error, restored)
        self.assertNotIn("restored_text", restored)
        self.assertEqual((self.root / "restaurado.txt").read_text(encoding="utf-8"), source.read_text(encoding="utf-8"))

    def test_document_formats_and_residual_check(self):
        masked, _ = pseudonymize_text("CPF:52998224725; CNPJ 11222333000181; documento 52998224725; "
                                      "CPF 123.456.789-00; Processo 0001234-56.2024.5.02.0001; número 12345678901")
        self.assertNotIn("52998224725", masked)
        self.assertNotIn("11222333000181", masked)
        self.assertNotIn("123.456.789-00", masked)
        self.assertIn("0001234-56.2024.5.02.0001", masked)
        self.assertEqual([f["kind"] for f in residual_check(masked)], ["número com 11 ou 14 dígitos"])

    def test_sanitized_export_is_allowlisted_and_refuses_residue_or_vault(self):
        clean = self.root / "limpo.txt"
        redact_file(self.write("orig.txt", "CPF 529.982.247-25 de MARIA."), clean, names=["MARIA"])
        ok = sanitized_export([clean], self.root / "export.zip")
        self.assertTrue(ok["sanitized"])
        with zipfile.ZipFile(self.root / "export.zip") as archive:
            self.assertEqual(sorted(archive.namelist()), ["exportacao_sanitizada.json", "limpo.txt"])
        dirty = self.write("sujo.txt", "telefone (11) 98765-4321 e número 12345678901")
        self.assertFalse(sanitized_export([clean, dirty], self.root / "x.zip")["sanitized"])
        vault_like = self.write("caso.vault.json", '{"tokens_to_values": {}}')
        self.assertFalse(sanitized_export([vault_like], self.root / "y.zip")["sanitized"])

    def test_backup_bundle_never_contains_a_vault(self):
        from scripts.ingest_document import run_ingest
        case = self.root / "caso"
        run_ingest(self.write("fonte.txt", "Texto do caso."), case)
        (case / "privacy_vault.json").write_text('{"tokens_to_values": {"[CPF_001]": "529.982.247-25"}}', encoding="utf-8")
        run_ingest(self.write("outro.txt", "Outro texto."), case)
        with zipfile.ZipFile(case / "processo_completo.zip") as archive:
            names = archive.namelist()
        self.assertNotIn("privacy_vault.json", names)
        self.assertIn("LEIA-ME_BACKUP.txt", names)

    def test_local_rehydration_needs_the_vault(self):
        with self.assertRaises((FileNotFoundError, ValueError)):
            rehydrate_file(self.write("m.txt", "[CPF_001]"), self.root / "r.txt", vault_ref="vault-0000000000000000")

    def write(self, name: str, text: str) -> Path:
        path = self.root / name
        path.write_text(text, encoding="utf-8")
        return path


class AP05Packages(unittest.TestCase):
    def test_every_package_resolves_its_references_and_manifest(self):
        sys.path.insert(0, str(REPO / "scripts"))
        import build_platform_packages
        import verify_packages
        with tempfile.TemporaryDirectory() as temporary:
            built = Path(temporary) / "pacotes"
            build_platform_packages.build_packages(built)
            for package in sorted(built.glob("*.zip")):
                with self.subTest(package=package.name):
                    root = Path(temporary) / package.stem
                    with zipfile.ZipFile(package) as archive:
                        archive.extractall(root)
                    self.assertEqual(verify_packages.unresolved_references(root), [])
                    if (root / ".mcp.json").is_file():
                        environment = {k: v for k, v in os.environ.items() if k not in {"PYTHONPATH", "PYTHONHOME"}}
                        verify_packages.run_mcp_manifest_literally(root, environment)


if __name__ == "__main__":
    unittest.main()
