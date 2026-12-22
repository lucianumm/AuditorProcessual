"""Strict evidence coverage gate: media formats, transcripts, matrix states and delivery.

All files are synthetic. The scenario mirrors the reported failure: an audit that
identified audio files and unread pages and still delivered as if complete.
"""
from __future__ import annotations

import copy
import email.message
import hashlib
import json
import shutil
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE))

from scripts.case_memory import atomic_json  # noqa: E402
from scripts.case_packet import layer_text, reading_packet  # noqa: E402
from scripts.contracts import validate_contract  # noqa: E402
from scripts.document_formats import extract_bundle, extract_eml, inspect_format, media_kind  # noqa: E402
from scripts.document_relations import record_relation  # noqa: E402
from tests.reading import read_all  # noqa: E402
from scripts.evidence_coverage import coverage_findings, load_attempts, record_attempt, record_reading, register_missing, write_matrix  # noqa: E402
from scripts.ingest_document import run_ingest  # noqa: E402
from scripts.legal_review import finalize  # noqa: E402
from scripts.media_evidence import validate_media_transcript  # noqa: E402
from scripts.media_tools import segments_to_sidecar  # noqa: E402
from tests.test_pje_ingestion import make_valid_png  # noqa: E402
from tests.test_precision_v4 import v4_fixture  # noqa: E402

OGG = b"OggS\x00\x02" + b"\x00" * 20 + b"synthetic-opus-stream"
MP4 = b"\x00\x00\x00\x18ftypisom" + b"\x00" * 16 + b"synthetic-video"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def audio_transcript(digest: str, **changes) -> dict:
    payload = {
        "schema_version": "1.0", "source_sha256": digest, "media_kind": "audio", "duration_ms": 12000,
        "language": "pt-BR", "source": "asr_local", "tool_reference": "faster-whisper (local, sintético)",
        "conference": {"status": "none"}, "speakers": [{"label": "Falante 1"}, {"label": "Falante 2"}],
        "segments": [
            {"start_ms": 0, "end_ms": 5000, "type": "speech", "speaker_label": "Falante 1",
             "text": "Pode subir sem o cinto, é rapidinho.", "confidence": "medium"},
            {"start_ms": 5000, "end_ms": 7000, "type": "inaudible", "text": "ruído de máquina"},
            {"start_ms": 7000, "end_ms": 12000, "type": "speech", "speaker_label": "Falante 2",
             "text": "Tá bom.", "confidence": "high"}]}
    payload.update(changes)
    return payload


def video_transcript(digest: str, **changes) -> dict:
    payload = audio_transcript(digest, media_kind="video", duration_ms=9000, segments=[
        {"start_ms": 0, "end_ms": 9000, "type": "other_sound", "text": "ruído ambiente sem fala"}])
    payload.update(frame_sampling={"method": "mudança de cena + intervalo fixo", "interval_ms": 3000},
                   frames=[{"t_ms": 0, "description": "Pessoa não identificada sobre escada sem cinto visível."},
                           {"t_ms": 3000, "description": "A escada se inclina para a esquerda."},
                           {"t_ms": 6000, "description": "Pessoa não identificada no chão."}])
    payload.update(changes)
    return payload


