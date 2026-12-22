"""Regressions for the P1 items of the 06/12/2026 technical review (AP-06, AP-07, AP-09, AP-10)."""
from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import time
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

CORE = Path(__file__).resolve().parents[1]
REPO = CORE.parents[1]
sys.path.insert(0, str(CORE))
sys.path.insert(0, str(CORE / "scripts"))

from scripts.case_memory import atomic_json, page_revision  # noqa: E402
from scripts.evidence_coverage import record_attempt  # noqa: E402
from scripts.ingest_batch import BatchBudget, ingest_batch  # noqa: E402
from scripts.ingest_document import run_ingest  # noqa: E402
from scripts.intake_ledger import load_ledger  # noqa: E402
from scripts.legal_review import finalize  # noqa: E402
from scripts.task_context import resolve_context  # noqa: E402
from tests.test_precision_v4 import v4_fixture  # noqa: E402


class AP06Context(unittest.TestCase):
    def test_petition_context_reduced_by_at_least_60_percent(self):
        context = resolve_context("chatgpt", "petition")
        self.assertLessEqual(context["reference_characters"], 129279 * 0.40)
        paths = [item["path"] for item in context["references"]]
        self.assertTrue(any(p.endswith("procedural_catalog_index.md") for p in paths))
        self.assertFalse(any(p.endswith("procedural_catalog.json") for p in paths))

    def test_full_entry_only_on_explicit_trigger(self):
        context = resolve_context("chatgpt", "petition", triggers=["procedural_catalog_entry"])
        self.assertTrue(any(item["path"].endswith("procedural_catalog.json") for item in context["references"]))

    def test_index_lists_every_catalog_piece(self):
        from scripts.procedural_catalog import CATALOG, INDEX, build_index
        entries = json.loads(CATALOG.read_text(encoding="utf-8"))["entries"]
        index = INDEX.read_text(encoding="utf-8")
        self.assertEqual(index, build_index())
        self.assertTrue(all(f"- {entry['id']}:" in index for entry in entries))

    def test_every_task_respects_the_resolved_budget(self):
        router = json.loads((REPO / "routing" / "task-router.json").read_text(encoding="utf-8"))
        for task in router["tasks"]:
            with self.subTest(task=task):
                self.assertLessEqual(resolve_context("generic", task)["reference_characters"],
                                     router["context_budget"]["resolved_max_chars"])


