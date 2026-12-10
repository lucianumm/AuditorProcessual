"""WhatsApp como linha do tempo, transcrição em lote retomável e apuração de ponto.csv (testes reais 2 e 3)."""
from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE))
sys.path.insert(0, str(CORE / "scripts"))

from scripts import media_tools, timesheet, whatsapp_timeline  # noqa: E402
from scripts.auditor import main as auditor  # noqa: E402

ANDROID = (
    "15/08/2024 10:22 - As mensagens e as chamadas são protegidas com a criptografia de ponta a ponta.\n"
    "15/08/2024 10:23 - Gerente: Hoje o caixa fecha às 23h\n"
    "e você fica até o fim\n"
    "15/08/2024 10:24 - Empregada: ‎PTT-20240815-WA0001.opus (arquivo anexado)\n"
    "15/08/2024 10:25 - Gerente: <Mídia oculta>\n"
    "16/08/2024 07:01 - Empregada: IMG-20240816-WA0002.jpg (arquivo anexado)\n"
    "16/08/2024 07:02 - Gerente: Esta mensagem foi apagada\n"
    "16/08/2024 07:03 - Empregada: VID-20240816-WA0003.mp4 (arquivo anexado)\n"
)
IOS = (
    "‎[15/08/24, 10:22:33 PM] Gerente: Amanhã às 5h50\n"
    "[15/08/24, 10:23:01 PM] Empregada: ‎<anexado: 00000012-AUDIO-2024-08-15-22-23-01.opus>\n"
)


def sidecar(sha: str | None = None, text: str = "venha amanhã às cinco e cinquenta") -> dict:
    data = {"source": "asr_local", "conference": {"status": "none"}, "duration_ms": 2000,
            "segments": [{"start_ms": 0, "end_ms": 1500, "type": "speech", "speaker_label": "Falante 1", "text": text},
                         {"start_ms": 1500, "end_ms": 2000, "type": "inaudible"}]}
    if sha:
        data["source_sha256"] = sha
    return data


