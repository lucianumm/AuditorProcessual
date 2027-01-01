"""Larger reading batches and several norms per call keep the same text, receipts and records."""
from __future__ import annotations

import json
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE))
from scripts import mcp_server, response_research
from scripts.case_memory import atomic_json, identity
from scripts.case_packet import MAX_BATCH_SEGMENTS, reading_packet, reading_progress
from scripts.ingest_document import run_ingest
from scripts.research_memory import load_registry, register_source_record
from scripts.research_sources import SourceBlocked


def read_all(output: Path, size: int) -> list[dict]:
    packets, offset = [], 0
    while offset is not None:
        packets.append(reading_packet(output, offset=offset, max_chars=size))
        offset = packets[-1]["next_offset"]
    return packets


class ReadingBatches(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.output = self.root / "caso"

    def case(self, pages: list[str]) -> Path:
        source = self.root / "autos.txt"
        source.write_text("\f".join(pages), encoding="utf-8")
        run_ingest(source, self.output, task="ingest")
        return self.output

    def text(self, packets: list[dict]) -> str:
        pages: dict[str, str] = {}
        for segment in (s for p in packets for s in p["segments"]):
            pages[segment["page_id"]] = pages.get(segment["page_id"], "") + segment["text"]
        return "\f".join(pages.values())

    def test_larger_batches_deliver_the_same_text_in_fewer_calls(self):
        output = self.case([f"Página {n}. " + f"Fato {n} relatado em audiência. " * 90 for n in range(1, 21)] + ["Longa. " + "x y z " * 3000])
        small, large = read_all(output, 12000), read_all(output, 24000)
        self.assertEqual(self.text(small), self.text(large))
        self.assertLess(len(large), len(small))

    def test_mcp_reads_24000_by_default(self):
        output = self.case(["Fato relatado. " * 180 for _ in range(12)])
        packet = mcp_server._tool_read_case_batch({"output_dir": str(output)})
        self.assertGreater(packet["characters"], 12000)
        self.assertEqual(mcp_server._tool_reading_progress({"output_dir": str(output)})["max_chars"], 24000)
        for tool in mcp_server.TOOL_SPECS:
            if tool["name"] in {"read_case_batch", "reading_progress", "read_cycle_batch"}:
                self.assertEqual(tool["inputSchema"]["properties"]["max_chars"]["default"], 24000)

    def test_short_pages_do_not_outgrow_the_answer(self):
        output = self.case([f"Folha {n}." for n in range(1, 101)])
        packets = read_all(output, 24000)
        self.assertEqual([len(p["segments"]) for p in packets], [MAX_BATCH_SEGMENTS, MAX_BATCH_SEGMENTS, 100 - 2 * MAX_BATCH_SEGMENTS])
        self.assertTrue(reading_progress(output)["complete"])

    def test_progress_adds_up_batches_of_different_sizes(self):
        output = self.case(["a b c " * 3400, "Segunda página."])  # a long page is cut at 6,000 or at 12,000 characters
        reading_packet(output, offset=0, max_chars=12000)
        # The two pieces of 6,000 already delivered make up the first one of 12,000.
        self.assertEqual(reading_progress(output, max_chars=24000)["next_offset"], 1)
        read_all(output, 12000)
        progress = reading_progress(output, max_chars=24000)
        self.assertEqual((progress["complete"], progress["next_offset"]), (True, None))


class ManyNorms(unittest.TestCase):
    A, B = "https://www.planalto.gov.br/a.htm", "https://www.planalto.gov.br/b.htm"
    STJ, TST = "https://scon.stj.jus.br/c", "https://www.tst.jus.br/d"

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.output = Path(temp.name)
        atomic_json(self.output / "case_memory.json", {"corpus_revision": "r1", "documents": []})
        response_research.begin_response(self.output, ["I1", "I2"], "pedido", response_id="resp")
        self.calls, self.active, self.peak, self.guard = [], {}, {}, threading.Lock()

    def capture(self, url, output, *, response_id=None):
        host = url.split("/")[2]
        with self.guard:
            self.calls.append(url)
            self.active[host] = self.active.get(host, 0) + 1
            self.peak[host] = max(self.peak.get(host, 0), self.active[host])
            self.peak["all"] = max(self.peak.get("all", 0), sum(self.active.values()))
        time.sleep(0.05)
        with self.guard:
            self.active[host] -= 1
        if url == self.TST:
            raise SourceBlocked("desafio anti-robô")
        now = response_research.utc_now()
        record = {"url": url, "requested_url": url, "method": "official_http_capture", "text": "texto de " + url,
                  "accessed_on": now[:10], "captured_at": now, "response_id": response_id}
        record["capture_id"] = identity(record)
        register_source_record(output, record)
        return record

    def item(self, norm, url, issue="I1", **extra):
        return {"issue_id": issue, "norm_id": norm, "url": url, "purpose": "conferir " + norm, **extra}

    def consult(self, items):
        with patch.object(response_research, "capture", side_effect=self.capture):
            return response_research.consult_many(self.output, "resp", items)

    def session(self):
        return response_research.load_session(self.output, "resp")["consultations"]

    def test_each_norm_keeps_its_own_record_in_the_order_requested(self):
        result = self.consult([self.item("N1", self.A), self.item("N2", self.STJ), self.item("N3", self.TST), self.item("N4", self.B, "I2")])
        self.assertEqual((result["consulted"], result["unavailable"]), (3, 1))
        self.assertEqual([r["norm_id"] for r in result["results"]], ["N1", "N2", "N3", "N4"])
        self.assertEqual(self.session(), result["results"])
        self.assertEqual(result["results"][2]["reason_code"], "blocked_by_portal")
        self.assertEqual(len(load_registry(self.output)["sources"]), 3)  # none lost by writing side by side

    def test_portals_run_together_but_each_one_gets_one_request_at_a_time(self):
        self.consult([self.item("N1", self.A), self.item("N2", self.B), self.item("N3", self.STJ)])
        self.assertEqual(self.peak["www.planalto.gov.br"], 1)
        self.assertGreater(self.peak["all"], 1)

    def test_one_source_for_two_norms_is_fetched_once(self):
        result = self.consult([self.item("N1", self.A), self.item("N2", self.A, "I2")])["results"]
        self.assertEqual(self.calls, [self.A])
        self.assertEqual(result[0]["source_record_id"], result[1]["source_record_id"])
        self.assertEqual([(r["norm_id"], r["issue_id"]) for r in self.session()], [("N1", "I1"), ("N2", "I2")])

    def test_alternative_is_tried_and_both_attempts_are_recorded(self):
        result = self.consult([self.item("N1", self.TST, alternatives=[self.A])])
        self.assertEqual(result["consulted"], 1)
        self.assertEqual([r["status"] for r in self.session()], ["unavailable", "consulted"])

    def test_invalid_item_stops_everything_before_any_request(self):
        for bad in (self.item("N2", "https://exemplo.com/x"), self.item("N2", self.B, "I9"), {"norm_id": "N2"}, self.item("N2", self.B, extra=1)):
            with self.assertRaisesRegex(ValueError, "Consulta 2"):
                self.consult([self.item("N1", self.A), bad])
        for count in (0, response_research.MAX_CONSULTATIONS + 1):
            with self.assertRaises(ValueError):
                self.consult([self.item("N1", self.A)] * count)
        self.assertEqual((self.calls, self.session()), ([], []))

    def test_unexpected_failure_keeps_what_was_consulted(self):
        def broken(url, output, *, response_id=None):
            if url == self.STJ:
                raise RuntimeError("defeito")
            return self.capture(url, output, response_id=response_id)
        with patch.object(response_research, "capture", side_effect=broken), self.assertRaises(RuntimeError):
            response_research.consult_many(self.output, "resp", [self.item("N1", self.A), self.item("N2", self.STJ)])
        self.assertEqual([r["norm_id"] for r in self.session()], ["N1"])

    def test_mcp_and_command_line_accept_the_list(self):
        items = [self.item("N1", self.A), self.item("N2", self.STJ)]
        module = mcp_server._load_script_module("response_research")
        with patch.object(module, "capture", side_effect=self.capture):
            args = {"output_dir": str(self.output), "action": "consult", "response_id": "resp", "consultations": items}
            self.assertEqual(mcp_server._tool_response_research(args)["consulted"], 2)
            with self.assertRaises(ValueError):
                mcp_server._tool_response_research({**args, "norm_id": "N1"})
        listed = self.output / "consultas.json"
        listed.write_text(json.dumps(items), encoding="utf-8")
        argv = ["response_research.py", str(self.output), "consult", "--id", "resp", "--input", str(listed)]
        with patch.object(response_research, "capture", side_effect=self.capture), patch.object(sys, "argv", argv), patch("builtins.print"):
            self.assertEqual(response_research.main(), 0)
        self.assertEqual(len(self.session()), 4)


if __name__ == "__main__":
    unittest.main()
