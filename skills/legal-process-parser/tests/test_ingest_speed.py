"""Faster ingestion must deliver exactly what the sequential one delivered, and never lose work already done."""
from __future__ import annotations

import json
import os
import random
import re
import shutil
import sys
import tempfile
import threading
import types
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE))

from scripts import case_memory, case_packet, cnj_classifier, ingest_document, resumable_pdf  # noqa: E402

try:
    import pypdf  # noqa: F401
    from PIL import Image
except ImportError:
    Image = None

WORKERS = resumable_pdf.WORKERS_ENV


def scanned_pdf(path: Path, shades: list[int]) -> None:
    """One full-page image per page and no text layer."""
    pages = [Image.new("L", (300, 400), shade) for shade in shades]
    pages[0].save(path, format="PDF", save_all=True, append_images=pages[1:])


class FakeTools:
    """Stands for Poppler and Tesseract: deterministic by content, counts calls and observes concurrency."""

    def __init__(self, fail_pages=(), pages=0):
        self.fail_pages, self.pages = set(fail_pages), pages
        self.ocr_calls = self.render_calls = self.running = self.peak = 0
        self.lock = threading.Lock()
        self.meeting = None
        self.fail_ocr = False

    def _enter(self):
        with self.lock:
            self.running += 1
            self.peak = max(self.peak, self.running)
        if self.meeting:
            self.meeting.wait(timeout=20)

    def convert(self, _path, *, first_page, **_kwargs):
        with self.lock:
            self.render_calls += 1
        self._enter()
        try:
            if first_page in self.fail_pages:
                raise RuntimeError("página danificada")
            return [Image.new("L", (40, 40), first_page)]
        finally:
            with self.lock:
                self.running -= 1

    def recognise(self, image, lang):
        with self.lock:
            self.ocr_calls += 1
        if self.fail_ocr:
            raise RuntimeError("tesseract ausente")
        return f"texto reconhecido {image.convert('L').getpixel((5, 5))} {lang}"

    def installed(self):
        converter = types.ModuleType("pdf2image")
        converter.convert_from_path = self.convert
        converter.pdfinfo_from_path = lambda _path: {"Pages": self.pages}
        reader = types.ModuleType("pytesseract")
        reader.image_to_string = self.recognise
        return mock.patch.dict(sys.modules, {"pdf2image": converter, "pytesseract": reader})


class ClassifierEquivalence(unittest.TestCase):
    def reference(self, term: str, text: str) -> list[tuple[int, int]]:
        return [m.span() for m in cnj_classifier._term_pattern(term).finditer(text)]

    def test_every_catalogued_term_matches_as_the_full_scan_did(self):
        profiles = cnj_classifier.load_legal_domain_profiles()
        terms = [str(t) for d in profiles["domains"] for p in d.get("patterns", []) for t in p.get("terms", [])]
        self.assertGreater(len(terms), 500)
        rng = random.Random(7)
        glue = [" ", "  ", "\n", ", ", "-", ".", "x", "9", " § ", "ß", "/"]
        for _ in range(6):
            text = cnj_classifier._fold_legal_text("".join(rng.choice(terms) + rng.choice(glue) for _ in range(900)))
            index = cnj_classifier._word_index(text)
            for term in terms:
                found = [m.span() for m in cnj_classifier._term_matches(term, text, index)]
                self.assertEqual(found, self.reference(term, text), term)

    def test_overlaps_symbols_and_word_limits(self):
        text = "a b a b a adicional adi § 4 art. 5 art 5 art.  5"
        index = cnj_classifier._word_index(text)
        for term in ("a b a", "adi", "§ 4", "art. 5", "ausente", "5"):
            self.assertEqual([m.span() for m in cnj_classifier._term_matches(term, text, index)], self.reference(term, text), term)

    def test_classification_counts_and_first_page_of_each_term(self):
        pages = [SimpleNamespace(text=t, visuals=[], pdf_page=n, document_id=str(n)) for n, t in enumerate(
            ["Despacho.", "Reclamante pede horas extras e horas extras.", "Horas extras e verbas rescisórias; reclamada."], 1)]
        result = cnj_classifier.classify_legal_domain(pages)
        self.assertEqual(result["primary_key"], "trabalhista")
        row = next(e for e in result["candidates"][0]["evidence"] if re.fullmatch(r"horas? extras?", e["term"]))
        self.assertEqual((row["occurrences"], row["source"]["pdf_page"]), (3, 2))


