"""Per-module branch-coverage floor for the components where a silent failure costs most.

    cd skills/legal-process-parser
    python -m coverage run --branch --source=scripts -m unittest discover -s tests -q
    python -m coverage json -o coverage.json
    python ../../scripts/coverage_floor.py coverage.json

An aggregate average can hide a weakly tested sensitive module; each one here has its own
floor, set just below the measured level so that a regression fails the pipeline.
Floors are measured in the CI environment (no LibreOffice, ffmpeg or RAR/7z tools):
paths that need those tools are tested with simulated tools (test_batch_tool_paths.py),
so a floor never depends on what happens to be installed on the machine.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

FLOORS = {
    # intake, coverage gate and file identity
    "scripts/ingest_document.py": 78, "scripts/ingest_batch.py": 90, "scripts/intake_ledger.py": 85,
    "scripts/corpus_reports.py": 90, "scripts/evidence_coverage.py": 78, "scripts/document_formats.py": 72,
    "scripts/case_packet.py": 75, "scripts/media_evidence.py": 75, "scripts/resumable_pdf.py": 80,
    # access, privacy and delivery decisions
    "scripts/path_policy.py": 88, "scripts/privacy_redactor.py": 78, "scripts/request_cycle.py": 75,
    "scripts/legal_review.py": 65, "scripts/mcp_server.py": 60, "scripts/report_check.py": 88, "scripts/coverage_language.py": 90,
    "scripts/whatsapp_timeline.py": 94, "scripts/timesheet.py": 93,
}


def main(argv: list[str]) -> int:
    report = json.loads(Path(argv[0] if argv else "coverage.json").read_text(encoding="utf-8"))
    files = {name.replace("\\", "/"): data["summary"]["percent_covered"] for name, data in report["files"].items()}
    failures = []
    for module, floor in FLOORS.items():
        measured = next((value for name, value in files.items() if name.endswith(module)), None)
        if measured is None:
            failures.append(f"{module}: sem medição")
        elif measured < floor:
            failures.append(f"{module}: {measured:.1f}% < piso {floor}%")
        else:
            print(f"OK {module}: {measured:.1f}% (piso {floor}%)")
    for line in failures:
        print("FALHA", line)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