class Base(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.output = self.root / "saida"

    def write(self, name: str, data: bytes) -> Path:
        path = self.root / name
        path.write_bytes(data)
        return path

    def sidecar(self, name: str, payload: dict) -> Path:
        path = self.root / name
        path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        return path

    def memory(self) -> dict:
        return json.loads((self.output / "case_memory.json").read_text(encoding="utf-8"))


class MediaFormats(Base):
    def test_phone_formats_are_accepted_by_signature(self):
        samples = {
            "gravacao.m4a": b"\x00\x00\x00\x20ftypM4A " + b"\x00" * 8, "video.mov": b"\x00\x00\x00\x14ftypqt  " + b"\x00" * 8,
            "legado.mov": b"\x00\x00\x00\x08wide" + b"\x00" * 8, "chamada.amr": b"#!AMR\n" + b"\x00" * 8,
            "celular.3gp": b"\x00\x00\x00\x18ftyp3gp4" + b"\x00" * 8, "voz.aac": b"\xff\xf1\x50\x80" + b"\x00" * 8,
            "som.flac": b"fLaC" + b"\x00" * 8, "camera.mkv": b"\x1a\x45\xdf\xa3" + b"\x00" * 8,
            "antigo.avi": b"RIFF\x00\x00\x00\x00AVI LIST", "radio.wma": b"\x30\x26\xb2\x75\x8e\x66\xcf\x11" + b"\x00" * 8,
        }
        for name, data in samples.items():
            with self.subTest(name=name):
                self.assertEqual(inspect_format(self.write(name, data)), "audio_video")
        self.assertEqual(media_kind(Path("x.mov")), "video")
        self.assertEqual(media_kind(Path("x.m4a")), "audio")

    def test_wrong_signature_is_rejected(self):
        for name in ("falso.m4a", "falso.amr", "falso.mov"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                inspect_format(self.write(name, "texto comum que finge ser mídia".encode()))

    def test_zip_never_drops_an_entry_silently(self):
        bundle = self.root / "whatsapp.zip"
        with zipfile.ZipFile(bundle, "w") as archive:
            archive.writestr("conversa.txt", "Mensagem sintética.")
            archive.writestr("PTT-0001.m4a", b"\x00\x00\x00\x20ftypM4A " + b"\x00" * 8)
            archive.writestr("planilha.numbers", b"binario-desconhecido")
        _, warnings = extract_bundle(bundle)
        audio = [w for w in warnings if w.startswith("AUDIO_TRANSCRIPTION_REQUIRED:")]
        unknown = [w for w in warnings if w.startswith("EMBEDDED_REVIEW_REQUIRED:")]
        self.assertTrue(audio and "PTT-0001.m4a" in audio[0] and "SHA-256:" in audio[0])
        self.assertTrue(unknown and "planilha.numbers" in unknown[0])
        manifest = run_ingest(bundle, self.output, task="ingest")["manifest"]
        self.assertFalse(manifest["coverage"]["full_conversion_complete"])
        self.assertEqual({item["review"] for item in manifest["coverage"]["embedded_pending"]}, {"media", "extraction"})

    def test_email_audio_attachment_is_listed_with_hash(self):
        message = email.message.EmailMessage()
        message["From"] = "rh@empresa.sintetica.br"
        message["To"] = "trabalhador@exemplo.sintetico.br"
        message["Subject"] = "Áudio do supervisor"
        message.set_content("Segue o áudio.")
        message.add_attachment(OGG, maintype="audio", subtype="ogg", filename="supervisor.ogg")
        _, warnings = extract_eml(self.write("mensagem.eml", message.as_bytes()))
        self.assertTrue(any(w.startswith("AUDIO_TRANSCRIPTION_REQUIRED:") and sha(OGG) in w for w in warnings))


class TranscriptContract(Base):
    def test_valid_transcripts_pass_schema_and_rules(self):
        for payload, kind in ((audio_transcript("a" * 64), "audio"), (video_transcript("a" * 64), "video")):
            with self.subTest(kind=kind):
                self.assertEqual(validate_contract(payload, "media_transcript.schema.json"), [])
                self.assertEqual(validate_media_transcript(payload, "a" * 64, kind), [])

    def test_defects_are_refused(self):
        base = audio_transcript("a" * 64)
        cases = {
            "lacuna": dict(base, segments=[base["segments"][0], base["segments"][2]]),
            "fim": dict(base, segments=base["segments"][:1]),
            "falante nomeado": dict(base, segments=[dict(base["segments"][0], speaker_label="João")] + base["segments"][1:]),
            "identidade pela voz": dict(base, speakers=[{"label": "Falante 1", "identity": "Supervisor"}]),
            "externo sem autorização": dict(base, source="external_authorized"),
            "hash": dict(base, source_sha256="b" * 64),
            "fala vazia": dict(base, segments=[dict(base["segments"][0], text=" ")] + base["segments"][1:]),
        }
        for label, payload in cases.items():
            with self.subTest(label=label):
                self.assertTrue(validate_media_transcript(payload, "a" * 64, "audio"))
        video = video_transcript("a" * 64)
        for label, payload in {"sem quadros": dict(video, frames=[]),
                               "quadro distante": dict(video, frames=video["frames"][:1]),
                               "intervalo longo": dict(video, frame_sampling={"method": "x", "interval_ms": 60000})}.items():
            with self.subTest(label=label):
                self.assertTrue(validate_media_transcript(payload, "a" * 64, "video"))

    def test_identity_only_with_declared_basis(self):
        payload = audio_transcript("a" * 64, speakers=[{"label": "Falante 1", "identity": "Nome dito na gravação",
                                                         "identity_basis": "self_identified_in_recording"}])
        self.assertEqual(validate_media_transcript(payload, "a" * 64, "audio"), [])

    def test_asr_draft_fills_silences_and_is_valid(self):
        sidecar = segments_to_sidecar([{"start_ms": 1000, "end_ms": 4000, "text": "Fala"},
                                       {"start_ms": 6000, "end_ms": 8000, "text": ""}],
                                      source_sha256="a" * 64, kind="audio", duration_ms=10000, tool_reference="teste")
        self.assertEqual([s["type"] for s in sidecar["segments"]], ["silence", "speech", "silence", "inaudible", "silence"])
        self.assertEqual(validate_media_transcript(sidecar, "a" * 64, "audio"), [])
        self.assertTrue(any("Falante 1" in item for item in sidecar["limitations"]))


class MediaIngestion(Base):
    def test_audio_without_transcript_stays_pending_and_with_it_is_examined(self):
        audio = self.write("audio_supervisor.ogg", OGG)
        manifest = run_ingest(audio, self.output, task="ingest")["manifest"]
        self.assertTrue(manifest["coverage"]["media_review_pending"])
        self.assertEqual(manifest["evidence_coverage"]["status"], "omission")
        page = json.loads((self.output / "pages.jsonl").read_text(encoding="utf-8").splitlines()[0])
        self.assertEqual(page["status"], "PARTIAL")
        self.assertFalse(page["media"]["transcript_checked"])

        manifest = run_ingest(audio, self.output, task="ingest",
                              media_transcripts=self.sidecar("t.json", audio_transcript(sha(OGG))))["manifest"]
        self.assertTrue(manifest["coverage"]["full_conversion_complete"])
        self.assertFalse(manifest["coverage"]["media_review_pending"])
        page = json.loads((self.output / "pages.jsonl").read_text(encoding="utf-8").splitlines()[0])
        self.assertIn("[00:00:05.000–00:00:07.000] [inaudível]", page["media"]["layer_text"])
        self.assertIn("não conferida", " ".join(page["media"]["limitations"]))
        self.assertIn("Transcrição registrada da mídia", (self.output / "processo_completo.md").read_text(encoding="utf-8"))
        matrix = json.loads((self.output / "matriz_cobertura_probatoria.json").read_text(encoding="utf-8"))
        self.assertEqual(validate_contract(matrix, "evidence_coverage.schema.json"), [])
        audio_rows = [row for row in matrix["items"] if row["item_id"] == sha(OGG)]
        self.assertEqual((audio_rows[0]["status"], audio_rows[0]["awaiting_reading_only"]), ("pendente_omissao", True))
        read_all(self.output)
        audio_rows = [row for row in write_matrix(self.output)["items"] if row["item_id"] == sha(OGG)]
        self.assertEqual(audio_rows[0]["status"], "examinado_com_limitacao")
        self.assertIn("transcrição", audio_rows[0]["done_layers"])

    def test_media_layer_is_exported_in_reading_batches_and_search(self):
        audio = self.write("audio.ogg", OGG)
        run_ingest(audio, self.output, task="ingest", media_transcripts=self.sidecar("t.json", audio_transcript(sha(OGG))))
        packet = reading_packet(self.output)
        media = [segment for segment in packet["segments"] if segment["layer"] == "media"]
        self.assertTrue(media and "sem o cinto" in media[0]["text"])
        page = self.memory()["documents"][0]["pages"][0]
        self.assertIn("Falante 1", layer_text(page, "media"))

    def test_video_requires_frames(self):
        video = self.write("camera.mp4", MP4)
        with self.assertRaisesRegex(ValueError, "quadros"):
            run_ingest(video, self.output, task="ingest",
                       media_transcripts=self.sidecar("v.json", video_transcript(sha(MP4), frames=[])))
        manifest = run_ingest(video, self.output, task="ingest",
                              media_transcripts=self.sidecar("v2.json", video_transcript(sha(MP4))))["manifest"]
        self.assertTrue(manifest["coverage"]["full_conversion_complete"])
        row = next(r for r in write_matrix(self.output)["items"] if r["item_id"] == sha(MP4))
        self.assertEqual(row["required_layers"], ["transcrição", "quadros", "leitura"])
        self.assertEqual(row["status"], "pendente_omissao")  # an automatic transcript nobody read
        read_all(self.output)
        row = next(r for r in write_matrix(self.output)["items"] if r["item_id"] == sha(MP4))
        self.assertEqual(set(row["done_layers"]), {"transcrição", "quadros"})
        self.assertEqual(row["status"], "examinado_com_limitacao")

    def test_transcript_only_for_media_sources(self):
        source = self.write("fonte.txt", "Texto.".encode())
        with self.assertRaisesRegex(ValueError, "áudio ou vídeo"):
            run_ingest(source, self.output, media_transcripts=self.sidecar("t.json", audio_transcript("a" * 64)))

    def test_standalone_image_is_resolved_only_by_semantic_description(self):
        data = make_valid_png(12, 8)
        image = self.write("foto_local.png", data)
        manifest = run_ingest(image, self.output, task="ingest")["manifest"]
        self.assertFalse(manifest["coverage"]["full_conversion_complete"])
        description = {"source_sha256": sha(data), "pages": {"1": {
            "semantic_description": "Fotografia de escada caída ao lado de piso molhado.",
            "description_source": "vision_model", "outcome": "completed", "source_sha256": sha(data)}}, "images": []}
        manifest = run_ingest(image, self.output, task="ingest", image_descriptions=self.sidecar("d.json", description))["manifest"]
        self.assertTrue(manifest["coverage"]["full_conversion_complete"])
        row = next(r for r in write_matrix(self.output)["items"] if r["item_id"] == sha(data))
        self.assertEqual(row["status"], "examinado")


class MatrixStates(Base):
    def setUp(self):
        super().setUp()
        run_ingest(self.write("fonte.txt", "O acidente ocorreu em 10/03/2026.".encode()), self.output, task="analyze")
        run_ingest(self.write("audio.ogg", OGG), self.output, task="ingest")
        self.audio = sha(OGG)
        read_all(self.output)

    def test_identified_media_without_attempt_is_omission(self):
        matrix = write_matrix(self.output)
        self.assertEqual(matrix["status"], "omission")
        row = next(r for r in matrix["items"] if r["item_id"] == self.audio)
        self.assertEqual(row["status"], "pendente_omissao")
        self.assertIn("1 omissões", matrix["reconference_line"])
        self.assertIn("OMISSÃO", (self.output / "matriz_cobertura_probatoria.md").read_text(encoding="utf-8"))

    def test_ladder_turns_omission_into_documented_impossibility(self):
        record_attempt(self.output, item_id=self.audio, step="host_capability", tool="chat sem entrada de áudio",
                       result="unavailable", observed="A sessão não aceita arquivo de áudio.")
        self.assertEqual(write_matrix(self.output)["status"], "omission")  # one rung is not the ladder
        record_attempt(self.output, item_id=self.audio, step="local_tool", tool="media_tools.py transcribe",
                       result="unavailable", observed="faster-whisper não instalado.", affected_issue_ids=["I1"])
        matrix = write_matrix(self.output)
        self.assertEqual(matrix["status"], "partial")
        row = next(r for r in matrix["items"] if r["item_id"] == self.audio)
        self.assertEqual(row["status"], "pendente_impossibilidade")
        self.assertEqual(row["affected_issue_ids"], ["I1"])
        self.assertIn("Pedir ao usuário", row["next_step"])

    def test_declared_success_without_examination_stays_omission(self):
        for step in ("host_capability", "local_tool"):
            record_attempt(self.output, item_id=self.audio, step=step, tool="x", result="failed", observed="falhou")
        record_attempt(self.output, item_id=self.audio, step="user_request", tool="pedido", result="succeeded",
                       observed="Usuário enviou transcrição.")
        row = next(r for r in write_matrix(self.output)["items"] if r["item_id"] == self.audio)
        self.assertEqual(row["status"], "pendente_omissao")

    def test_attempt_validation(self):
        with self.assertRaisesRegex(ValueError, "desconhecido"):
            record_attempt(self.output, item_id="f" * 64, step="local_tool", tool="x", result="failed", observed="y")
        with self.assertRaisesRegex(ValueError, "autorização"):
            record_attempt(self.output, item_id=self.audio, step="external_authorized", tool="API", result="failed", observed="y")
        with self.assertRaisesRegex(ValueError, "observed"):
            record_attempt(self.output, item_id=self.audio, step="local_tool", tool="x", result="failed", observed=" ")

    def test_missing_and_decisive_items(self):
        for step in ("host_capability", "local_tool"):
            record_attempt(self.output, item_id=self.audio, step=step, tool="x", result="unavailable", observed="indisponível")
        missing = register_missing(self.output, label="Vídeo da câmera do galpão", cited_at="fonte.txt seg. 1",
                                   description="Inicial cita vídeo não anexado.", affected_issue_ids=["I1"])
        matrix = write_matrix(self.output)
        self.assertEqual(matrix["status"], "partial")
        self.assertEqual(next(r for r in matrix["items"] if r["item_id"] == missing["id"])["status"], "nao_recebido")
        register_missing(self.output, label="Vídeo da câmera do galpão", cited_at="fonte.txt seg. 1",
                         description="Única prova da dinâmica do acidente.", affected_issue_ids=["I1"], decisive=True)
        self.assertEqual(len(load_attempts(self.output)["missing"]), 1)
        self.assertEqual(write_matrix(self.output)["status"], "blocked")

    def test_zip_entry_is_resolved_by_ingesting_the_same_bytes(self):
        bundle = self.root / "pacote.zip"
        with zipfile.ZipFile(bundle, "w") as archive:
            archive.writestr("audio_extra.ogg", OGG + b"-extra")
        run_ingest(bundle, self.output, task="ingest")
        entry = sha(OGG + b"-extra")
        self.assertIn(entry, {r["item_id"] for r in write_matrix(self.output)["items"]})
        extracted = self.write("audio_extra.ogg", OGG + b"-extra")
        run_ingest(extracted, self.output, task="ingest",
                   media_transcripts=self.sidecar("t.json", audio_transcript(entry)))
        read_all(self.output)
        rows = [r for r in write_matrix(self.output)["items"] if r["item_id"] == entry]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["origin"], "arquivo recebido")
        self.assertEqual(rows[0]["status"], "examinado_com_limitacao")

    def test_linked_pdf_version_resolves_office_visuals(self):
        docx = self.root / "laudo.docx"
        with zipfile.ZipFile(docx, "w") as archive:
            archive.writestr("word/document.xml", '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                             '<w:body><w:p><w:r><w:t>Laudo sintético.</w:t></w:r></w:p></w:body></w:document>')
            archive.writestr("word/media/foto.png", make_valid_png(2, 2))
        run_ingest(docx, self.output, task="ingest")
        docx_sha = sha(docx.read_bytes())
        row = next(r for r in write_matrix(self.output)["items"] if r["item_id"] == docx_sha)
        self.assertIn("incorporados", " ".join(row["pending_reasons"]))
        converted = self.write("laudo_convertido.txt", "Laudo sintético com foto descrita: escada caída.".encode())
        run_ingest(converted, self.output, task="ingest")
        record_relation(self.output, older=docx_sha, newer=sha(converted.read_bytes()), relation="same_document_version",
                        reason="Conversão integral com a imagem descrita", recorded_by="teste")
        read_all(self.output)
        row = next(r for r in write_matrix(self.output)["items"] if r["item_id"] == docx_sha)
        self.assertEqual(row["status"], "examinado")
        self.assertIn("versão vinculada", " ".join(row["limitations"]))
        self.assertEqual(row["resolved_by"], sha(converted.read_bytes()))


class DeliveryGate(Base):
    """The reported failure: audio identified, never heard, analysis delivered anyway."""

    def setUp(self):
        super().setUp()
        run_ingest(self.write("fonte.txt", "O pagamento foi realizado.".encode()), self.output, task="analyze")
        run_ingest(self.write("audio.ogg", OGG), self.output, task="ingest")
        self.audio = sha(OGG)

    def complete_pages(self, review: dict) -> dict:
        """The fixture reviews the text page; the audio segment is reviewed as well."""
        from scripts.case_memory import page_revision
        for doc in self.memory()["documents"]:
            for page in doc["pages"]:
                page_id = f"{doc['sha256']}:{page['pdf_page']}"
                if page_id not in review["reviewed_pages"]:
                    review["reviewed_pages"].append(page_id)
                    review["page_reviews"].append({"page_id": page_id, "content_revision": page_revision(page),
                                                   "relevance": "context", "fact_ids": [], "reviewed_by": "test-fixture",
                                                   "findings": "Mídia examinada pela camada registrada; sem fato extraído neste cenário."})
        return review

    def review(self, capabilities: bool = True) -> Path:
        review, _ = v4_fixture(self.output)
        review = self.complete_pages(review)
        if capabilities:
            review["execution_context"]["capabilities"]["audio_transcription"] = {"status": "not_tested"}
        path = self.root / f"review_{len(list(self.root.glob('review_*.json')))}.json"
        atomic_json(path, review)
        return path

    def test_omission_blocks_delivery(self):
        result = finalize(self.output, self.review())
        self.assertTrue(any("Omissão não é estado de entrega" in error for error in result["errors"]))
        self.assertEqual(result["draft_status"], "blocked")
        self.assertEqual(result["evidence_coverage"]["status"], "omission")

    def test_media_corpus_requires_transcription_capability_statement(self):
        result = finalize(self.output, self.review(capabilities=False))
        self.assertTrue(any("audio_transcription" in error for error in result["errors"]))

    def test_documented_impossibility_allows_only_a_qualified_partial_delivery(self):
        for step in ("host_capability", "local_tool"):
            record_attempt(self.output, item_id=self.audio, step=step, tool="teste", result="unavailable",
                           observed="Sem transcrição disponível nesta execução.")
        result = finalize(self.output, self.review())
        self.assertEqual(result["errors"], [])
        self.assertEqual(result["evidence_coverage"]["status"], "partial")
        codes = {f["code"] for f in result["findings"]}
        self.assertIn("EVIDENCE_NOT_EXAMINED", codes)
        self.assertEqual(result["analysis_status"], "qualified")
        self.assertEqual(result["status"], "partial_for_professional_review")
        gate = json.loads((self.output / "quality_gate.json").read_text(encoding="utf-8"))
        self.assertEqual(gate["gates"]["evidence_coverage"]["status"], "partial")

    def test_transcribed_audio_is_read_and_qualifies_only_its_facts(self):
        run_ingest(self.write("audio.ogg", OGG), self.output, task="ingest", force=True,
                   media_transcripts=self.sidecar("t.json", audio_transcript(self.audio)))
        review = self.complete_pages(v4_fixture(self.output)[0])
        self.assertIn("media", {r["layer"] for r in review["reading_coverage"]})
        review["execution_context"]["capabilities"]["audio_transcription"] = {"status": "not_tested"}
        path = self.root / "review.json"
        atomic_json(path, review)
        result = finalize(self.output, path)
        self.assertEqual(result["errors"], [])
        self.assertEqual(result["evidence_coverage"]["status"], "complete")
        # No fact cites the audio: nothing relies on an unconferred passage.
        self.assertNotIn("AUTOMATIC_TRANSCRIPT_NOT_CONFERRED", {f["code"] for f in result["findings"]})
        self.assertEqual(result["analysis_status"], "concluded")
        # A fact quoting the transcript is qualified until the passage is conferred by listening.
        cited = copy.deepcopy(review)
        cited["facts"][0]["sources"].append({"source_sha256": self.audio, "pdf_page": 1, "quote": "sem o cinto"})
        matrix = json.loads((self.output / "matriz_cobertura_probatoria.json").read_text(encoding="utf-8"))
        _, derived = coverage_findings(matrix, self.memory(), cited)
        self.assertEqual([(f["code"], f["scope"], f["target_ids"]) for f in derived],
                         [("AUTOMATIC_TRANSCRIPT_NOT_CONFERRED", "document", [self.audio])])

    def test_media_reading_layer_cannot_be_skipped(self):
        run_ingest(self.write("audio.ogg", OGG), self.output, task="ingest", force=True,
                   media_transcripts=self.sidecar("t.json", audio_transcript(self.audio)))
        review = self.complete_pages(v4_fixture(self.output)[0])
        review["reading_coverage"] = [r for r in review["reading_coverage"] if r["layer"] != "media"]
        review["execution_context"]["capabilities"]["audio_transcription"] = {"status": "not_tested"}
        path = self.root / "review.json"
        atomic_json(path, copy.deepcopy(review))
        self.assertTrue(any("não examinadas" in error for error in finalize(self.output, path)["errors"]))


class ReadingLayer(Base):
    """Extraction is not reading: text nobody received stays an omission (AG-01)."""

    def test_unread_then_read_then_changed(self):
        docx = self.root / "contrato.docx"
        with zipfile.ZipFile(docx, "w") as archive:
            archive.writestr("word/document.xml", '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                             '<w:body><w:p><w:r><w:t>Contrato sintético.</w:t></w:r></w:p></w:body></w:document>')
        run_ingest(docx, self.output, task="ingest")
        run_ingest(self.write("ata.html", b"<html><body><p>Ata sintetica.</p></body></html>"), self.output, task="ingest")
        chat = self.write("_chat.txt", "\n".join(f"[15/08/24, 10:{i % 60:02d}:00] Gerente: mensagem {i}" for i in range(3000)).encode())
        run_ingest(chat, self.output, task="ingest")
        matrix = write_matrix(self.output)
        self.assertEqual((matrix["status"], matrix["counts"]["pendente_omissao"]), ("omission", 3))
        self.assertTrue(all(row["done_layers"] == ["extração"] and row["awaiting_reading_only"] for row in matrix["items"]))
        self.assertIn("extraído e não lido", (self.output / "matriz_cobertura_probatoria.md").read_text(encoding="utf-8"))
        offset = reading_packet(self.output)["next_offset"]
        self.assertIsNotNone(offset)
        self.assertEqual(write_matrix(self.output)["status"], "omission")  # the conversation was only started
        read_all(self.output)
        self.assertEqual(write_matrix(self.output)["status"], "complete")
        # A new document needs reading; the others keep theirs.
        run_ingest(self.write("novo.txt", b"Recibo sintetico."), self.output, task="ingest")
        self.assertEqual(write_matrix(self.output)["counts"]["pendente_omissao"], 1)
        read_all(self.output)
        memory = self.memory()
        memory["documents"][0]["pages"][0]["text"] += " Cláusula acrescentada."
        self.assertEqual(write_matrix(self.output, memory)["counts"]["pendente_omissao"], 1)

    def test_altered_receipt_does_not_count(self):
        run_ingest(self.write("fonte.txt", b"Recibo de pagamento."), self.output, task="ingest")
        read_all(self.output)
        path = next((self.output / "reading_receipts").glob("*.json"))
        receipt = json.loads(path.read_text(encoding="utf-8"))
        receipt["segments"][0]["end"] -= 1
        path.write_text(json.dumps(receipt), encoding="utf-8")
        self.assertEqual(write_matrix(self.output)["status"], "omission")

    def test_reading_in_the_session_viewer(self):
        source = self.write("fonte.txt", b"Recibo de pagamento.")
        run_ingest(source, self.output, task="ingest")
        item = sha(source.read_bytes())
        with self.assertRaisesRegex(ValueError, "20 caracteres"):
            record_reading(self.output, item_id=item, tool="visualizador", observed="lido")
        with self.assertRaisesRegex(ValueError, "inexistentes"):
            record_reading(self.output, item_id=item, tool="visualizador", observed="Recibo de pagamento lido por inteiro.", pages=[9])
        record_reading(self.output, item_id=item, tool="visualizador da sessão", observed="Recibo de pagamento lido por inteiro.")
        self.assertEqual(write_matrix(self.output)["status"], "complete")


class LaborAccidentScenario(Base):
    """Synthetic work-accident corpus: CAT, photo, WhatsApp audio, call recording, CCTV video."""

    def test_every_item_reaches_the_matrix_and_the_delivery_state_is_honest(self):
        cat = self.write("cat.txt", "CASO SINTÉTICO. CAT: queda de escada em 10/03/2026 às 14h.".encode())
        photo = make_valid_png(16, 9)
        files = {"foto_local.png": photo, "whatsapp_supervisor.opus": OGG + b"-wa",
                 "chamada.m4a": b"\x00\x00\x00\x20ftypM4A " + b"\x00" * 8 + b"call", "cftv.mp4": MP4 + b"-cftv"}
        run_ingest(cat, self.output, task="audit")
        for name, data in files.items():
            run_ingest(self.write(name, data), self.output, task="ingest")
        register_missing(self.output, label="Vídeo da segunda câmera", cited_at="cat.txt seg. 1",
                         description="Citado pela testemunha, não anexado.", affected_issue_ids=["I1"])
        matrix = write_matrix(self.output)
        self.assertEqual(len(matrix["items"]), 6)
        self.assertEqual(matrix["status"], "omission")
        self.assertEqual(matrix["counts"]["pendente_omissao"], 5)  # four media/image items and the unread CAT

        # Examine what the session can: photo by vision, WhatsApp audio by transcript, video by frames.
        description = {"source_sha256": sha(photo), "images": [], "pages": {"1": {
            "semantic_description": "Escada de alumínio caída; piso molhado sem sinalização visível.",
            "description_source": "vision_model", "outcome": "completed", "source_sha256": sha(photo)}}}
        run_ingest(self.root / "foto_local.png", self.output, task="ingest", image_descriptions=self.sidecar("foto.json", description))
        run_ingest(self.root / "whatsapp_supervisor.opus", self.output, task="ingest",
                   media_transcripts=self.sidecar("wa.json", audio_transcript(sha(files["whatsapp_supervisor.opus"]))))
        run_ingest(self.root / "cftv.mp4", self.output, task="ingest",
                   media_transcripts=self.sidecar("cftv.json", video_transcript(sha(files["cftv.mp4"]))))
        # The call recording could not be transcribed: the ladder is documented.
        call = sha(files["chamada.m4a"])
        record_attempt(self.output, item_id=call, step="host_capability", tool="sessão sem áudio",
                       result="unavailable", observed="A interface não aceita áudio.")
        record_attempt(self.output, item_id=call, step="local_tool", tool="media_tools.py transcribe",
                       result="unavailable", observed="faster-whisper não instalado.", affected_issue_ids=["I1"])
        read_all(self.output)
        matrix = write_matrix(self.output)
        states = {row["item"]: row["status"] for row in matrix["items"]}
        self.assertEqual(states["cat.txt"], "examinado")
        self.assertEqual(states["foto_local.png"], "examinado")
        self.assertEqual(states["whatsapp_supervisor.opus"], "examinado_com_limitacao")
        self.assertEqual(states["cftv.mp4"], "examinado_com_limitacao")
        self.assertEqual(states["chamada.m4a"], "pendente_impossibilidade")
        self.assertEqual(states["Vídeo da segunda câmera"], "nao_recebido")
        self.assertEqual(matrix["status"], "partial")
        self.assertIn("0 omissões", matrix["reconference_line"])
        self.assertIn("AUDITORIA PARCIAL", matrix["reconference_line"])
        markdown = (self.output / "matriz_cobertura_probatoria.md").read_text(encoding="utf-8")
        self.assertIn("faster-whisper não instalado", markdown)
        self.assertIn("Conferir por escuta", markdown)


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "ffmpeg/ffprobe indisponíveis")
class LocalMediaTools(Base):
    def test_probe_and_frames_on_synthetic_video(self):
        import subprocess
        from scripts.media_tools import frames, probe
        clip = self.root / "clip.mp4"
        subprocess.run(["ffmpeg", "-nostdin", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc=duration=5:size=96x64:rate=10",
                        "-pix_fmt", "yuv420p", str(clip)], check=True, timeout=120)
        info = probe(clip)
        self.assertEqual(info["media_kind"], "video")
        self.assertTrue(info["has_video"])
        self.assertAlmostEqual(info["duration_ms"], 5000, delta=200)
        result = frames(clip, self.root / "quadros", interval_ms=2000)
        instants = [frame["t_ms"] for frame in result["frames"]]
        self.assertTrue({0, 2000, 4000} <= set(instants))
        self.assertTrue(all(len(frame["image_sha256"]) == 64 for frame in result["frames"]))


if __name__ == "__main__":
    unittest.main()