class Workers(unittest.TestCase):
    def test_configuration(self):
        for value, expected in (("1", 1), ("3", 3)):
            with mock.patch.dict(os.environ, {WORKERS: value}):
                self.assertEqual(resumable_pdf.worker_count(), expected)
        for value in ("", "0", "-2", "muitos"):
            with mock.patch.dict(os.environ, {WORKERS: value}), mock.patch.object(resumable_pdf.os, "cpu_count", return_value=64):
                self.assertEqual(resumable_pdf.worker_count(), resumable_pdf.MAX_DEFAULT_WORKERS)

    def test_order_environment_and_interruption(self):
        with mock.patch.dict(os.environ, {WORKERS: "4"}):
            os.environ.pop("OMP_THREAD_LIMIT", None)
            limits = resumable_pdf.parallel_map(lambda n: (n, os.environ.get("OMP_THREAD_LIMIT")), range(50))
            self.assertEqual(limits, [(n, "1") for n in range(50)])
            self.assertNotIn("OMP_THREAD_LIMIT", os.environ)
            started = []

            def interrupted(n):
                started.append(n)
                if n == 0:
                    raise KeyboardInterrupt
                threading.Event().wait(0.01)
            with self.assertRaises(KeyboardInterrupt):
                resumable_pdf.parallel_map(interrupted, range(500))
            self.assertLess(len(started), 500)
            self.assertNotIn("OMP_THREAD_LIMIT", os.environ)
            os.environ["OMP_THREAD_LIMIT"] = "2"  # a choice of the user is respected
            self.assertEqual(set(resumable_pdf.parallel_map(lambda _: os.environ["OMP_THREAD_LIMIT"], range(4))), {"2"})