class AP07CoverageFloorAndFlow(unittest.TestCase):
    def test_per_module_floor_fails_a_weak_sensitive_module(self):
        sys.path.insert(0, str(REPO / "scripts"))
        import coverage_floor
        with tempfile.TemporaryDirectory() as temporary:
            report = {"files": {f"scripts/{name}": {"summary": {"percent_covered": 99.0}}
                                for name in [m.split("/")[-1] for m in coverage_floor.FLOORS]}}
            path = Path(temporary) / "c.json"
            path.write_text(json.dumps(report), encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(coverage_floor.main([str(path)]), 0)
                report["files"]["scripts/path_policy.py"]["summary"]["percent_covered"] = 40.0
                path.write_text(json.dumps(report), encoding="utf-8")
                self.assertEqual(coverage_floor.main([str(path)]), 1)

    def test_batch_refusal_pending_partial_delivery_then_new_document(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            upload = root / "envio"
            upload.mkdir()
            (upload / "fonte.txt").write_text("O pagamento foi realizado.", encoding="utf-8")
            (upload / "programa.exe").write_bytes(b"MZ\x90\x00")
            output = root / "caso"
            report = ingest_batch(upload, output, task="analyze")
            self.assertEqual(report["received"]["refused"], 1)
            self.assertEqual(report["evidence_coverage"]["status"], "omission")
            refused = next(e for e in load_ledger(output)["entries"] if e["status"] == "recusado")
            for step in ("host_capability", "local_tool"):
                record_attempt(output, item_id=refused["sha256"], step=step, tool="sintético", result="unavailable",
                               observed="Formato executável não é lido nem convertido.")
            review, _ = v4_fixture(output)
            memory = json.loads((output / "case_memory.json").read_text(encoding="utf-8"))
            for doc in memory["documents"]:
                for page in doc["pages"]:
                    page_id = f"{doc['sha256']}:{page['pdf_page']}"
                    if page_id not in review["reviewed_pages"]:
                        review["reviewed_pages"].append(page_id)
                        review["page_reviews"].append({"page_id": page_id, "content_revision": page_revision(page),
                                                       "relevance": "context", "fact_ids": [], "reviewed_by": "test",
                                                       "findings": "Contexto."})
            path = root / "review.json"
            atomic_json(path, review)
            result = finalize(output, path)
            self.assertEqual(result["errors"], [])
            self.assertEqual(result["status"], "partial_for_professional_review")
            late = root / "tardio.txt"
            late.write_text("Documento tardio: o pagamento foi estornado.", encoding="utf-8")
            run_ingest(late, output, task="analyze")
            validation = json.loads((output / "legal_review_validation.json").read_text(encoding="utf-8"))
            self.assertEqual(validation["status"], "stale")
            matrix = json.loads((output / "matriz_cobertura_probatoria.json").read_text(encoding="utf-8"))
            self.assertIn("tardio.txt", {row["item"] for row in matrix["items"]})


class AP09CatalogQueue(unittest.TestCase):
    def test_queue_routes_owners_deadlines_and_retries(self):
        import catalog_status
        with tempfile.TemporaryDirectory() as temporary:
            log = Path(temporary) / "log.json"
            with mock.patch.object(catalog_status, "ATTEMPTS", log):
                today = date(2026, 12, 6)
                data = catalog_status.queue(today)
                self.assertEqual(set(data["by_route"]), {"captura_automatica", "navegador", "revisao_juridica"})
                first = data["items"][0]
                self.assertTrue(first["owner"] and first["due"] >= today.isoformat())
                self.assertIn(first["state"], {"expired", "never_verified", "expiring"})
                self.assertEqual(data["items"], sorted(data["items"], key=lambda r: (-r["priority"], r["due"], r["id"])))
                catalog_status.record_attempt(first["id"], "failed", "Portal recusou acesso automatizado", today)
                retried = next(r for r in catalog_status.queue(today)["items"] if r["id"] == first["id"])
                self.assertEqual(retried["next_attempt"], "2026-12-13")
                self.assertIn("Fila de conferência", catalog_status.queue_markdown(data))
                with self.assertRaises(ValueError):
                    catalog_status.record_attempt(first["id"], "talvez", "x", today)


class AP10LimitsAndOperation(unittest.TestCase):
    def test_oversized_line_is_refused_and_next_message_served(self):
        import mcp_server
        with mock.patch.object(mcp_server, "MAX_MESSAGE_BYTES", 2000):
            big = b'{"jsonrpc":"2.0","id":1,"method":"ping","params":{"x":"' + b"a" * 5000 + b'"}}\n'
            out = io.BytesIO()
            mcp_server.serve_stdio(io.BytesIO(big + b'{"jsonrpc":"2.0","id":2,"method":"ping"}\n'), out)
        replies = [json.loads(line) for line in out.getvalue().splitlines() if line.strip()]
        self.assertIn("limite", replies[0]["error"]["message"])
        self.assertEqual(replies[1]["id"], 2)

    def test_time_limit_records_pending_and_resume_completes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            upload = root / "envio"
            upload.mkdir()
            for index in range(4):
                (upload / f"doc_{index}.txt").write_text(f"Documento {index}.", encoding="utf-8")
            budget = BatchBudget(max_seconds=0.0)
            budget.started = time.monotonic() - 1
            first = ingest_batch(upload, root / "caso", budget=budget)
            self.assertEqual({r["status"] for r in first["results"]}, {"pendente"})
            self.assertEqual(first["received"]["refused"], 4)
            second = ingest_batch(upload, root / "caso")
            self.assertEqual(second["received"]["refused"], 0)
            self.assertEqual(second["received"]["accepted"], 4)

    def test_unified_command(self):
        from scripts.auditor import main
        with tempfile.TemporaryDirectory() as temporary, mock.patch.dict(
                "os.environ", {"AUDITOR_PROCESSUAL_VAULT_DIR": str(Path(temporary) / "cofres")}):
            folder = Path(temporary)
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer):
                self.assertEqual(main(["demo", str(folder)]), 0)
            demo = json.loads(buffer.getvalue())
            self.assertEqual(demo["recebimento"]["refused"], 1)
            case = folder / "caso_sintetico"
            for command, key in ((["pendencias", str(case)], "pendentes"), (["progresso", str(case)], "pages_unread"),
                                 (["reconferencia", str(case)], "linha_cobertura"), (["diagnostico"], "recursos")):
                buffer = io.StringIO()
                with contextlib.redirect_stdout(buffer):
                    self.assertEqual(main(command), 0)
                self.assertIn(key, json.loads(buffer.getvalue()))
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer):
                self.assertEqual(main(["exportar", str(case), "--backup"]), 0)
            self.assertTrue((case / "processo_completo.zip").is_file())
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(main(["demo", str(folder)]), 2)  # never overwrites an existing case


if __name__ == "__main__":
    unittest.main()
