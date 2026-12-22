"""Reads every pending batch of a synthetic case, as the host would do before declaring examination."""
from __future__ import annotations

from pathlib import Path

from scripts.case_packet import reading_packet


def read_all(output: Path) -> None:
    offset: int | None = 0
    while offset is not None:
        offset = reading_packet(output, offset=offset, max_chars=64000)["next_offset"]
