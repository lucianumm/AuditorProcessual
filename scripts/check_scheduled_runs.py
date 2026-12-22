"""Warn when a scheduled workflow stopped running (a run of 07/12/2026 stayed queued and nobody was told).

    GITHUB_TOKEN=... GITHUB_REPOSITORY=dono/repo python scripts/check_scheduled_runs.py

Exit 1 when a weekly workflow has had no completed scheduled run in MAX_DAYS. The workflows check
each other, and the test workflow repeats the check as a warning, so one stopped schedule is noticed.
"""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timedelta, timezone
from urllib.request import Request, urlopen

WEEKLY = ("catalog-freshness.yml", "public-links.yml")
MAX_DAYS = 10


def problems(runs: dict[str, list[dict]], now: datetime) -> list[str]:
    found = []
    for name, rows in runs.items():
        completed = [r for r in rows if r.get("status") == "completed" and r.get("conclusion") != "cancelled"]
        dates = [datetime.fromisoformat(r["created_at"].replace("Z", "+00:00")) for r in completed]
        if not dates:
            found.append(f"{name}: nenhuma execução agendada concluída")
        elif now - max(dates) > timedelta(days=MAX_DAYS):
            found.append(f"{name}: última execução agendada concluída em {max(dates).date().isoformat()}")
    return found


def fetch(repository: str, workflow: str, token: str) -> list[dict]:
    url = f"https://api.github.com/repos/{repository}/actions/workflows/{workflow}/runs?event=schedule&per_page=10"
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "auditor-processual-schedule-check"}
    if token:
        headers["Authorization"] = "Bearer " + token
    with urlopen(Request(url, headers=headers), timeout=20) as response:
        return json.load(response)["workflow_runs"]


def main() -> int:
    repository, token = os.environ.get("GITHUB_REPOSITORY", "lucianumm/AuditorProcessual"), os.environ.get("GITHUB_TOKEN", "")
    try:
        found = problems({name: fetch(repository, name, token) for name in WEEKLY}, datetime.now(timezone.utc))
    except (OSError, ValueError, KeyError) as error:
        found = [f"não foi possível consultar as execuções: {error}"]
    for line in found:
        print(f"::warning title=Verificação semanal parada::{line}")
    print("Verificações semanais em dia" if not found else f"{len(found)} problema(s)")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