class WhatsAppTimeline(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.export = self.root / "exportacao"
        self.export.mkdir()
        (self.export / "Conversa do WhatsApp com Loja.txt").write_text(ANDROID, encoding="utf-8")
        (self.export / "PTT-20240815-WA0001.opus").write_bytes(b"OggS-audio")
        (self.export / "VID-20240816-WA0003.mp4").write_bytes(b"video")
        (self.export / "nao_citado.jpg").write_bytes(b"jpg")
        self.transcripts = self.root / "transcricoes"
        self.transcripts.mkdir()

    def test_messages_lines_attachments_and_pending_media(self):
        sha = media_tools._sha256(self.export / "PTT-20240815-WA0001.opus")
        (self.transcripts / "PTT-20240815-WA0001.opus.json").write_text(json.dumps(sidecar(sha)), encoding="utf-8")
        timeline = whatsapp_timeline.build_timeline(self.export, self.transcripts)
        self.assertEqual(timeline["format"], "android")
        self.assertEqual(timeline["messages_total"], 7)
        self.assertEqual(timeline["messages"][1]["lines"], [2, 3])
        self.assertIn("até o fim", timeline["messages"][1]["text"])
        self.assertTrue(timeline["messages"][0]["system"])
        self.assertEqual(timeline["counts"], {"anexos_citados": 3, "presentes": 2, "ausentes": 1, "transcritos": 1,
                                              "midia_oculta": 1, "apagadas": 1})
        audio = timeline["messages"][2]["attachments"][0]
        self.assertEqual((audio["kind"], audio["sha256"]), ("audio", sha))
        self.assertIn("não conferida", audio["transcript"]["status"])
        self.assertIn("[00:01] [inaudível]", audio["transcript"]["text"])
        self.assertEqual([p["name"] for p in timeline["pending_media"]], ["VID-20240816-WA0003.mp4"])
        self.assertEqual(timeline["unreferenced_files"], ["nao_citado.jpg"])
        self.assertEqual(timeline["period"], {"first": "2024-08-15", "last": "2024-08-16"})

    def test_transcript_of_another_file_is_not_used_and_txt_is_accepted(self):
        (self.transcripts / "PTT-20240815-WA0001.json").write_text(json.dumps(sidecar("0" * 64)), encoding="utf-8")
        (self.transcripts / "VID-20240816-WA0003.txt").write_text("fala transcrita pela sessão", encoding="utf-8")
        timeline = whatsapp_timeline.build_timeline(self.export, self.transcripts)
        audio = timeline["messages"][2]["attachments"][0]
        self.assertIn("SHA-256 diverge", audio["transcript"]["status"])
        self.assertEqual([p["name"] for p in timeline["pending_media"]], ["PTT-20240815-WA0001.opus"])
        markdown = whatsapp_timeline.timeline_markdown(timeline)
        self.assertIn("fala transcrita pela sessão", markdown)
        self.assertIn("[anexo ausente do pacote: IMG-20240816-WA0002.jpg", markdown)
        self.assertIn("| 2–3 | 15/08/2024 | 10:23 | Gerente |", markdown)

    def test_ios_zip_and_single_txt(self):
        archive = self.root / "ios.zip"
        with zipfile.ZipFile(archive, "w") as handle:
            handle.writestr("_chat.txt", IOS)
            handle.writestr("00000012-AUDIO-2024-08-15-22-23-01.opus", b"audio")
            handle.writestr("../fora.txt", "ignorado")
        timeline = whatsapp_timeline.build_timeline(archive)
        self.assertEqual(timeline["format"], "ios")
        self.assertEqual(timeline["messages"][0]["time"], "22:22:33")
        self.assertEqual(timeline["messages"][0]["date_iso"], "2024-08-15")
        self.assertTrue(timeline["messages"][1]["attachments"][0]["present"])
        self.assertEqual(len(timeline["pending_media"]), 1)
        single = whatsapp_timeline.build_timeline(self.export / "Conversa do WhatsApp com Loja.txt")
        self.assertEqual(single["counts"]["presentes"], 2)

    def test_cli_auditor_and_mcp(self):
        out = self.root / "saida"
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(whatsapp_timeline.main([str(self.export), "--saida", str(out)]), 0)
            self.assertEqual(whatsapp_timeline.main([str(self.export)]), 0)
            self.assertEqual(whatsapp_timeline.main([str(self.root / "vazio.zip")]), 2)
            self.assertEqual(auditor(["whatsapp", str(self.export), "--saida", str(out),
                                      "--transcricoes", str(self.transcripts)]), 0)
        self.assertTrue((out / "whatsapp_timeline.md").is_file())
        self.assertEqual(json.loads((out / "whatsapp_timeline.json").read_text(encoding="utf-8"))["messages_total"], 7)
        empty = self.root / "sem_txt"
        empty.mkdir()
        with self.assertRaises(ValueError):
            whatsapp_timeline.build_timeline(empty)
        import mcp_server
        with mock.patch.dict("os.environ", {"AUDITOR_PROCESSUAL_ROOTS": str(self.root)}):
            summary = mcp_server._tool_media_tools({"media_path": str(self.export), "action": "whatsapp"})
            written = mcp_server._tool_media_tools({"media_path": str(self.export), "action": "whatsapp",
                                                    "out_dir": str(out), "transcripts_dir": str(self.transcripts)})
        self.assertNotIn("messages", summary)
        self.assertEqual(len(written["written"]), 2)


class TranscribeBatch(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.media = self.root / "midias"
        self.media.mkdir()
        for name in ("a.opus", "b.opus", "c.mp4"):
            (self.media / name).write_bytes(name.encode())
        (self.media / "foto.jpg").write_bytes(b"jpg")
        self.out = self.root / "transcricoes"

    def fake(self, fail: set[str] = frozenset()):
        calls = []

        def transcribe(path, model, *, language="pt", work_dir=None):
            calls.append(path.name)
            if path.name in fail:
                raise RuntimeError("ffmpeg falhou ao converter")
            return {"source_sha256": media_tools._sha256(path), "duration_ms": 61000, "segments": []}
        return calls, transcribe

    def test_priority_limit_and_resume(self):
        calls, fake = self.fake()
        with mock.patch.object(media_tools, "transcribe", fake):
            first = media_tools.transcribe_batch(self.media, "small", self.out, priority=["c.mp4"], limit=2)
            self.assertEqual(calls, ["c.mp4", "a.opus"])
            self.assertEqual(first["counts"], {"transcrito": 2, "ja_transcrito": 0, "falhou": 0, "pendente": 1})
            self.assertFalse(first["complete"])
            second = media_tools.transcribe_batch(self.media, "small", self.out)
        self.assertEqual(calls, ["c.mp4", "a.opus", "b.opus"])
        self.assertEqual(second["counts"], {"transcrito": 1, "ja_transcrito": 2, "falhou": 0, "pendente": 0})
        self.assertTrue(second["complete"])
        self.assertIn("| c.mp4 | video | 1:01 | ja_transcrito |", (self.out / "transcricoes_indice.md").read_text(encoding="utf-8"))
        # The output names are the ones the timeline looks for.
        self.assertTrue((self.out / "a.opus.json").is_file())

    def test_changed_file_is_transcribed_again_and_failures_are_recorded(self):
        calls, fake = self.fake(fail={"b.opus"})
        (self.out).mkdir()
        (self.out / "a.opus.json").write_text(json.dumps({"source_sha256": "0" * 64}), encoding="utf-8")
        (self.out / "c.mp4.json").write_text("{corrompido", encoding="utf-8")
        with mock.patch.object(media_tools, "transcribe", fake):
            result = media_tools.transcribe_batch(self.media, "small", self.out)
        self.assertEqual(calls, ["a.opus", "b.opus", "c.mp4"])
        failed = [r for r in result["items"] if r["status"] == "falhou"]
        self.assertEqual([r["name"] for r in failed], ["b.opus"])

    def test_missing_engine_stops_and_leaves_the_rest_pending(self):
        def unavailable(*_args, **_kwargs):
            raise RuntimeError("faster-whisper não instalado; registrar a tentativa local como 'unavailable'")
        with mock.patch.object(media_tools, "transcribe", unavailable):
            result = media_tools.transcribe_batch(self.media, "small", self.out)
        self.assertEqual(result["counts"]["pendente"], 3)
        self.assertIn("não instalado", result["stopped"])
        with self.assertRaises(ValueError):
            media_tools.transcribe_batch(self.media / "a.opus", "small", self.out)

    def test_cli_auditor_and_mcp(self):
        calls, fake = self.fake()
        priority = self.root / "prioridade.txt"
        priority.write_text("b.opus\n", encoding="utf-8")
        with mock.patch.object(media_tools, "transcribe", fake), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(media_tools.main(["transcribe-batch", str(self.media), "--model", "small", "--out",
                                               str(self.out), "--priority", str(priority), "--limit", "1"]), 0)
            self.assertEqual(auditor(["transcrever", str(self.media), "--modelo", "small", "--saida", str(self.out),
                                      "--limite", "1"]), 0)
            import mcp_server
            with mock.patch.dict("os.environ", {"AUDITOR_PROCESSUAL_ROOTS": str(self.root)}):
                result = mcp_server._tool_media_tools({"media_path": str(self.media), "action": "transcribe_batch",
                                                       "model": "small", "out_dir": str(self.out), "priority": ["c.mp4"]})
                with self.assertRaises(ValueError):
                    mcp_server._tool_media_tools({"media_path": str(self.media), "action": "transcribe_batch"})
        self.assertEqual(calls[0], "b.opus")
        self.assertTrue(result["complete"])


class Timesheet(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.template = CORE / "templates" / "ponto.csv"

    def test_clt_preset_on_the_template(self):
        result = timesheet.run(self.template, timesheet.clt_rule())
        days = {d["date"]: d for d in result["days"]}
        self.assertEqual(days["2026-03-02"]["night_minutes"], "20")
        self.assertEqual(days["2026-03-03"]["interjornada_gap_minutes"], "458")  # 7h38
        self.assertEqual(days["2026-03-03"]["interjornada_shortfall_minutes"], "202")  # 3h22
        self.assertEqual(days["2026-03-04"]["intrajornada_shortfall_minutes"], "30")
        self.assertEqual(days["2026-03-06"]["daily_excess_minutes"], "42.8571")  # hora noturna reduzida
        self.assertEqual(days["2026-03-08"]["rest_day_work_minutes"], "240")
        self.assertEqual(result["sundays_worked"], ["2026-03-08"])
        self.assertEqual((days["2026-03-02"]["shift"], days["2026-03-03"]["shift"]), ("tarde", "manhã"))
        self.assertTrue(result["alternation"][0]["alternation_hint"])
        self.assertEqual(result["totals"]["days_with_interjornada_shortfall"], 1)
        markdown = timesheet.timesheet_markdown(result)
        self.assertIn("| 3 | 2026-03-03 | terça | 05:58–10:00; 11:00–14:00 | 7:02 | 0:00 | 1:00 | 0:00 | 7:38 | 3:22 |", markdown)
        self.assertIn("cartão de ponto, fl. 10", markdown)

    def test_midnight_crossing_and_supplied_rule(self):
        csv_path = self.root / "ponto.csv"
        csv_path.write_text("data,entrada1,saida1,fonte\n2026-03-02,22:00,06:00,escala fl. 3\n", encoding="utf-8")
        rule = dict(timesheet.clt_rule(), night_window=None, night_reduction=False, intrajornada=None)
        rule.pop("intrajornada")
        result = timesheet.run(csv_path, rule)
        self.assertEqual(result["days"][0]["physical_minutes"], "480")
        self.assertEqual(result["days"][0]["shift"], "noite")
        night = timesheet.run(csv_path, timesheet.clt_rule())
        self.assertEqual(night["days"][0]["night_minutes"], "480")  # 22h–5h e prorrogação até 6h (Súmula 60, II)

    def test_invalid_rows_are_refused_with_the_line(self):
        cases = {"data;entrada1;saida1;fonte\n02/03/2026;08:00;12:00;\n": "fonte obrigatória",
                 "data;entrada1;saida1;fonte\n02/03/2026;25:00;12:00;fl. 1\n": "horário inválido",
                 "data;entrada1;saida1;fonte\n31/02/2026;08:00;12:00;fl. 1\n": "data inválida",
                 "data;entrada1;saida1;situacao;fonte\n02/03/2026;08:00;12:00;viagem;fl. 1\n": "situação desconhecida",
                 "data;entrada1;saida1;fonte\n02/03/2026;08:00;;fl. 1\n": "sem saída",
                 "data;entrada1;saida1;fonte\n": "sem linhas"}
        for text, expected in cases.items():
            with self.subTest(expected=expected):
                with self.assertRaisesRegex(ValueError, expected):
                    timesheet.read_csv(text)

    def test_cli_auditor_and_mcp(self):
        out = self.root / "saida"
        rule = self.root / "regra.json"
        rule.write_text(json.dumps(timesheet.clt_rule()), encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(timesheet.main([str(self.template), "--clt", "--saida", str(out)]), 0)
            self.assertEqual(timesheet.main([str(self.template), "--regra", str(rule)]), 0)
            self.assertEqual(timesheet.main([str(self.root / "inexistente.csv"), "--clt"]), 2)
            self.assertEqual(auditor(["ponto", str(self.template), "--clt", "--saida", str(out)]), 0)
        self.assertTrue((out / "apuracao_ponto.md").is_file())
        import mcp_server
        with mock.patch.dict("os.environ", {"AUDITOR_PROCESSUAL_ROOTS": f"{self.root}{__import__('os').pathsep}{CORE}"}):
            written = mcp_server._tool_labor_timesheet({"csv_path": str(self.template), "clt": True, "out_dir": str(out)})
            inline = mcp_server._tool_labor_timesheet({"csv_path": str(self.template), "rule": timesheet.clt_rule()})
            with self.assertRaisesRegex(ValueError, "nunca é presumida"):
                mcp_server._tool_labor_timesheet({"csv_path": str(self.template)})
        self.assertNotIn("days", written)
        self.assertEqual(len(inline["days"]), 6)


if __name__ == "__main__":
    unittest.main()