@unittest.skipIf(Image is None, "pypdf e Pillow são opcionais")
class ParallelPages(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.pdf = self.root / "autos.pdf"
        scanned_pdf(self.pdf, [10, 60, 110, 160, 210, 250])

    def run_both(self, workers: str, tools: FakeTools):
        cache = self.root / f"cache-{workers}"
        with mock.patch.dict(os.environ, {WORKERS: workers}), tools.installed():
            extracted = resumable_pdf.extract(self.pdf, cache, True, "por", 200)
            records, warnings = resumable_pdf.render(self.pdf, self.root / f"paginas-{workers}", cache / "render", 100)
        return extracted, {n: (r["sha256"], r["relative_path"]) for n, r in records.items()}, list(records), warnings

    def test_same_result_with_one_or_many_workers_even_with_damaged_pages(self):
        serial = self.run_both("1", FakeTools(fail_pages={2, 5}, pages=6))
        parallel = self.run_both("4", FakeTools(fail_pages={2, 5}, pages=6))
        self.assertEqual(serial, parallel)
        (texts, warnings, ocr_pages), _, order, render_warnings = parallel
        self.assertEqual((ocr_pages, order), ([1, 3, 4, 6], [1, 3, 4, 6]))
        self.assertEqual([w[:9] for w in warnings], ["PDF p. 2:", "PDF p. 5:"])
        self.assertEqual([w[:9] for w in render_warnings], ["PDF p. 2:", "PDF p. 5:"])
        self.assertEqual(texts[2], "texto reconhecido 3 por")

    def test_pages_really_run_at_the_same_time(self):
        tools = FakeTools(pages=6)
        tools.meeting = threading.Barrier(3)  # only opens with three pages in progress
        with mock.patch.dict(os.environ, {WORKERS: "3"}), tools.installed():
            records, warnings = resumable_pdf.render(self.pdf, self.root / "p", self.root / "c", 100)
        self.assertEqual((len(records), warnings, tools.peak), (6, [], 3))

    def test_installing_a_language_repeats_the_ocr(self):
        tools = FakeTools(pages=6)
        with tools.installed():
            for state in (["5", ["por", False, None]], ["5", ["por", False, None]], ["5", ["por", True, 99]]):
                with mock.patch.object(resumable_pdf, "_tesseract_state", return_value=state):
                    resumable_pdf.extract(self.pdf, self.root / "c", True, "por", 200)
        self.assertEqual(tools.ocr_calls, 12)


@unittest.skipIf(Image is None, "pypdf e Pillow são opcionais")
class NoRepeatedWork(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.pdf = self.root / "autos.pdf"
        scanned_pdf(self.pdf, [10, 60, 60])  # pages 2 and 3 carry the same image

    def ingest(self, case: Path, tools: FakeTools, **options):
        with tools.installed():
            return ingest_document.run_ingest(self.pdf, case, use_ocr=True, vision_mode="never", **options)["manifest"]

    def texts(self, manifest):
        return [v["ocr_text"] for v in manifest["visual_inventory"]]

    def test_changing_the_task_reuses_page_and_image_ocr(self):
        case, tools = self.root / "caso", FakeTools(pages=3)
        first = self.ingest(case, tools, task="analyze")
        self.assertEqual(tools.ocr_calls, 3 + 2)  # three pages and two distinct images
        self.assertEqual(len(self.texts(first)), 3)
        self.assertTrue(all(t.startswith("texto reconhecido") for t in self.texts(first)))
        second = self.ingest(case, tools, task="petition")
        self.assertEqual(tools.ocr_calls, 5)
        self.assertEqual(self.texts(first), self.texts(second))

    def test_image_ocr_failure_is_not_cached(self):
        case, tools = self.root / "caso", FakeTools(pages=3)
        tools.fail_ocr = True
        self.assertEqual(self.texts(self.ingest(case, tools, task="analyze")), ["", "", ""])
        tools.fail_ocr = False
        self.assertTrue(all(self.texts(self.ingest(case, tools, task="analyze", force=True))))

    def test_editing_a_reference_analyses_again_without_repeating_ocr(self):
        case, tools = self.root / "caso", FakeTools(pages=3)
        before = self.ingest(case, tools, task="analyze")
        with mock.patch.object(ingest_document, "engine_fingerprint", return_value="catalogo-atualizado"):
            after = self.ingest(case, tools, task="analyze")
        self.assertEqual(tools.ocr_calls, 5)
        self.assertNotEqual(before["execution_fingerprint"], after["execution_fingerprint"])

    def revisions(self, case: Path):
        memory = json.loads((case / "case_memory.json").read_text(encoding="utf-8"))
        return memory["corpus_revision"], [p["content_revision"] for d in memory["documents"] for p in d["pages"]]

    def test_same_file_in_another_folder_keeps_the_revision(self):
        tools = FakeTools(pages=3)
        self.ingest(self.root / "pasta a", tools)
        self.ingest(self.root / "outra" / "pasta b", tools)
        self.assertEqual(self.revisions(self.root / "pasta a"), self.revisions(self.root / "outra" / "pasta b"))

    def make_legacy(self, case: Path):
        """Rewrite the memory as the previous version did: revision with the absolute folder of the images."""
        path = case / "case_memory.json"
        memory = json.loads(path.read_text(encoding="utf-8"))
        for document in memory["documents"]:
            for page in document["pages"]:
                page.pop("content_identity", None)
                page["content_revision"] = case_memory._revision(page, page["visuals"])
        memory["corpus_revision"] = case_memory.identity([(d["sha256"], [(p["pdf_page"], p["content_revision"]) for p in d["pages"]])
                                                          for d in sorted(memory["documents"], key=lambda d: d["sha256"])])
        path.write_text(json.dumps(memory, ensure_ascii=False), encoding="utf-8")

    def test_existing_case_keeps_revisions_and_reading_even_after_moving(self):
        case, tools = self.root / "caso", FakeTools(pages=3)
        self.ingest(case, tools)
        current = self.revisions(case)
        self.make_legacy(case)
        legacy = self.revisions(case)
        self.assertNotEqual(current, legacy)
        case_packet.reading_packet(case)
        self.assertTrue(case_packet.reading_progress(case)["complete"])
        self.ingest(case, tools, force=True)
        self.assertEqual(self.revisions(case), legacy)
        moved = self.root / "computador novo" / "caso"
        moved.parent.mkdir()
        shutil.move(str(case), str(moved))
        for _ in range(2):  # the second run starts from a memory that already carries the kept revision
            self.ingest(moved, tools, force=True)
            self.assertEqual(self.revisions(moved), legacy)
            self.assertTrue(case_packet.reading_progress(moved)["complete"])
        update = json.loads((moved / "case_memory.json").read_text(encoding="utf-8"))["update"]
        self.assertEqual((update["changed_pages"], update["requires_legal_reassessment"]), ([], False))

    def test_changed_content_never_keeps_the_old_revision(self):
        case, tools = self.root / "caso", FakeTools(pages=3)
        self.ingest(case, tools)
        self.make_legacy(case)
        self.ingest(case, tools, force=True)
        page = json.loads((case / "case_memory.json").read_text(encoding="utf-8"))["documents"][0]["pages"][0]
        kept = case_memory.page_revision(page)
        self.assertEqual(kept, page["content_revision"])
        for change in ({"text": "outro texto"}, {"visuals": [{**page["visuals"][0], "ocr_text": "outro"}]},
                       {"visuals": [{**page["visuals"][0], "sha256": "0" * 64}]}):
            altered = {**page, **change}
            self.assertNotEqual(case_memory.page_revision(altered), kept)
            fresh = {k: v for k, v in altered.items() if k not in {"content_revision", "content_identity"}}
            case_memory.keep_known_revision(fresh, page)
            self.assertNotEqual(fresh["content_revision"], kept)


if __name__ == "__main__":
    unittest.main()
